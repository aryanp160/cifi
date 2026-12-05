import sys

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from cifi import __version__
from cifi.benchmarks import BenchmarkRunner
from cifi.exporter import JSONExporter
from cifi.parser import PARSER_REGISTRY
from cifi.pipeline import LogIntelligencePipeline
from cifi.rules import RuleEngine

console = Console()


@click.group()
@click.version_option(version=__version__, prog_name="cifi")
def cli():
    """cifi — deterministic CI log diagnostics.

    Parse logs, detect supported failure patterns and produce explainable reports.
    """


@cli.command(name="parse")
@click.argument("logfile", type=click.Path(exists=True, dir_okay=False), required=False)
@click.option("--json", "output_json", is_flag=True, help="Output normalized report as JSON.")
@click.option("--ai-prompt", is_flag=True, help="Output a compact summary for optional downstream LLM use.")
@click.option("--output", "-o", type=click.Path(dir_okay=False), help="Save output to a file.")
@click.option("--parser", "parser_name", type=click.Choice(list(PARSER_REGISTRY.keys())), help="Force a parser.")
@click.option("--verbose", "-v", is_flag=True, help="Display extended stack context.")
def parse_cmd(logfile, output_json, ai_prompt, output, parser_name, verbose):
    """Parse a log file or stdin and print a diagnostic report."""
    if logfile:
        with open(logfile, "r", encoding="utf-8", errors="replace") as handle:
            content = handle.read()
        source_name = logfile
    elif not sys.stdin.isatty():
        content = sys.stdin.read()
        source_name = "stdin"
    else:
        raise click.ClickException(
            "Provide a log file path or pipe log content through stdin."
        )

    report = LogIntelligencePipeline().run(
        content,
        source_name=source_name,
        parser_type=parser_name,
    )
    exporter = JSONExporter()

    if output_json:
        result_text = exporter.export_json(report, pretty=True)
    elif ai_prompt:
        result_text = exporter.export_ai_prompt_format(report)
    else:
        _render_pretty_report(report, verbose=verbose)
        result_text = None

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


def _render_pretty_report(report, verbose: bool = False):
    """Render a readable terminal summary using Rich."""
    header = Panel(
        f"[bold white]Log source:[/bold white] [cyan]{report.log_source}[/cyan] | "
        f"[bold white]Ecosystem:[/bold white] [yellow]{report.detected_language.value.upper()}[/yellow] "
        f"([cyan]{report.detected_framework.value.upper()}[/cyan]) | "
        f"[bold white]Runtime:[/bold white] {report.execution_time_ms} ms | "
        f"[bold red]Failures:[/bold red] {report.failure_count}",
        title="[bold magenta]cifi — diagnostic report[/bold magenta]",
        border_style="magenta",
    )
    console.print(header)

    if not report.diagnostics:
        console.print("[bold green]✓ No supported failure signatures detected.[/bold green]")
        return

    for index, diagnostic in enumerate(report.diagnostics, 1):
        color = "red" if diagnostic.severity.value == "error" else "yellow"
        title = f"[{color}][{diagnostic.severity.value.upper()}] #{index}: {diagnostic.summary}[/{color}]"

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

        lines = [
            f"[bold]Fingerprint:[/bold] [cyan]{diagnostic.fingerprint or 'GENERIC-001'}[/cyan]",
            f"[bold]Category:[/bold] [green]{diagnostic.category.value}[/green]",
            f"[bold]Confidence:[/bold] {diagnostic.confidence_level.value}",
            f"[bold]Rule:[/bold] [cyan]{rule}[/cyan]",
            f"[bold]Location:[/bold] [yellow]{location}[/yellow]",
            f"[bold]Why:[/bold] {diagnostic.explainability.reason if diagnostic.explainability else 'No rule matched.'}",
            f"[bold]Suggested next step:[/bold] {diagnostic.suggested_remediation or 'Inspect the raw failure context.'}",
            "",
            "[bold]Raw failure trace:[/bold]",
            diagnostic.message,
        ]
        if verbose and diagnostic.context and diagnostic.context.raw_lines:
            lines.extend(["", "[bold]Log context:[/bold]"])
            lines.extend(f"  │ {context_line}" for context_line in diagnostic.context.raw_lines)

        console.print(Panel("\n".join(lines), title=title, border_style=color))


if __name__ == "__main__":
    cli()
