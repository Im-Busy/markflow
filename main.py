"""PDF-to-Markdown Batch Processor — CLI entry point.

Commands:
    tool-check   Verify PDF-to-Markdown tools are installed
    convert      Convert a single PDF with the full agent pipeline
    batch        Batch convert all PDFs in a directory
    benchmark    Run available tools against test PDFs and compare metrics
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import click
from loguru import logger
from rich.console import Console
from rich.table import Table

from src.agents.executor import Executor
from src.agents.router import Router, ToolName
from src.agents.scouter import Scouter
from src.agents.validator import Validator
from src.pipeline.batch_controller import BatchController
from src.utils.config import TOOL_PPS, ProjectConfig
from src.utils.models import AgentStatus, BatchReport, ToolParams, ValidationAction

console = Console()


@click.group()
@click.option("--config", "-c", type=click.Path(exists=True), help="Config file path")
@click.option("--verbose", "-v", is_flag=True, help="Verbose output")
@click.pass_context
def cli(ctx: click.Context, config: str | None, verbose: bool) -> None:
    """PDF-to-Markdown Batch Processor — multi-tool routing pipeline."""
    if not verbose:
        logger.remove()
        logger.add(sys.stderr, level="INFO")

    ctx.ensure_object(dict)
    ctx.obj["config"] = ProjectConfig(Path(config) if config else None)
    ctx.obj["start_time"] = time.time()


# ── tool-check ──────────────────────────────────────────────────────────


@cli.command()
@click.option("--json-output", is_flag=True, help="Output as JSON")
@click.pass_context
def tool_check(ctx: click.Context, json_output: bool) -> None:
    """Verify PDF-to-Markdown tools are installed and accessible."""
    config: ProjectConfig = ctx.obj["config"]

    tools = {
        "opendataloader-pdf": {"bin": None, "import": "opendataloader_pdf"},
        "markitdown": {"bin": "markitdown", "import": "markitdown"},
        "docling": {"bin": "docling", "import": "docling"},
        "marker": {"bin": "marker", "import": "marker"},
        "mineru": {"bin": "mineru", "import": "mineru"},
        "paddleocr": {"bin": None, "import": "paddleocr"},
    }

    results: dict[str, dict] = {}
    all_ok = True

    for name, info in tools.items():
        status = {"available": True, "binary": True, "importable": True, "errors": []}

        bin_name = info.get("bin")
        if bin_name:
            path = config.get_tool_path(name)
            if not path:
                status["binary"] = False
                status["errors"].append(f"Binary '{bin_name}' not on PATH")
                all_ok = False

        try:
            __import__(info["import"])
        except ImportError:
            status["importable"] = False
            status["errors"].append(f"Python package '{info['import']}' not installed")
            all_ok = False

        status["available"] = status["binary"] and status["importable"]
        results[name] = status

    if json_output:
        console.print_json(json.dumps(results, indent=2))
    else:
        table = Table(title="Tool Check Report")
        table.add_column("Tool", style="cyan")
        table.add_column("Binary", style="green")
        table.add_column("Import", style="green")
        table.add_column("Status", style="bold")

        for name, status in results.items():
            b_icon = "[green]OK[/]" if status["binary"] else "[red]MISSING[/]"
            i_icon = "[green]OK[/]" if status["importable"] else "[red]MISSING[/]"
            s_icon = "[green]READY[/]" if status["available"] else "[red]FAILED[/]"
            table.add_row(name, b_icon, i_icon, s_icon)

        console.print(table)

        if all_ok:
            console.print("\n[green]All tools available (note: PaddleOCR inference broken on Windows, Marker requires GPU for practical use).[/]")
        else:
            missing = sum(1 for r in results.values() if not r["available"])
            console.print(f"\n[red]{missing} tool(s) missing.[/]")

    elapsed = time.time() - ctx.obj["start_time"]
    logger.info(f"tool-check completed in {elapsed:.1f}s")


# ── convert ─────────────────────────────────────────────────────────────


@cli.command()
@click.argument("pdf", type=click.Path(exists=True))
@click.option("--output-dir", "-o", type=click.Path(), default="outputs", help="Output directory")
@click.option("--strict", is_flag=True, help="Strip non-ASCII characters")
@click.option("--tool", "-t", "force_tool", help="Force a specific tool (skip Router)")
@click.option("--no-retry", is_flag=True, help="Disable automatic fallback retry")
@click.pass_context
def convert(
    ctx: click.Context,
    pdf: str,
    output_dir: str,
    strict: bool,
    force_tool: str | None,
    no_retry: bool,
) -> None:
    """Convert a single PDF to Markdown using the full agent pipeline."""
    pdf_path = Path(pdf).resolve()
    out_dir = Path(output_dir)
    config: ProjectConfig = ctx.obj["config"]

    # Phase 1: Scout
    console.print(f"[bold]Scouting[/] {pdf_path.name}...")
    scouter = Scouter()
    scout = scouter.scout(pdf_path)
    if scout.status != AgentStatus.SUCCESS:
        console.print(f"[red]Scout failed: {scout.error}[/]")
        return

    tl = "Yes" if scout.text_layer else "No"
    im = "Yes" if scout.has_images else "No"
    console.print(
        f"  Type: {scout.doc_type.value}, "
        f"Complexity: {scout.complexity}/5, Pages: {scout.pages}"
    )
    console.print(f"  Text layer: {tl}, Images: {im}")

    # Phase 2: Route
    router = Router()
    if force_tool:
        try:
            tool_enum = ToolName(force_tool)
        except ValueError:
            valid = [t.value for t in ToolName]
            console.print(f"[red]Unknown tool: {force_tool}. Valid: {valid}[/]")
            return
        route = router._build_decision(
            tool_enum, f"Manually forced: {force_tool}", ToolName.DOCLING,
            ToolParams(),  # default params
            max(scout.pages, 1),
        )
    else:
        route = router.route(scout)

    console.print(f"[bold]Routing[/] -> {route.tool.value} ({route.reason})")
    console.print(f"  Expected: {route.expected_pps} pps, ~{route.estimated_time_sec}s")

    # Phase 3: Execute
    console.print(f"[bold]Executing[/] {route.tool.value}...")
    executor = Executor(out_dir)
    timeout = config.get_timeout_seconds(scout.pages)
    execution = executor.execute(pdf_path, route, timeout)

    if execution.status == AgentStatus.SUCCESS:
        console.print(
            f"  [green]Done[/] — {execution.char_count} chars, "
            f"{execution.processing_time_sec:.1f}s, {execution.actual_pps} pps"
        )
    elif execution.status == AgentStatus.TIMEOUT:
        console.print(f"  [yellow]TIMEOUT[/] after {timeout}s")
    else:
        console.print(f"  [red]Error: {execution.error}[/]")

    # Phase 4: Validate
    if execution.output_path and execution.output_path.exists():
        console.print("[bold]Validating[/] output...")
        validator = Validator()
        validation = validator.validate(pdf_path, execution.output_path, scout, execution, route)

        score_color = "green" if validation.passed else "red"
        console.print(f"  Score: [{score_color}]{validation.quality_score}/5.0[/]")
        console.print(
            f"  Char retention: {validation.char_retention:.1%}, "
            f"Structure: {validation.structure_score}/5"
        )
        console.print(f"  Action: {validation.action.value}")

        if validation.issues:
            for issue in validation.issues:
                console.print(f"    [yellow]- {issue}[/]")

        # Retry with fallback
        should_retry = (
            not no_retry
            and validation.action == ValidationAction.RETRY
            and validation.suggested_fallback
        )
        if should_retry:
            console.print(f"[bold]Retrying[/] with {validation.suggested_fallback.value}...")
            fallback_route = route
            fallback_route.tool = validation.suggested_fallback
            retry_exec = executor.execute(pdf_path, fallback_route, timeout)
            if retry_exec.status == AgentStatus.SUCCESS and retry_exec.output_path:
                console.print(
                    f"  [green]Retry succeeded[/] — {retry_exec.char_count} chars, "
                    f"{retry_exec.processing_time_sec:.1f}s"
                )
                console.print(f"  Output: {retry_exec.output_path}")
            else:
                console.print(f"  [red]Retry failed: {retry_exec.error}[/]")
        elif execution.status == AgentStatus.SUCCESS:
            console.print(f"\n[green]Output: {execution.output_path}[/]")

    elapsed = time.time() - ctx.obj["start_time"]
    logger.info(f"Convert completed in {elapsed:.1f}s")


# ── batch ────────────────────────────────────────────────────────────────


@cli.command()
@click.argument("pdf_dir", type=click.Path(exists=True))
@click.option("--concurrency", "-j", type=int, default=4, help="Max parallel Scout operations")
@click.option(
    "--group-by-tool/--no-group", default=True,
    help="Cluster PDFs by tool for batched execution",
)
@click.option("--no-retry", is_flag=True, help="Disable automatic fallback retry")
@click.option("--json-summary", is_flag=True, help="Print batch report as JSON")
@click.pass_context
def batch(
    ctx: click.Context,
    pdf_dir: str,
    concurrency: int,
    group_by_tool: bool,
    no_retry: bool,
    json_summary: bool,
) -> None:
    """Batch convert all PDFs in a directory."""
    directory = Path(pdf_dir).resolve()
    config: ProjectConfig = ctx.obj["config"]

    console.print(f"[bold]Batch processing[/] {directory}")
    controller = BatchController(config)
    report = controller.process_directory(
        directory,
        max_scout_concurrency=concurrency,
        group_by_tool=group_by_tool,
        retry_on_fail=not no_retry,
    )

    if json_summary:
        console.print_json(report.model_dump_json(indent=2))
    else:
        _print_batch_report(report)

    elapsed = time.time() - ctx.obj["start_time"]
    logger.info(f"Batch completed in {elapsed:.1f}s")


# ── benchmark ────────────────────────────────────────────────────────────


@cli.command()
@click.option(
    "--suite", "-s", type=click.Path(exists=True),
    required=True, help="Test PDF directory",
)
@click.option("--tool", "-t", "tools", multiple=True, help="Only run specific tools (repeatable)")
@click.option("--repeat", "-r", type=int, default=1, help="Repeat each conversion N times")
@click.option("--csv", "csv_output", type=click.Path(), help="Export results as CSV")
@click.pass_context
def benchmark(
    ctx: click.Context,
    suite: str,
    tools: tuple[str, ...],
    repeat: int,
    csv_output: str | None,
) -> None:
    """Run available tools against test PDFs and compare metrics."""
    suite_path = Path(suite).resolve()
    pdf_files = sorted(suite_path.glob("*.pdf"))
    if not pdf_files:
        console.print(f"[red]No PDFs found in {suite_path}[/]")
        return

    selected_tools = [ToolName(t) for t in tools] if tools else list(ToolName)
    scouter = Scouter()
    router = Router()
    executor = Executor(Path("outputs/benchmark"))
    validator = Validator()

    console.print(
        f"[bold]Benchmark[/]: {len(pdf_files)} PDFs x "
        f"{len(selected_tools)} tools x {repeat} runs"
    )

    all_results: list[dict] = []
    for pdf_path in pdf_files:
        console.print(f"\n[bold cyan]{pdf_path.name}[/]")
        scout = scouter.scout(pdf_path)
        if scout.status != AgentStatus.SUCCESS:
            console.print(f"  [red]Scout failed: {scout.error}[/]")
            continue

        console.print(
            f"  Type: {scout.doc_type.value}, Pages: {scout.pages}, "
            f"Text layer: {scout.text_layer}"
        )

        table = Table()
        table.add_column("Tool")
        table.add_column("Time (s)", justify="right")
        table.add_column("PPS", justify="right")
        table.add_column("Chars", justify="right")
        table.add_column("Retention", justify="right")
        table.add_column("Structure", justify="right")
        table.add_column("Score", justify="right")

        for tool in selected_tools:
            times: list[float] = []
            chars: list[int] = []
            scores: list[float] = []
            retentions: list[float] = []
            structures: list[int] = []

            for _ in range(repeat):
                route = router._build_decision(
                    tool, f"Benchmark: {tool.value}",
                    ToolName.DOCLING,
                    ToolParams(),
                    max(scout.pages, 1),
                )
                execution = executor.execute(pdf_path, route, 600)
                if execution.status == AgentStatus.SUCCESS and execution.output_path:
                    validation = validator.validate(
                        pdf_path, execution.output_path, scout, execution, route
                    )
                    times.append(execution.processing_time_sec)
                    chars.append(execution.char_count)
                    scores.append(validation.quality_score)
                    retentions.append(validation.char_retention)
                    structures.append(validation.structure_score)

            if times:
                avg_time = sum(times) / len(times)
                avg_pps = round(scout.pages / max(avg_time, 0.001), 2)
                avg_chars = int(sum(chars) / len(chars))
                avg_retention = sum(retentions) / len(retentions)
                avg_structure = int(sum(structures) / len(structures))
                avg_score = round(sum(scores) / len(scores), 1)

                route_result = router.route(scout)
                is_router_pick = "✓" if route_result.tool == tool else ""
                table.add_row(
                    f"{tool.value} {is_router_pick}",
                    f"{avg_time:.1f}",
                    f"{avg_pps:.2f}",
                    str(avg_chars),
                    f"{avg_retention:.1%}",
                    str(avg_structure),
                    f"{avg_score}",
                )

                all_results.append({
                    "pdf": pdf_path.name,
                    "tool": tool.value,
                    "time_s": round(avg_time, 1),
                    "pps": avg_pps,
                    "chars": avg_chars,
                    "retention": round(avg_retention, 3),
                    "structure": avg_structure,
                    "score": avg_score,
                    "router_pick": route_result.tool == tool,
                })

        console.print(table)

    # Summary
    if all_results:
        best_tool = max(all_results, key=lambda r: r["score"])
        console.print(
            f"\n[bold green]Best overall: {best_tool['tool']} "
            f"(score {best_tool['score']}, {best_tool['time_s']}s)[/]"
        )

    if csv_output and all_results:
        import csv
        with open(csv_output, "w", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=all_results[0].keys())
            writer.writeheader()
            writer.writerows(all_results)
        console.print(f"[green]CSV saved to {csv_output}[/]")

    elapsed = time.time() - ctx.obj["start_time"]
    logger.info(f"Benchmark completed in {elapsed:.1f}s")


# ── helpers ──────────────────────────────────────────────────────────────


def _print_batch_report(report: BatchReport) -> None:
    """Pretty-print a batch report to the console."""
    table = Table(title="Batch Report")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="bold")

    table.add_row("Total PDFs", str(report.total))
    pct = report.successful / max(report.total, 1) * 100
    table.add_row("Successful", f"[green]{report.successful}[/] ({pct:.0f}%)")
    table.add_row("Retried", f"[yellow]{report.retried}[/]")
    table.add_row("Failed", f"[red]{report.failed}[/]")
    table.add_row("Avg Quality Score", f"{report.avg_quality_score}/5.0")
    table.add_row("Total Time", f"{report.total_time_sec:.1f}s")

    console.print(table)

    if report.tool_usage:
        console.print("\n[bold]Tool Usage:[/]")
        for tool, count in sorted(report.tool_usage.items()):
            pps = TOOL_PPS.get(ToolName(tool), 0)
            console.print(f"  {tool}: {count} files, avg {pps} pps")


if __name__ == "__main__":
    cli()
