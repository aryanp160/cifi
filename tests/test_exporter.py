import json
import os

import pytest

from cifi.models import (
    CIFailureReport,
    DiagnosticItem,
    Severity,
    FailureCategory,
    CodeLocation,
)
from cifi.exporter import OutputNormalizer, JSONExporter


def test_strip_ansi():
    raw_text = "\x1b[31m[ERROR]\x1b[0m ModuleNotFoundError: No module named 'requests'"
    cleaned = OutputNormalizer.strip_ansi(raw_text)
    assert cleaned == "[ERROR] ModuleNotFoundError: No module named 'requests'"


def test_json_exporter_to_dict():
    diag = DiagnosticItem(
        summary="\x1b[31mSyntax Error\x1b[0m",
        message="invalid syntax at main.py:10",
        category=FailureCategory.COMPILATION_ERROR,
        location=CodeLocation(file_path="main.py", line_number=10),
    )
    report = CIFailureReport(log_source="build.log", diagnostics=[diag])

    data = JSONExporter().to_dict(report)

    assert data["log_source"] == "build.log"
    assert data["diagnostics"][0]["summary"] == "Syntax Error"
    assert data["diagnostics"][0]["location"]["file_path"] == "main.py"


def test_json_exporter_file(tmp_path):
    diag = DiagnosticItem(summary="Assertion Error")
    report = CIFailureReport(diagnostics=[diag])

    out_file = str(tmp_path / "report.json")
    JSONExporter().export_file(report, out_file)

    assert os.path.exists(out_file)
    with open(out_file, "r", encoding="utf-8") as handle:
        content = json.load(handle)
    assert content["diagnostics"][0]["summary"] == "Assertion Error"


def test_ai_prompt_format():
    diag = DiagnosticItem(
        summary="Import Error",
        message="ImportError: missing mod",
        severity=Severity.ERROR,
        location=CodeLocation(file_path="src/app.py", line_number=5),
    )
    report = CIFailureReport(log_source="run.log", diagnostics=[diag])

    ai_text = JSONExporter().export_ai_prompt_format(report)

    assert "=== CI FAILURE DIAGNOSTIC REPORT" in ai_text
    assert "Location: src/app.py:5" in ai_text


def test_json_exporter_redacts_common_secret_formats():
    github_token = "ghp_" + ("A" * 32)
    gitlab_token = "glpat-" + ("B" * 30)
    slack_token = "xoxb-" + ("C" * 28)
    aws_key_id = "AKIA" + ("D" * 16)
    google_key = "AIza" + ("E" * 35)
    jwt_token = "eyJhbGciOiJIUzI1NiJ9." + ("F" * 20) + "." + ("G" * 20)
    password = "super secret password value"
    message = (
        f"token={github_token} gitlab={gitlab_token} slack={slack_token} "
        f"aws={aws_key_id} google={google_key} jwt={jwt_token} "
        f"password='{password}'"
    )
    report = CIFailureReport(
        diagnostics=[DiagnosticItem(summary="Credential output", message=message)]
    )

    exported = JSONExporter().export_json(report, redact_secrets=True)

    for value in (
        github_token, gitlab_token, slack_token, aws_key_id, google_key, jwt_token, password
    ):
        assert value not in exported
    assert "[REDACTED]" in exported


def test_json_exporter_redacts_pem_private_keys():
    private_key = (
        "-----BEGIN PRIVATE KEY-----\n"
        "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcw\n"
        "-----END PRIVATE KEY-----"
    )
    report = CIFailureReport(
        diagnostics=[DiagnosticItem(summary="Key", message=private_key)]
    )

    exported = JSONExporter().export_json(report, redact_secrets=True)

    assert private_key not in exported
    assert "[REDACTED_PRIVATE_KEY]" in exported


def test_json_exporter_enforces_serialized_size_limit():
    report = CIFailureReport(diagnostics=[DiagnosticItem(summary="A" * 2000)])
    with pytest.raises(ValueError, match="exceeds the configured limit"):
        JSONExporter().export_json(report, max_bytes=1024)


def test_redaction_is_opt_in_for_library_exporter():
    token = "ghp_" + ("Z" * 32)
    report = CIFailureReport(
        diagnostics=[DiagnosticItem(summary=f"token={token}")]
    )

    exported = JSONExporter().export_json(report)

    assert token in exported


def test_streaming_json_matches_string_export_and_counts_utf8_bytes():
    from io import StringIO

    report = CIFailureReport(
        diagnostics=[
            DiagnosticItem(
                summary='quoted "value" with newline\nand unicode café 😀',
                message="control:\t\x01",
            )
        ]
    )
    exporter = JSONExporter()
    expected = exporter.export_json(report, pretty=True)
    target = StringIO()

    written = exporter.write_json(report, target, pretty=True)

    assert target.getvalue() == expected
    assert written == len(expected.encode("utf-8"))


def test_streaming_export_checks_size_before_writing():
    class RecordingWriter:
        def __init__(self):
            self.chunks = []

        def write(self, chunk):
            self.chunks.append(chunk)

    report = CIFailureReport(
        diagnostics=[DiagnosticItem(summary="too large " * 100)]
    )
    writer = RecordingWriter()

    with pytest.raises(ValueError, match="exceeds the configured limit"):
        JSONExporter().write_json(report, writer, max_bytes=64)

    assert writer.chunks == []


def test_export_file_streams_to_target_and_rejects_oversize_atomically(tmp_path):
    exporter = JSONExporter()
    target = tmp_path / "report.json"
    target.write_text("previous report", encoding="utf-8")
    oversized = CIFailureReport(
        diagnostics=[DiagnosticItem(summary="x" * 5000)]
    )

    with pytest.raises(ValueError, match="exceeds the configured limit"):
        exporter.export_file(oversized, str(target), max_bytes=1024)

    assert target.read_text(encoding="utf-8") == "previous report"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["report.json"]

    valid = CIFailureReport(diagnostics=[DiagnosticItem(summary="ok")])
    exporter.export_file(valid, str(target), max_bytes=1024)
    assert json.loads(target.read_text(encoding="utf-8"))["diagnostics"][0]["summary"] == "ok"
