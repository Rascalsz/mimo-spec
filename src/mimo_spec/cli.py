"""CLI entry point — mimo-spec command."""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

import click
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from .config import settings
from .engine.reasoning import MiMoEngine
from .extractors.route_extractor import RouteExtractor
from .models import Framework, ScanResult
from .validator.schema_validator import SchemaValidator

console = Console()


@click.group()
@click.version_option(package_name="mimo-spec")
def main() -> None:
    """🔮 mimo-spec — AI-powered codebase-to-OpenAPI spec generator.

    Uses Xiaomi MiMo reasoning to deeply analyze route handlers and produce
    comprehensive OpenAPI 3.1 specifications. Each analysis run consumes
    200K-500K tokens via MiMo deep reasoning.
    """
    pass


@main.command()
@click.argument("source_dir", type=click.Path(exists=True, file_okay=False))
@click.option("-o", "--output", "output_path", default="openapi-spec.json", help="Output file path.")
@click.option("-f", "--format", "output_format", type=click.Choice(["json", "yaml"]), default="json", help="Output format.")
@click.option("--framework", type=click.Choice(["fastapi", "express", "gin", "auto"]), default="auto", help="Override framework detection.")
@click.option("--depth", type=click.Choice(["shallow", "balanced", "deep"]), default=None, help="Reasoning depth override.")
@click.option("--model", default=None, help="MiMo model override.")
@click.option("--validate/--no-validate", default=True, help="Validate output against OpenAPI 3.1.")
@click.option("--dry-run", is_flag=True, help="Scan and extract routes without calling MiMo API.")
def generate(
    source_dir: str,
    output_path: str,
    output_format: str,
    framework: str,
    depth: str | None,
    model: str | None,
    validate: bool,
    dry_run: bool,
) -> None:
    """Generate an OpenAPI spec from a codebase.

    Scans SOURCE_DIR for route handlers, sends each to MiMo for deep
    reasoning analysis, and assembles a complete OpenAPI 3.1 specification.
    """
    import yaml

    console.print(Panel(
        "[bold cyan]🔮 mimo-spec[/] — Codebase → OpenAPI 3.1",
        subtitle="Powered by Xiaomi MiMo Deep Reasoning",
    ))

    # Override settings if CLI options provided
    config = settings
    if depth:
        from .config import ReasoningDepth, Settings
        config = Settings(reasoning_depth=ReasoningDepth(depth))

    # 1. Scan
    console.print(f"\n[bold]📂 Scanning:[/] {source_dir}")
    fw = Framework(framework) if framework != "auto" else None
    extractor = RouteExtractor(source_dir, framework=fw)

    with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}")) as progress:
        task = progress.add_task("Detecting framework & extracting routes...", total=None)
        scan_result = extractor.extract()
        progress.update(task, description=f"Found [green]{len(scan_result.routes)}[/] routes ({scan_result.framework.value})")

    _display_routes(scan_result)

    if scan_result.scan_errors:
        console.print(f"[yellow]⚠ {len(scan_result.scan_errors)} scan warnings[/]")

    if not scan_result.routes:
        console.print("[red]No routes found. Check that SOURCE_DIR contains a supported framework.[/]")
        sys.exit(1)

    if dry_run:
        console.print("[yellow]Dry-run mode — skipping MiMo API calls.[/]")
        sys.exit(0)

    # 2. Analyze with MiMo
    console.print(f"\n[bold]🧠 Sending {len(scan_result.routes)} handlers to MiMo for deep reasoning...[/]")
    console.print(f"   Model: [cyan]{config.model}[/] | Depth: [cyan]{config.reasoning_depth.value}[/]")

    t0 = time.perf_counter()
    analyses = asyncio.run(_analyze(config, scan_result, len(scan_result.routes)))
    elapsed = time.perf_counter() - t0

    errors = [a for a in analyses if a.error]
    if errors:
        console.print(f"[yellow]⚠ {len(errors)} handler(s) had errors[/]")

    # 3. Assemble spec
    console.print("\n[bold]🔧 Assembling OpenAPI 3.1 document...[/]")
    engine = MiMoEngine(config)
    spec = asyncio.run(engine.assemble_spec(analyses, scan_result))

    # 4. Validate
    if validate:
        validator = SchemaValidator()
        result = validator.validate(spec)
        console.print(str(result))
        if result.warnings:
            for w in result.warnings[:10]:
                console.print(f"  [yellow]⚠ {w}[/]")

    # 5. Write output
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)

    if output_format == "yaml":
        spec_text = yaml.dump(spec, default_flow_style=False, sort_keys=False, allow_unicode=True)
    else:
        spec_text = json.dumps(spec, indent=2, ensure_ascii=False)

    output.write_text(spec_text, encoding="utf-8")

    # Summary
    total_tokens = engine.total_tokens_consumed + sum(a.tokens_consumed for a in analyses)
    console.print(Panel(
        f"[green]✅ Spec written to:[/] {output}\n"
        f"[cyan]📊 Stats:[/] {len(scan_result.routes)} routes | "
        f"{total_tokens:,} tokens consumed | {elapsed:.1f}s elapsed\n"
        f"[dim]Reasoning depth: {config.reasoning_depth.value} | Model: {config.model}[/]",
        title="Generation Complete",
    ))


@main.command()
@click.argument("spec_file", type=click.Path(exists=True))
def validate(spec_file: str) -> None:
    """Validate an existing OpenAPI spec file against OpenAPI 3.1."""
    validator = SchemaValidator()
    result = validator.validate_file(spec_file)
    console.print(str(result))
    if result.errors:
        for err in result.errors:
            console.print(f"  [red]✗ {err}[/]")
    if result.warnings:
        for warn in result.warnings:
            console.print(f"  [yellow]⚠ {warn}[/]")
    sys.exit(0 if result.is_valid else 1)


@main.command()
@click.option("--host", default=None, help="Web UI host.")
@click.option("--port", default=None, type=int, help="Web UI port.")
def web(host: str | None, port: int | None) -> None:
    """Launch the optional web UI for visual spec generation."""
    from .web.app import create_app

    app = create_app()
    h = host or settings.web_host
    p = port or settings.web_port
    console.print(f"[bold cyan]🌐 Starting mimo-spec web UI on http://{h}:{p}[/]")
    import uvicorn
    uvicorn.run(app, host=h, port=p)


async def _analyze(config, scan_result: ScanResult, total: int):
    """Run analysis with rich progress display."""
    from rich.progress import BarColumn, MofNCompleteColumn, Progress, SpinnerColumn, TextColumn

    engine = MiMoEngine(config)

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        MofNCompleteColumn(),
    ) as progress:
        task = progress.add_task("Analyzing routes with MiMo...", total=total)
        analyses = []
        for route in scan_result.routes:
            result = await engine.analyze_route(route)
            analyses.append(result)
            progress.advance(task)

    return analyses


def _display_routes(scan_result: ScanResult) -> None:
    """Display discovered routes in a rich table."""
    table = Table(title=f"Discovered Routes ({scan_result.framework.value})", show_lines=False)
    table.add_column("Method", style="bold cyan", width=8)
    table.add_column("Path", style="green")
    table.add_column("Function", style="dim")
    table.add_column("File", style="dim")

    for route in scan_result.routes[:30]:  # Cap display
        table.add_row(
            route.method,
            route.path,
            route.function_name,
            Path(route.file_path).name + f":{route.line_number}",
        )

    if len(scan_result.routes) > 30:
        table.add_row("...", f"... and {len(scan_result.routes) - 30} more", "", "")

    console.print(table)


if __name__ == "__main__":
    main()
