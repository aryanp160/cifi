import sys
from pathlib import Path

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from cifi import __version__
from cifi.benchmarks import BenchmarkRunner
from cifi.exporter import JSONExporter, OutputNormalizer
from cifi.security import SecretRedactor
from cifi.parser import PARSER_REGISTRY
from cifi.pipeline import LogIntelligencePipeline
from cifi.rules import RuleEngine

console = Console()
DEFAULT_MAX_LOG_BYTES = 10 * 1024 * 1024
DEFAULT_MAX_DIAGNOSTICS = 500
DEFAULT_MAX_REPORT_BYTES = 20 * 1024 * 1024


def _decode_log_bytes(raw: bytes) -> str:
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", errors="replace")
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig", errors="replace")
    return raw.decode("utf-8", errors="replace")


def _read_log_file(path: str, max_bytes: int) -> str:
    log_path = Path(path)
    if log_path.stat().st_size > max_bytes:
        raise click.ClickException(
            f"Log file exceeds --max-log-bytes ({max_bytes} bytes)."
        )
    with log_path.open("rb") as handle:
        raw = handle.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise click.ClickException(
            f"Log file grew beyond --max-log-bytes ({max_bytes} bytes) while reading."
        )
    return _decode_log_bytes(raw)


def _read_stdin(max_bytes: int) -> str:
    stream = sys.stdin
    if hasattr(stream, "buffer"):
        raw = stream.buffer.read(max_bytes + 1)
        if len(raw) > max_bytes:
            raise click.ClickException(
                f"stdin exceeds --max-log-bytes ({max_bytes} bytes)."
            )
        return _decode_log_bytes(raw)

    content = stream.read(max_bytes + 1)
    if len(content.encode("utf-8", errors="replace")) > max_bytes:
        raise click.ClickException(
            f"stdin exceeds --max-log-bytes ({max_bytes} bytes)."
        )
    return content


def _safe_terminal_text(value: object, redact_secrets: bool = False) -> str:
    """Remove terminal controls and optionally redact credential patterns."""
    rendered = str(value)
    if redact_secrets:
        rendered = SecretRedactor.redact_text(rendered)
    cleaned = OutputNormalizer.strip_ansi(rendered)
    safe_chars = []
    for char in cleaned:
        if char == "\n":
            safe_chars.append(char)
        elif char == "\t":
            safe_chars.append(" ")
        elif char.isprintable():
            safe_chars.append(char)
        else:
            safe_chars.append("�")
    return "".join(safe_chars)


@click.group()
@click.version_option(version=__version__, prog_name="cifi")
def cli():
    """cifi — deterministic CI log diagnostics.

    Parse bounded logs, detect supported failure patterns and produce explainable reports.
    """


