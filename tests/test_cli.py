from click.testing import CliRunner

from cifi import __version__
from cifi.cli.main import cli


def test_cli_version():
    result = CliRunner().invoke(cli, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.output


def test_cli_rules_lists_all_builtin_rules():
    result = CliRunner().invoke(cli, ["rules"])
    assert result.exit_code == 0
    assert "R001" in result.output
    assert "R015" in result.output
    assert "Dependency Version Conflict" in result.output


def test_cli_parse_file(tmp_path):
    log_file = tmp_path / "test.log"
    log_file.write_text(
        "##[error]file=app.py,line=5::ModuleNotFoundError: No module named 'foo'\n",
        encoding="utf-8",
    )
    result = CliRunner().invoke(cli, ["parse", str(log_file)])
    assert result.exit_code == 0
    assert "ModuleNotFoundError" in result.output
    assert "missing_dependency" in result.output


def test_cli_parse_json(tmp_path):
    log_file = tmp_path / "pytest.log"
    log_file.write_text(
        "FAILED tests/test_foo.py::test_bar - AssertionError: msg\n",
        encoding="utf-8",
    )
    result = CliRunner().invoke(cli, ["parse", str(log_file), "--json"])
    assert result.exit_code == 0
    assert '"parser_type": "pytest"' in result.output
    assert '"assertion_failure"' in result.output


def test_benchmark_command_reports_manifest_gate():
    result = CliRunner().invoke(cli, ["benchmark"])
    assert result.exit_code == 0, result.output
    assert "All manifest release gates passed" in result.output


def test_cli_rejects_oversized_log(tmp_path):
    log_file = tmp_path / "large.log"
    log_file.write_text("x" * 128, encoding="utf-8")

    result = CliRunner().invoke(
        cli, ["parse", str(log_file), "--max-log-bytes", "32"]
    )

    assert result.exit_code != 0
    assert "--max-log-bytes" in result.output


def test_cli_redacts_secrets_when_requested(tmp_path):
    token = "ghp_" + ("A" * 32)
    log_file = tmp_path / "secret.log"
    log_file.write_text(f"##[error]token={token}\n", encoding="utf-8")

    result = CliRunner().invoke(
        cli, ["parse", str(log_file), "--json", "--redact-secrets"]
    )

    assert result.exit_code == 0
    assert token not in result.output
    assert "[REDACTED]" in result.output


def test_cli_rich_output_treats_markup_and_terminal_controls_as_literal(tmp_path):
    log_file = tmp_path / "untrusted.log"
    payload = "[bold red]TERMINAL_MARKUP_PROBE[/bold red]" + chr(27) + "]0;ATTACK_TITLE" + chr(7)
    log_file.write_text(f"##[error]{payload}\n", encoding="utf-8")

    result = CliRunner().invoke(cli, ["parse", str(log_file)])

    assert result.exit_code == 0
    assert "[bold red]TERMINAL_MARKUP_PROBE[/bold red]" in result.output
    assert chr(27) not in result.output
    assert "ATTACK_TITLE" not in result.output


def test_cli_enforces_maximum_diagnostics(tmp_path):
    log_file = tmp_path / "many-failures.log"
    log_file.write_text(
        "\n".join(
            f"FAILED tests/test_{index}.py::test_{index} - AssertionError"
            for index in range(8)
        ),
        encoding="utf-8",
    )

    result = CliRunner().invoke(
        cli,
        ["parse", str(log_file), "--json", "--max-diagnostics", "2"],
    )

    assert result.exit_code == 0
    assert '"diagnostics_limit": 2' in result.output
    assert result.output.count('"category":') == 2

def test_cli_redacts_secrets_in_pretty_terminal_output(tmp_path):
    token = "ghp_" + ("B" * 32)
    log_file = tmp_path / "secret-human.log"
    log_file.write_text(f"##[error]token={token}\n", encoding="utf-8")

    result = CliRunner().invoke(
        cli, ["parse", str(log_file), "--redact-secrets"]
    )

    assert result.exit_code == 0
    assert token not in result.output
    assert "[REDACTED]" in result.output
