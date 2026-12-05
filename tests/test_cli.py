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
