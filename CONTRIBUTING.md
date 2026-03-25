# Contributing to RuleForge

Thanks for your interest in contributing! Here's how to get started.

## Setup

```bash
# Clone the repo
git clone https://github.com/cololi/ruleforge.git
cd ruleforge

# Install with dev dependencies
uv sync --dev

# Verify everything works
uv run pytest
uv run ruff check src/ tests/
uv run mypy src/
```

## Development Workflow

1. Create a branch from `main`
2. Make your changes
3. Run the test suite: `uv run pytest`
4. Run the linter: `uv run ruff check --fix src/ tests/`
5. Run type checking: `uv run mypy src/`
6. Submit a pull request

## Adding a New Parser

To support a new coding agent (e.g., Cursor, Windsurf):

1. Create `src/ruleforge/parsers/your_agent.py`
2. Implement `discover_session_files()` and `parse_session_file()` following the same interface as `claude_code.py`
3. Add tests in `tests/test_parsers/test_your_agent.py` with sample fixture files
4. Register the parser in the CLI

## Adding New Extraction Heuristics

1. Add your heuristic function in `src/ruleforge/extractors/`
2. Wire it into `extract_patterns()` in `__init__.py`
3. Add test cases

## Guidelines

- Keep functions small and pure where possible
- Mock all LLM API calls in tests — never make live calls
- Use Pydantic models for all structured data
- Use Rich for terminal output, never bare `print()`
- Add type annotations to all function signatures
- Follow existing code patterns and naming conventions

## Reporting Issues

Open a GitHub issue with:
- Your Python version and OS
- Steps to reproduce
- Expected vs actual behavior
- Relevant log output (if any)
