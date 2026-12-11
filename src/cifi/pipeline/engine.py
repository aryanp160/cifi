import time
from typing import Optional

from cifi.models import CIFailureReport
from cifi.parser import get_parser, BaseParser, PARSER_REGISTRY
from cifi.rules import RuleEngine
from cifi.exporter import OutputNormalizer


class LogIntelligencePipeline:
    """Unified deterministic log diagnostics pipeline with explicit resource bounds."""

    DEFAULT_MAX_INPUT_BYTES = 10 * 1024 * 1024
    DEFAULT_MAX_DIAGNOSTICS = 500
    DEFAULT_MAX_FIELD_CHARS = 4096

    def __init__(
        self,
        parser: Optional[BaseParser] = None,
        rule_engine: Optional[RuleEngine] = None,
        normalizer: Optional[OutputNormalizer] = None,
        max_input_bytes: int = DEFAULT_MAX_INPUT_BYTES,
        max_diagnostics: int = DEFAULT_MAX_DIAGNOSTICS,
        max_field_chars: int = DEFAULT_MAX_FIELD_CHARS,
    ):
        if max_input_bytes < 1:
            raise ValueError("max_input_bytes must be at least 1.")
        if max_diagnostics < 1:
            raise ValueError("max_diagnostics must be at least 1.")
        if max_field_chars < 128:
            raise ValueError("max_field_chars must be at least 128.")

        self.parser = parser
        self.rule_engine = rule_engine or RuleEngine()
        self.normalizer = normalizer or OutputNormalizer()
        self.max_input_bytes = max_input_bytes
        self.max_diagnostics = max_diagnostics
        self.max_field_chars = max_field_chars

    def run(
        self,
        log_content: str,
        source_name: str = "unknown",
        parser_type: Optional[str] = None,
    ) -> CIFailureReport:
        """Parse a bounded log and return no more than the configured findings."""
        input_size = len(log_content.encode("utf-8", errors="replace"))
        if input_size > self.max_input_bytes:
            raise ValueError(
                f"Log input exceeds the configured limit of {self.max_input_bytes} bytes."
            )

        start_time = time.perf_counter()

        if self.parser:
            active_parser = self.parser
        elif parser_type and parser_type in PARSER_REGISTRY:
            active_parser = PARSER_REGISTRY[parser_type]()
        else:
            active_parser = get_parser(log_content, auto_detect=True)

        active_parser.max_diagnostics = self.max_diagnostics
        active_parser.max_field_chars = self.max_field_chars

        report = active_parser.parse(log_content, source_name=source_name)
        report = self.rule_engine.process_report(report, log_text=log_content)
        report = self.normalizer.normalize(report)

        elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
        report.execution_time_ms = elapsed_ms
        return report
