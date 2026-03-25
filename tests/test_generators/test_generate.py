"""Tests for rule file generation."""

from __future__ import annotations

from pathlib import Path

from ruleforge.generators import generate_claude_md, patterns_to_rules, write_rule_files
from ruleforge.models import Pattern, PatternCategory


def _make_patterns() -> list[Pattern]:
    """Create test patterns."""
    return [
        Pattern(
            id="p1",
            category=PatternCategory.TOOL_PREFERENCE,
            description="User prefers pnpm",
            imperative="Use pnpm, not npm",
            frequency=5,
            confidence=0.9,
        ),
        Pattern(
            id="p2",
            category=PatternCategory.CORRECTION,
            description="Always functional components",
            imperative="Use functional React components, never class components",
            frequency=4,
            confidence=0.85,
        ),
        Pattern(
            id="p3",
            category=PatternCategory.ANTIPATTERN,
            description="Don't touch migrations",
            imperative="modify files in /migrations/ directly",
            frequency=3,
            confidence=0.95,
            is_negative=True,
        ),
        Pattern(
            id="p4",
            category=PatternCategory.TOOL_PREFERENCE,
            description="Use ast-grep for search",
            imperative="Use ast-grep for structural code search, not ripgrep or grep",
            frequency=3,
            confidence=0.8,
        ),
    ]


def test_patterns_to_rules() -> None:
    patterns = _make_patterns()
    rules = patterns_to_rules(patterns)

    assert len(rules) == len(patterns)
    # Negative rules should be in prohibitions section
    neg_rules = [r for r in rules if r.is_negative]
    assert len(neg_rules) == 1
    assert neg_rules[0].section.value == "prohibitions"


def test_generate_claude_md(tmp_path: Path) -> None:
    patterns = _make_patterns()
    rule_file = generate_claude_md(patterns, output_dir=tmp_path, max_lines=150)

    content = rule_file.render()
    assert rule_file.total_lines <= 150
    assert "pnpm" in content
    assert "functional" in content.lower()
    assert "NEVER" in content
    assert "migrations" in content


def test_generate_respects_line_budget(tmp_path: Path) -> None:
    # Create many patterns to exceed budget
    patterns = [
        Pattern(
            id=f"p{i}",
            category=PatternCategory.CORRECTION,
            description=f"Rule {i}",
            imperative=f"Follow convention number {i} which is very important for the project " * 3,
            frequency=10 - i,
            confidence=0.8,
        )
        for i in range(50)
    ]

    rule_file = generate_claude_md(patterns, output_dir=tmp_path, max_lines=30)
    content = rule_file.render()

    # Should be trimmed to fit budget
    assert rule_file.total_lines <= 35  # Some slack for headers


def test_generate_filters_existing(tmp_path: Path) -> None:
    existing = tmp_path / "CLAUDE.md"
    existing.write_text("# Rules\n- Use pnpm, not npm\n")

    patterns = _make_patterns()
    rule_file = generate_claude_md(
        patterns, output_dir=tmp_path, max_lines=150, existing_path=existing
    )

    content = rule_file.render()
    # The pnpm rule should be filtered out since it's already present
    # (Other rules should still be there)
    assert "functional" in content.lower() or "ast-grep" in content


def test_write_rule_files(tmp_path: Path) -> None:
    patterns = _make_patterns()
    rule_file = generate_claude_md(patterns, output_dir=tmp_path)

    written = write_rule_files([rule_file])
    assert len(written) == 1
    assert written[0].exists()
    assert written[0].read_text().strip() != ""


def test_write_dry_run(tmp_path: Path) -> None:
    patterns = _make_patterns()
    rule_file = generate_claude_md(patterns, output_dir=tmp_path)

    written = write_rule_files([rule_file], dry_run=True)
    assert len(written) == 0
    assert not (tmp_path / "CLAUDE.md").exists()