@cli.command(name="parse")
@click.argument("logfile", type=click.Path(exists=True, dir_okay=False), required=False)
@click.option("--json", "output_json", is_flag=True, help="Output normalized report as JSON.")
@click.option("--ai-prompt", is_flag=True, help="Output a compact summary for optional downstream LLM use.")
@click.option("--output", "-o", type=click.Path(dir_okay=False), help="Save output to a file.")
@click.option("--parser", "parser_name", type=click.Choice(list(PARSER_REGISTRY.keys())), help="Force a parser.")
@click.option("--verbose", "-v", is_flag=True, help="Display extended stack context.")
@click.option(
    "--max-log-bytes",
    type=click.IntRange(min=1, max=100 * 1024 * 1024),
    default=DEFAULT_MAX_LOG_BYTES,
    show_default=True,
    help="Reject inputs larger than this number of bytes.",
)
@click.option(
    "--max-diagnostics",
    type=click.IntRange(min=1, max=10000),
    default=DEFAULT_MAX_DIAGNOSTICS,
    show_default=True,
    help="Maximum diagnostics retained in one report.",
)
@click.option(
    "--max-report-bytes",
    type=click.IntRange(min=1024, max=100 * 1024 * 1024),
    default=DEFAULT_MAX_REPORT_BYTES,
    show_default=True,
    help="Maximum serialized JSON or AI-prompt output size.",
)
@click.option(
    "--redact-secrets",
    is_flag=True,
    help="Redact common credential patterns in all report output formats.",
)
def parse_cmd(
    logfile,
    output_json,
    ai_prompt,
    output,
    parser_name,
    verbose,
    max_log_bytes,
    max_diagnostics,
    max_report_bytes,
    redact_secrets,
):
    """Parse a bounded log file or stdin and print a diagnostic report."""
    if logfile:
        content = _read_log_file(logfile, max_log_bytes)
        source_name = logfile
    elif not sys.stdin.isatty():
        content = _read_stdin(max_log_bytes)
        source_name = "stdin"
    else:
        raise click.ClickException(
            "Provide a log file path or pipe log content through stdin."
        )

    if not content.strip():
        raise click.ClickException("The supplied log is empty.")

    pipeline = LogIntelligencePipeline(
        max_input_bytes=max_log_bytes,
        max_diagnostics=max_diagnostics,
    )
    try:
        report = pipeline.run(
            content,
            source_name=source_name,
            parser_type=parser_name,
        )
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc

    exporter = JSONExporter()

    try:
        if output_json:
            result_text = exporter.export_json(
                report,
                pretty=True,
                redact_secrets=redact_secrets,
                max_bytes=max_report_bytes,
            )
        elif ai_prompt:
            result_text = exporter.export_ai_prompt_format(
                report,
                redact_secrets=redact_secrets,
                max_bytes=max_report_bytes,
            )
        else:
            _render_pretty_report(report, verbose=verbose, redact_secrets=redact_secrets)
            result_text = None
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc

    if result_text is not None:
        if output:
            with open(output, "w", encoding="utf-8") as handle:
                handle.write(result_text)
            console.print(f"[bold green]Saved output to {output}[/bold green]")
        else:
            click.echo(result_text)


@cli.command(name="benchmark")
def benchmark_cmd():
    """Run the curated benchmark corpus and enforce its declared release gates."""
    try:
        report = BenchmarkRunner().run()
    except (OSError, ValueError, KeyError) as exc:
        raise click.ClickException(str(exc)) from exc

    status_color = "green" if report.sla_passed else "red"
    header = Panel(
        f"[bold white]Cases:[/bold white] [cyan]{report.total_cases}[/cyan] | "
        f"[bold white]Passed:[/bold white] [green]{report.passed_cases}[/green] | "
        f"[bold white]Accuracy:[/bold white] [bold]{report.accuracy_rate}%[/bold] | "
        f"[bold white]Average runtime:[/bold white] [yellow]{report.avg_runtime_ms} ms[/yellow] | "
        f"[bold white]Regressions:[/bold white] [{status_color}]{report.regression_count}[/{status_color}]",
        title="[bold magenta]cifi — benchmark report[/bold magenta]",
        border_style=status_color,
    )
    console.print(header)

    table = Table(title="Results by benchmark category", show_header=True, header_style="bold magenta")
    table.add_column("Category", style="cyan")
    table.add_column("Cases", justify="right")
    table.add_column("Passed", justify="right")
    table.add_column("Accuracy", justify="right")
    table.add_column("Avg ms", justify="right")
    for category, stats in report.category_summaries.items():
        table.add_row(
            category,
            str(stats["total"]),
            str(stats["passed"]),
            f'{stats["accuracy"]}%',
            str(stats["avg_ms"]),
        )
    console.print(table)

    if report.sla_violations:
        failures = [case for case in report.results if not case.passed]
        if failures:
            failure_table = Table(title="Failed benchmark cases", show_header=True, header_style="bold red")
            failure_table.add_column("Case", style="cyan")
            failure_table.add_column("Actual", style="yellow")
            failure_table.add_column("Reason", style="white")
            for case in failures:
                actual = f"{case.actual_category} / {case.actual_fingerprint} / {case.actual_confidence}"
                failure_table.add_row(case.case_id, actual, case.error_message or "Unknown mismatch")
            console.print(failure_table)
        for violation in report.sla_violations:
            console.print(f"[red]✗ {violation}[/red]")
        raise click.exceptions.Exit(1)

    console.print("[bold green]✓ All manifest release gates passed.[/bold green]")


