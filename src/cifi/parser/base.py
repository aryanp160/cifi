from abc import ABC, abstractmethod
from typing import List

from cifi.models import CIFailureReport, DiagnosticItem, LogContext


class BaseParser(ABC):
    """Abstract base class shared by the format-aware log parsers."""

    name: str = "base"
    DEFAULT_MAX_DIAGNOSTICS = 500
    DEFAULT_MAX_FIELD_CHARS = 4096

    def __init__(
        self,
        max_diagnostics: int = DEFAULT_MAX_DIAGNOSTICS,
        max_field_chars: int = DEFAULT_MAX_FIELD_CHARS,
    ) -> None:
        if max_diagnostics < 1:
            raise ValueError("max_diagnostics must be at least 1.")
        if max_field_chars < 128:
            raise ValueError("max_field_chars must be at least 128.")
        self.max_diagnostics = max_diagnostics
        self.max_field_chars = max_field_chars
        self.diagnostics_limit_reached = False

    @abstractmethod
    def parse(self, log_content: str, source_name: str = "unknown") -> CIFailureReport:
        """Parse log content into a normalized CIFailureReport."""
        raise NotImplementedError

    def reset_limits(self) -> None:
        """Reset per-parse limit state when a parser instance is reused."""
        self.diagnostics_limit_reached = False

    def _clip(self, value: str, limit: int | None = None) -> str:
        maximum = limit or self.max_field_chars
        if len(value) <= maximum:
            return value
        marker = "… [truncated]"
        return value[: max(0, maximum - len(marker))] + marker

    def add_diagnostic(
        self,
        diagnostics: List[DiagnosticItem],
        diagnostic: DiagnosticItem,
    ) -> bool:
        """Append a bounded diagnostic, returning False once the cap is reached."""
        if len(diagnostics) >= self.max_diagnostics:
            self.diagnostics_limit_reached = True
            return False

        diagnostic.summary = self._clip(diagnostic.summary, 2048)
        diagnostic.message = self._clip(diagnostic.message)
        if diagnostic.location:
            if diagnostic.location.file_path:
                diagnostic.location.file_path = self._clip(diagnostic.location.file_path, 1024)
            if diagnostic.location.function_name:
                diagnostic.location.function_name = self._clip(
                    diagnostic.location.function_name, 512
                )
        if diagnostic.context:
            diagnostic.context.raw_lines = [
                self._clip(line, 1024) for line in diagnostic.context.raw_lines[:11]
            ]

        diagnostics.append(diagnostic)
        return True

    def report_metadata(self) -> dict:
        """Return explicit metadata when the parser stopped at its diagnostic cap."""
        if not self.diagnostics_limit_reached:
            return {}
        return {
            "diagnostics_limit_reached": True,
            "diagnostics_limit": self.max_diagnostics,
            "diagnostics_may_be_truncated": True,
        }

    def extract_context(
        self,
        lines: List[str],
        target_idx: int,
        context_before: int = 3,
        context_after: int = 3,
    ) -> LogContext:
        """Extract a bounded context window around a specific line index."""
        start = max(0, target_idx - context_before)
        end = min(len(lines), target_idx + context_after + 1)
        return LogContext(
            raw_lines=[self._clip(line, 1024) for line in lines[start:end]],
            line_start_index=start,
            line_end_index=end - 1,
        )
