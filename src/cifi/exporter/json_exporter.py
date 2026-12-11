import io
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, TextIO

from cifi.models import CIFailureReport
from cifi.exporter.normalizer import OutputNormalizer
from cifi.security import SecretRedactor


class JSONExporter:
    """Serialize diagnostic reports with preflight size checks and bounded writes."""

    DEFAULT_MAX_EXPORT_BYTES = 20 * 1024 * 1024

    def __init__(self, normalizer: OutputNormalizer = None):
        self.normalizer = normalizer or OutputNormalizer()

    def to_dict(
        self,
        report: CIFailureReport,
        redact_secrets: bool = False,
    ) -> Dict[str, Any]:
        """Convert a normalized report to JSON-compatible data without a JSON round-trip."""
        normalized_report = self.normalizer.normalize(report)
        data = normalized_report.model_dump(mode="json")
        if redact_secrets:
            data = SecretRedactor.redact_value(data)
        return data

    @staticmethod
    def _json_string_size(value: str) -> int:
        """Return the exact byte length of json.dumps(..., ensure_ascii=True) for a string."""
        size = 2  # surrounding quotes
        short_escapes = {'"': 2, "\\": 2, "\b": 2, "\f": 2, "\n": 2, "\r": 2, "\t": 2}
        for character in value:
            codepoint = ord(character)
            if character in short_escapes:
                size += short_escapes[character]
            elif codepoint < 0x20:
                size += 6
            elif codepoint <= 0x7F:
                size += 1
            elif codepoint <= 0xFFFF:
                size += 6
            else:
                # ensure_ascii encodes supplementary characters as a surrogate pair.
                size += 12
        return size

    @classmethod
    def _serialized_size(cls, value: Any, indent: int | None, level: int = 0) -> int:
        """Measure JSON output before the encoder allocates serialized report text."""
        if isinstance(value, str):
            return cls._json_string_size(value)
        if value is None:
            return 4
        if value is True:
            return 4
        if value is False:
            return 5
        if isinstance(value, (int, float)):
            return len(json.dumps(value, ensure_ascii=True).encode("ascii"))
        if isinstance(value, (list, tuple)):
            if not value:
                return 2
            child_sizes = [cls._serialized_size(item, indent, level + 1) for item in value]
            if indent is None:
                return 2 + sum(child_sizes) + 2 * (len(child_sizes) - 1)
            return (
                2
                + sum(child_sizes)
                + (len(child_sizes) - 1)
                + len(child_sizes) * (2 * (level + 1) + 1)
                + 2 * level
            )
        if isinstance(value, dict):
            if not value:
                return 2
            entries = []
            for key, item in value.items():
                if isinstance(key, str):
                    key_size = cls._json_string_size(key)
                elif key is None or isinstance(key, (bool, int, float)):
                    key_size = len(json.dumps(key, ensure_ascii=True).encode("ascii"))
                else:
                    raise TypeError(f"Unsupported JSON object key type: {type(key).__name__}")
                entries.append(key_size + 2 + cls._serialized_size(item, indent, level + 1))
            if indent is None:
                return 2 + sum(entries) + 2 * (len(entries) - 1)
            return (
                2
                + sum(entries)
                + (len(entries) - 1)
                + len(entries) * (2 * (level + 1) + 1)
                + 2 * level
            )
        return cls._json_string_size(str(value))

    @staticmethod
    def _enforce_size(value: str, max_bytes: int | None) -> str:
        if max_bytes is not None and max_bytes > 0:
            actual_size = len(value.encode("utf-8"))
            if actual_size > max_bytes:
                raise ValueError(
                    f"Serialized report exceeds the configured limit of {max_bytes} bytes."
                )
        return value

    def write_json(
        self,
        report: CIFailureReport,
        handle: TextIO,
        pretty: bool = True,
        redact_secrets: bool = False,
        max_bytes: int | None = DEFAULT_MAX_EXPORT_BYTES,
    ) -> int:
        """Write JSON incrementally after an exact pre-serialization size check.

        The in-memory report and JSON-compatible dictionary still occupy memory, but
        no full serialized JSON string is created before enforcing the configured cap.
        """
        data = self.to_dict(report, redact_secrets=redact_secrets)
        indent = 2 if pretty else None
        estimated_bytes = self._serialized_size(data, indent)
        if max_bytes is not None and max_bytes > 0 and estimated_bytes > max_bytes:
            raise ValueError(
                f"Serialized report exceeds the configured limit of {max_bytes} bytes."
            )

        encoder = json.JSONEncoder(indent=indent, default=str)
        written_bytes = 0
        for chunk in encoder.iterencode(data):
            chunk_bytes = len(chunk.encode("utf-8"))
            if max_bytes is not None and max_bytes > 0:
                if written_bytes + chunk_bytes > max_bytes:
                    raise ValueError(
                        f"Serialized report exceeds the configured limit of {max_bytes} bytes."
                    )
            handle.write(chunk)
            written_bytes += chunk_bytes
        return written_bytes

    def export_json(
        self,
        report: CIFailureReport,
        pretty: bool = True,
        redact_secrets: bool = False,
        max_bytes: int | None = DEFAULT_MAX_EXPORT_BYTES,
    ) -> str:
        """Return JSON text, rejecting over-limit reports before serialization."""
        buffer = io.StringIO()
        self.write_json(
            report,
            buffer,
            pretty=pretty,
            redact_secrets=redact_secrets,
            max_bytes=max_bytes,
        )
        return buffer.getvalue()

    def export_file(
        self,
        report: CIFailureReport,
        file_path: str,
        pretty: bool = True,
        redact_secrets: bool = False,
        max_bytes: int | None = DEFAULT_MAX_EXPORT_BYTES,
    ) -> None:
        """Stream a bounded report to a temporary file, then atomically replace the target."""
        target = Path(file_path)
        parent = target.parent
        parent.mkdir(parents=True, exist_ok=True)
        temporary_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="",
                prefix=".cifi-report-",
                suffix=".tmp",
                dir=parent,
                delete=False,
            ) as handle:
                temporary_path = handle.name
                self.write_json(
                    report,
                    handle,
                    pretty=pretty,
                    redact_secrets=redact_secrets,
                    max_bytes=max_bytes,
                )
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_path, target)
            temporary_path = None
        finally:
            if temporary_path is not None:
                try:
                    os.unlink(temporary_path)
                except FileNotFoundError:
                    pass

    def export_ai_prompt_format(
        self,
        report: CIFailureReport,
        redact_secrets: bool = False,
        max_bytes: int | None = DEFAULT_MAX_EXPORT_BYTES,
    ) -> str:
        """Generate a compact downstream summary, optionally redacting secret patterns."""
        data = self.to_dict(report, redact_secrets=redact_secrets)
        failures = [
            item for item in data.get("diagnostics", [])
            if item.get("severity") == "error"
        ]

        output = [
            "=== CI FAILURE DIAGNOSTIC REPORT (Log Intelligence Engine) ===",
            f"Log Source: {data.get('log_source')}",
            f"Ecosystem: {data.get('detected_language')} ({data.get('detected_framework')})",
            f"Execution Time: {data.get('execution_time_ms')} ms",
            f"Total Failures: {len(failures)}",
            "",
        ]

        for index, item in enumerate(failures, 1):
            rule_info = item.get("rule_match") or {}
            location = item.get("location") or {}
            explanation = item.get("explainability") or {}
            remediation = item.get("suggested_remediation")
            fingerprint = item.get("fingerprint")
            confidence = item.get("confidence_score", 0.0)
            confidence_label = (
                "HIGH" if confidence >= 0.85 else
                ("MEDIUM" if confidence >= 0.60 else "LOW")
            )

            output.append(f"[{index}] {item.get('summary')}")
            if fingerprint:
                output.append(f"    Fingerprint: {fingerprint}")
            output.append(f"    Category: {item.get('category')}")
            output.append(f"    Confidence: {confidence_label}")
            if rule_info:
                output.append(
                    f"    Rule: {rule_info.get('rule_id')} ({rule_info.get('rule_name')})"
                )
            if location.get("file_path"):
                output.append(
                    f"    Location: {location.get('file_path')}:{location.get('line_number') or 1}"
                )
            if explanation.get("reason"):
                output.append(f"    Why?: {explanation.get('reason')}")
            if remediation:
                output.append(f"    Actionable Fix: {remediation}")
            output.append(f"    Snippet: {item.get('message')}")
            output.append("")

        result = "\n".join(output)
        return self._enforce_size(result, max_bytes)
