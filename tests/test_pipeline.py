import pytest

from cifi.pipeline import LogIntelligencePipeline
from cifi.models import FailureCategory


def test_pipeline_execution():
    raw_log = "##[error]file=src/api.py,line=10::ModuleNotFoundError: No module named 'flask'\n"
    pipeline = LogIntelligencePipeline()
    report = pipeline.run(raw_log, source_name="gha_pipeline.log")

    assert report.log_source == "gha_pipeline.log"
    assert report.parser_type == "github_actions"
    assert report.execution_time_ms is not None
    assert report.execution_time_ms >= 0.0
    assert len(report.diagnostics) == 1
    assert report.diagnostics[0].category == FailureCategory.MISSING_DEPENDENCY
    assert report.diagnosed_count == 1


def test_pipeline_rejects_oversized_input_before_parsing():
    pipeline = LogIntelligencePipeline(max_input_bytes=32)
    with pytest.raises(ValueError, match="configured limit"):
        pipeline.run("x" * 33)


def test_pipeline_caps_diagnostics_and_marks_possible_truncation():
    lines = [
        f"FAILED tests/test_{index}.py::test_{index} - AssertionError: failed"
        for index in range(20)
    ]
    report = LogIntelligencePipeline(max_diagnostics=3).run("\n".join(lines))

    assert len(report.diagnostics) == 3
    assert report.metadata["diagnostics_limit_reached"] is True
    assert report.metadata["diagnostics_limit"] == 3
    assert report.metadata["diagnostics_may_be_truncated"] is True


def test_pipeline_clips_unusually_long_diagnostic_fields():
    long_line = "FAILED tests/test_probe.py::test_probe - AssertionError: " + ("x" * 10000)
    report = LogIntelligencePipeline(max_field_chars=256).run(long_line)

    assert len(report.diagnostics) == 1
    assert len(report.diagnostics[0].message) <= 256
    assert "truncated" in report.diagnostics[0].message
