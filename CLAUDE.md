# RuleForge

CLI tool that reads Claude Code / Codex session logs and generates optimized rules files.

## Tech Stack
- Python 3.12+, uv for package management
- Typer (CLI), Rich (terminal UI), Pydantic (config + models)
- anthropic SDK for LLM classification
- SQLite for effectiveness tracking

## Commands
- Build: `uv build`
- Test: `uv run pytest`
- Lint: `uv run ruff check src/ tests/`
- Type check: `uv run mypy src/`
- Install dev: `uv sync --dev`

## Code Style
- Use functional style, avoid classes unless modeling state (Tracker, Config)
- Use `from __future__ import annotations` in every file
- Prefer `pathlib.Path` over `os.path`
- Use Pydantic BaseModel for all data structures
- Async functions for any LLM API calls
- Type all function signatures strictly

## Architecture
- `parsers/` — Read JSONL session logs into Session models
- `extractors/` — Heuristic + LLM pattern extraction pipeline
- `generators/` — Render patterns into CLAUDE.md / rules files
- `tracker/` — SQLite-backed effectiveness measurement
- `hooks/` — Claude Code hook installer
- `models/` — Pydantic domain models (Session, Pattern, Rule)

## Prohibitions
- NEVER use print() for user output — use Rich console
- NEVER hardcode API keys or model names — use config
- Do not add dependencies without updating pyproject.toml
- Do not write tests that require live API calls — mock LLM responses
