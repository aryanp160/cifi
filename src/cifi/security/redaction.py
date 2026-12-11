import re
from typing import Any


class SecretRedactor:
    """Best-effort redaction for common credential formats in exported report data.

    Redaction is deliberately conservative and opt-in at the library layer. It is
    not a substitute for keeping CI logs and generated reports private.
    """

    PEM_PRIVATE_KEY = re.compile(
        r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
        re.IGNORECASE,
    )
    BEARER_TOKEN = re.compile(
        r"(?i)(\bBearer\s+)[A-Za-z0-9._~+/=-]{8,}"
    )
    TOKEN_PATTERNS = (
        re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
        re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
        re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}\b"),
        re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
        re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"),
        re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
        re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
    )
    ASSIGNMENT = re.compile(
        r"""(?i)(\b(?:api[_-]?key|access[_-]?token|refresh[_-]?token|auth[_-]?token|client[_-]?secret|secret[_-]?key|aws_secret_access_key|password|passwd|token|authorization)\b\s*[:=]\s*)(?:"([^"\r\n]{4,})"|'([^'\r\n]{4,})'|([^\s,;]{4,}))"""
    )

    @classmethod
    def redact_text(cls, value: str) -> str:
        """Replace recognizable secret values while preserving surrounding context."""
        redacted = cls.PEM_PRIVATE_KEY.sub("[REDACTED_PRIVATE_KEY]", value)
        redacted = cls.BEARER_TOKEN.sub(r"\1[REDACTED]", redacted)

        for pattern in cls.TOKEN_PATTERNS:
            redacted = pattern.sub("[REDACTED]", redacted)

        redacted = cls.ASSIGNMENT.sub(lambda match: match.group(1) + "[REDACTED]", redacted)
        return redacted

    @classmethod
    def redact_value(cls, value: Any) -> Any:
        """Recursively redact string values in JSON-compatible report data."""
        if isinstance(value, str):
            return cls.redact_text(value)
        if isinstance(value, list):
            return [cls.redact_value(item) for item in value]
        if isinstance(value, dict):
            return {key: cls.redact_value(item) for key, item in value.items()}
        return value
