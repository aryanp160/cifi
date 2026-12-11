import json
from typing import Dict, Any

from cifi.models import CIFailureReport
from cifi.exporter.normalizer import OutputNormalizer
from cifi.security import SecretRedactor


class JSONExporter:
    """Serialize diagnostic reports, with optional secret redaction and output bounds."""

    DEFAULT_MAX_EXPORT_BYTES = 20 * 1024 * 1024

    def __init__(self, normalizer: OutputNormalizer = None):
        self.normalizer = normalizer or OutputNormalizer()

    def to_dict(
        self,
        report: CIFailureReport,
        redact_secrets: bool = False,
    ) -> Dict[str, Any]:
        """Convert a normalized report to JSON-compatible data."""
        normalized_report = self.normalizer.normalize(report)
        data = json.loads(normalized_report.model_dump_json())
        if redact_secrets:
            data = SecretRedactor.redact_value(data)
        return data

    def _enforce_size(self, value: str, max_bytes: int | None) -> str:
        if max_bytes is not None and max_bytes > 0:
            actual_size = len(value.encode("utf-8"))
            if actual_size > max_bytes:
                raise ValueError(
                    f"Serialized report exceeds the configured limit of {max_bytes} bytes."
                )
        return value

    def export_json(
        self,
        report: CIFailureReport,
        pretty: bool = True,
        redact_secrets: bool = False,
        max_bytes: int | None = DEFAULT_MAX_EXPORT_BYTES,
    ) -> str:
        """Export JSON, optionally redacting common secrets and enforcing a size limit."""
        data = self.to_dict(report, redact_secrets=redact_secrets)
        indent = 2 if pretty else None
        result = json.dumps(data, indent=indent, default=str)
        return self._enforce_size(result, max_bytes)

    def export_file(
        self,
        report: CIFailureReport,
        file_path: str,
        pretty: bool = True,
        redact_secrets: bool = False,
        max_bytes: int | None = DEFAULT_MAX_EXPORT_BYTES,
    ) -> None:
        """Save an optionally redacted, size-bounded JSON report."""
        json_str = self.export_json(
            report,
            pretty=pretty,
            redact_secrets=redact_secrets,
            max_bytes=max_bytes,
        )
        with open(file_path, "w", encoding="utf-8") as handle:
            handle.write(json_str)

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
