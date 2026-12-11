import re

from cifi.models import CIFailureReport


class OutputNormalizer:
    """Normalize diagnostic text and remove terminal control sequences."""

    ANSI_ESCAPE_REGEX = re.compile(
        r"(?:"
        r"\x1B\][^\x07]*(?:\x07|\x1B\\)"  # OSC terminated by BEL or ST
        r"|\x9D[^\x07]*(?:\x07|\x9C)"      # C1 OSC
        r"|\x1B\[[0-?]*[ -/]*[@-~]"         # CSI
        r"|\x9B[0-?]*[ -/]*[@-~]"           # C1 CSI
        r"|\x1B[@-_]"                       # Other two-byte ESC sequences
        r")"
    )

    @classmethod
    def strip_ansi(cls, text: str) -> str:
        """Remove ANSI CSI/OSC sequences and terminal formatting controls."""
        return cls.ANSI_ESCAPE_REGEX.sub("", text)

    def normalize(self, report: CIFailureReport) -> CIFailureReport:
        """Clean and normalize all diagnostics in the failure report."""
        for diagnostic in report.diagnostics:
            diagnostic.summary = self.strip_ansi(diagnostic.summary).strip()
            diagnostic.message = self.strip_ansi(diagnostic.message).strip()
            if diagnostic.context and diagnostic.context.raw_lines:
                diagnostic.context.raw_lines = [
                    self.strip_ansi(line) for line in diagnostic.context.raw_lines
                ]
        return report
