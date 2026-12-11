import re
from typing import List

from cifi.models import (
    CIFailureReport,
    DiagnosticItem,
    Severity,
    CodeLocation,
    FailureCategory,
)
from cifi.parser.base import BaseParser


class GitHubActionsParser(BaseParser):
    """Parser for GitHub Actions log streams and annotation workflows."""

    name = "github_actions"

    GHA_ANNOTATION_REGEX = re.compile(
        r"##\[(?P<level>error|warning)\](?:file=(?P<file>[^,]+))?(?:,line=(?P<line>\d+))?(?:,col=(?P<col>\d+))?(?:::|:|\s+)?(?P<message>.*)",
        re.IGNORECASE,
    )

    def parse(self, log_content: str, source_name: str = "unknown") -> CIFailureReport:
        self.reset_limits()
        lines = log_content.splitlines()
        diagnostics: List[DiagnosticItem] = []

        for idx, line in enumerate(lines):
            match = self.GHA_ANNOTATION_REGEX.search(line)
            if not match:
                continue

            level = match.group("level").lower()
            severity = Severity.ERROR if level == "error" else Severity.WARNING
            file_path = match.group("file")
            line_no = int(match.group("line")) if match.group("line") else None
            col_no = int(match.group("col")) if match.group("col") else None
            message = match.group("message").strip()

            location = None
            if file_path or line_no:
                location = CodeLocation(
                    file_path=file_path,
                    line_number=line_no,
                    column_number=col_no,
                )

            context = self.extract_context(lines, idx)
            diag = DiagnosticItem(
                category=FailureCategory.UNKNOWN_FAILURE,
                severity=severity,
                summary=message or f"GitHub Actions {level}",
                message=line,
                location=location,
                context=context,
            )
            if not self.add_diagnostic(diagnostics, diag):
                break

        return CIFailureReport(
            log_source=source_name,
            parser_type=self.name,
            total_lines_parsed=len(lines),
            diagnostics=diagnostics,
            metadata=self.report_metadata(),
        )