@cli.command(name="rules")
def list_rules_cmd():
    """List all built-in deterministic failure classification rules."""
    engine = RuleEngine()
    table = Table(title="cifi deterministic failure rules", show_header=True, header_style="bold magenta")
    table.add_column("Rule ID", style="cyan", width=8)
    table.add_column("Name", style="bold yellow", width=30)
    table.add_column("Category", style="green", width=24)
    table.add_column("Remediation", style="white")

    for rule in engine.rules:
        table.add_row(
            rule.rule_id,
            rule.name,
            rule.category.value,
            getattr(rule, "remediation", rule.description),
        )
    console.print(table)


def _render_pretty_report(report, verbose: bool = False, redact_secrets: bool = False):
    """Render diagnostics as literal Rich Text, never as user-controlled Rich markup."""
    safe_text = lambda value: _safe_terminal_text(value, redact_secrets)
    header = Text()
    header.append("Log source: ", style="bold white")
    header.append(safe_text(report.log_source), style="cyan")
    header.append(" | Ecosystem: ", style="bold white")
    header.append(safe_text(report.detected_language.value.upper()), style="yellow")
    header.append(" (")
    header.append(safe_text(report.detected_framework.value.upper()), style="cyan")
    header.append(") | Runtime: ")
    header.append(safe_text(report.execution_time_ms))
    header.append(" ms | Failures: ", style="bold white")
    header.append(str(report.failure_count), style="bold red")

    console.print(
        Panel(
            header,
            title=Text("cifi — diagnostic report", style="bold magenta"),
            border_style="magenta",
        )
    )

    if not report.diagnostics:
        console.print(Text("No supported failure signatures detected.", style="bold green"))
        return

    for index, diagnostic in enumerate(report.diagnostics, 1):
        color = "red" if diagnostic.severity.value == "error" else "yellow"
        title = Text()
        title.append(f"[{diagnostic.severity.value.upper()}] #{index}: ", style=f"bold {color}")
        title.append(safe_text(diagnostic.summary), style=color)

        location = "Unknown"
        if diagnostic.location:
            location = diagnostic.location.file_path or "unknown"
            if diagnostic.location.line_number:
                location += f":{diagnostic.location.line_number}"
            if diagnostic.location.function_name:
                location += f" in {diagnostic.location.function_name}()"

        rule = "None"
        if diagnostic.rule_match:
            rule = f"{diagnostic.rule_match.rule_id} ({diagnostic.rule_match.rule_name})"

        body = Text()
        fields = [
            ("Fingerprint: ", diagnostic.fingerprint or "GENERIC-001", "cyan"),
            ("Category: ", diagnostic.category.value, "green"),
            ("Confidence: ", diagnostic.confidence_level.value, None),
            ("Rule: ", rule, "cyan"),
            ("Location: ", location, "yellow"),
            (
                "Why: ",
                diagnostic.explainability.reason if diagnostic.explainability else "No rule matched.",
                None,
            ),
            (
                "Suggested next step: ",
                diagnostic.suggested_remediation or "Inspect the raw failure context.",
                None,
            ),
            ("Raw failure trace: ", diagnostic.message, None),
        ]

        for label, value, value_style in fields:
            body.append(label, style="bold")
            body.append(safe_text(value), style=value_style)
            body.append("\n")

        if verbose and diagnostic.context and diagnostic.context.raw_lines:
            body.append("\nLog context:\n", style="bold")
            for context_line in diagnostic.context.raw_lines:
                body.append("  │ ")
                body.append(safe_text(context_line))
                body.append("\n")

        console.print(Panel(body, title=title, border_style=color))


if __name__ == "__main__":
    cli()
