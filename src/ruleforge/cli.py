"""RuleForge CLI — Generate coding agent rules from conversation history."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Annotated, Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from ruleforge import __version__
from ruleforge.config import RuleForgeConfig

app = typer.Typer(
    name="ruleforge",
    help="Generate CLAUDE.md / AGENTS.md rules from your coding agent conversation history.",
    no_args_is_help=True,
)
console = Console()


@app.command()
def analyze(
    project: Annotated[Optional[Path], typer.Option(help="Project path to analyze")] = None,
    lookback: Annotated[int, typer.Option(help="Days to look back")] = 30,
    config_path: Annotated[Optional[Path], typer.Option("--config", help="Config file path")] = None,
) -> None:
    """Analyze session logs and show discovered patterns."""
    cfg = RuleForgeConfig.load(config_path)
    cfg.analyzer.lookback_days = lookback

    console.print(Panel.fit(
        f"[bold]RuleForge v{__version__}[/bold] — Analyzing session logs",
        border_style="blue",
    ))

    # Parse sessions
    from ruleforge.parsers import parse_all_sessions

    with console.status("[bold blue]Scanning session logs..."):
        sessions = parse_all_sessions(
            project_path=project,
            lookback_days=cfg.analyzer.lookback_days,
            max_sessions=cfg.analyzer.max_sessions,
        )

    if not sessions:
        console.print("[yellow]No session logs found.[/yellow]")
        console.print("Expected location: ~/.claude/projects/")
        console.print("Make sure you have Claude Code session history.")
        raise typer.Exit(1)

    console.print(f"Found [bold]{len(sessions)}[/bold] sessions to analyze")

    # Extract patterns
    from ruleforge.extractors import extract_patterns

    with console.status("[bold blue]Extracting patterns (this may call an LLM)..."):
        patterns = asyncio.run(extract_patterns(
            sessions,
            provider=cfg.analyzer.provider,
            model=cfg.analyzer.model,
            min_frequency=cfg.analyzer.min_frequency,
        ))

    if not patterns:
        console.print("[yellow]No recurring patterns found.[/yellow]")
        console.print("Try lowering --lookback or the min_frequency in config.")
        raise typer.Exit(0)

    # Display results
    table = Table(title=f"Discovered Patterns ({len(patterns)})")
    table.add_column("#", style="dim", width=4)
    table.add_column("Category", style="cyan", width=16)
    table.add_column("Rule", style="white", max_width=60)
    table.add_column("Freq", style="green", justify="right", width=5)
    table.add_column("Score", style="yellow", justify="right", width=7)

    for i, p in enumerate(patterns[:30], 1):
        table.add_row(
            str(i),
            p.category.value,
            p.imperative,
            str(p.frequency),
            f"{p.impact_score:.1f}",
        )

    console.print(table)
    if len(patterns) > 30:
        console.print(f"[dim]... and {len(patterns) - 30} more patterns[/dim]")


@app.command()
def generate(
    project: Annotated[Optional[Path], typer.Option(help="Project path")] = None,
    output: Annotated[Path, typer.Option(help="Output directory")] = Path("."),
    merge: Annotated[bool, typer.Option(help="Merge with existing CLAUDE.md")] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help="Show what would be generated")] = False,
    config_path: Annotated[Optional[Path], typer.Option("--config")] = None,
) -> None:
    """Generate rules files from analyzed patterns."""
    cfg = RuleForgeConfig.load(config_path)
    cfg.generator.output_dir = output

    console.print(Panel.fit(
        f"[bold]RuleForge v{__version__}[/bold] — Generating rules",
        border_style="green",
    ))

    # Parse & extract
    from ruleforge.parsers import parse_all_sessions
    from ruleforge.extractors import extract_patterns
    from ruleforge.generators import generate_all, write_rule_files

    with console.status("[bold blue]Parsing sessions..."):
        sessions = parse_all_sessions(
            project_path=project,
            lookback_days=cfg.analyzer.lookback_days,
        )

    if not sessions:
        console.print("[yellow]No sessions found.[/yellow]")
        raise typer.Exit(1)

    with console.status("[bold blue]Extracting patterns..."):
        patterns = asyncio.run(extract_patterns(
            sessions,
            provider=cfg.analyzer.provider,
            model=cfg.analyzer.model,
            min_frequency=cfg.analyzer.min_frequency,
        ))

    if not patterns:
        console.print("[yellow]No patterns to generate rules from.[/yellow]")
        raise typer.Exit(0)

    # Generate
    existing_claude_md = output / "CLAUDE.md" if merge else None
    rule_files = generate_all(
        patterns=patterns,
        formats=cfg.generator.formats,
        output_dir=output,
        max_lines=cfg.generator.max_lines,
        existing_claude_md=existing_claude_md,
    )

    # Preview
    for rf in rule_files:
        content = rf.render()
        console.print(Panel(
            content,
            title=f"[bold]{rf.path}[/bold] ({rf.total_lines} lines)",
            border_style="green" if not dry_run else "yellow",
        ))

    if dry_run:
        console.print("[yellow]Dry run — no files written.[/yellow]")
        return

    # Write
    written = write_rule_files(rule_files)
    for path in written:
        console.print(f"[green]✓[/green] Written: {path}")


@app.command()
def patterns(
    project: Annotated[Optional[Path], typer.Option(help="Project path")] = None,
    top: Annotated[int, typer.Option(help="Show top N patterns")] = 20,
    config_path: Annotated[Optional[Path], typer.Option("--config")] = None,
) -> None:
    """Show discovered patterns without generating files."""
    # Reuse analyze logic
    analyze(project=project, config_path=config_path)


@app.command()
def init(
    path: Annotated[Path, typer.Argument(help="Project directory")] = Path("."),
) -> None:
    """Initialize RuleForge config in a project."""
    config_dir = path / ".ruleforge"
    config_dir.mkdir(parents=True, exist_ok=True)

    cfg = RuleForgeConfig()
    cfg.save(config_dir / "config.yaml")

    console.print(f"[green]✓[/green] Created {config_dir / 'config.yaml'}")
    console.print("Edit the config to customize analysis and generation settings.")


@app.command()
def hook(
    action: Annotated[str, typer.Argument(help="install or uninstall")],
    every: Annotated[int, typer.Option(help="Run every N sessions")] = 10,
) -> None:
    """Install/uninstall RuleForge as a Claude Code hook."""
    from ruleforge.hooks import install_hook, uninstall_hook

    if action == "install":
        install_hook(every_n=every)
        console.print(f"[green]✓[/green] Hook installed (triggers every {every} sessions)")
    elif action == "uninstall":
        uninstall_hook()
        console.print("[green]✓[/green] Hook uninstalled")
    else:
        console.print(f"[red]Unknown action: {action}. Use 'install' or 'uninstall'.[/red]")
        raise typer.Exit(1)


@app.command()
def version() -> None:
    """Show RuleForge version."""
    console.print(f"ruleforge {__version__}")


if __name__ == "__main__":
    app()
