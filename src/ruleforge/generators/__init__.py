"""Generate CLAUDE.md, .claude/rules/*.md, and AGENTS.md from extracted patterns."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from ruleforge.models import (
    Pattern,
    PatternCategory,
    Rule,
    RuleFile,
    RuleSection,
)

# Map pattern categories to rule sections
CATEGORY_TO_SECTION: dict[PatternCategory, RuleSection] = {
    PatternCategory.CORRECTION: RuleSection.CODE_STYLE,
    PatternCategory.PREFERENCE: RuleSection.CODE_STYLE,
    PatternCategory.ANTIPATTERN: RuleSection.PROHIBITIONS,
    PatternCategory.TOOL_PREFERENCE: RuleSection.TOOL_PREFERENCES,
    PatternCategory.WORKFLOW: RuleSection.WORKFLOW,
    PatternCategory.ARCHITECTURE: RuleSection.ARCHITECTURE,
    PatternCategory.STYLE: RuleSection.CODE_STYLE,
}


def patterns_to_rules(patterns: list[Pattern]) -> list[Rule]:
    """Convert extracted patterns into output-ready rules."""
    rules: list[Rule] = []
    for pattern in patterns:
        section = CATEGORY_TO_SECTION.get(pattern.category, RuleSection.CODE_STYLE)
        if pattern.is_negative:
            section = RuleSection.PROHIBITIONS

        rules.append(Rule(
            text=pattern.imperative,
            section=section,
            impact_score=pattern.impact_score,
            source_pattern_id=pattern.id,
            is_negative=pattern.is_negative,
        ))

    return rules


def _budget_rules(rules: list[Rule], max_lines: int) -> list[Rule]:
    """Trim rules to fit within line budget, keeping highest-impact ones."""
    # Each rule takes ~1 line (bullet) + section headers (~1 line each)
    sections_needed = len({r.section for r in rules})
    header_lines = sections_needed * 2  # header + blank line after section
    available = max_lines - header_lines - 2  # reserve for top/bottom spacing

    kept: list[Rule] = []
    lines_used = 0
    for rule in sorted(rules, key=lambda r: r.impact_score, reverse=True):
        # Estimate line count for this rule (long rules may wrap)
        rule_lines = max(1, (len(rule.text) + 80) // 80)
        if lines_used + rule_lines > available:
            break
        kept.append(rule)
        lines_used += rule_lines

    return kept


def generate_claude_md(
    patterns: list[Pattern],
    output_dir: Path = Path("."),
    max_lines: int = 150,
    existing_path: Path | None = None,
) -> RuleFile:
    """Generate a CLAUDE.md file from patterns."""
    rules = patterns_to_rules(patterns)
    rules = _budget_rules(rules, max_lines)

    # If existing CLAUDE.md exists, filter out rules that are already present
    if existing_path and existing_path.exists():
        existing_content = existing_path.read_text().lower()
        rules = [
            r for r in rules
            if r.text.lower().strip() not in existing_content
        ]

    return RuleFile(
        path=output_dir / "CLAUDE.md",
        rules=rules,
        format="claude_md",
    )


def generate_claude_rules(
    patterns: list[Pattern],
    output_dir: Path = Path("."),
    max_lines: int = 100,
) -> list[RuleFile]:
    """Generate .claude/rules/*.md files, scoped by glob patterns."""
    # Group patterns by glob scope
    scoped: defaultdict[str, list[Pattern]] = defaultdict(list)
    unscoped: list[Pattern] = []

    for p in patterns:
        if p.glob_scope:
            scoped[p.glob_scope].append(p)
        else:
            unscoped.append(p)

    rule_files: list[RuleFile] = []
    rules_dir = output_dir / ".claude" / "rules"

    # Generate scoped rule files
    for glob, glob_patterns in scoped.items():
        rules = patterns_to_rules(glob_patterns)
        rules = _budget_rules(rules, max_lines)

        # Derive filename from glob: src/**/*.tsx → src-tsx.md
        filename = glob.replace("**/*", "").replace("/", "-").replace("*", "").strip("-.")
        filename = (filename or "scoped") + ".md"

        rule_file = RuleFile(
            path=rules_dir / filename,
            rules=rules,
            format="claude_rules",
        )
        rule_files.append(rule_file)

    # Generate general rules file for unscoped patterns
    if unscoped:
        rules = patterns_to_rules(unscoped)
        rules = _budget_rules(rules, max_lines)
        rule_files.append(RuleFile(
            path=rules_dir / "general.md",
            rules=rules,
            format="claude_rules",
        ))

    return rule_files


def generate_agents_md(
    patterns: list[Pattern],
    output_dir: Path = Path("."),
    max_lines: int = 150,
) -> RuleFile:
    """Generate an AGENTS.md file (cross-tool compatible format)."""
    rules = patterns_to_rules(patterns)
    rules = _budget_rules(rules, max_lines)

    return RuleFile(
        path=output_dir / "AGENTS.md",
        rules=rules,
        format="agents_md",
    )


def generate_all(
    patterns: list[Pattern],
    formats: list[str],
    output_dir: Path = Path("."),
    max_lines: int = 150,
    existing_claude_md: Path | None = None,
) -> list[RuleFile]:
    """Generate all requested output formats."""
    files: list[RuleFile] = []

    if "claude_md" in formats:
        files.append(generate_claude_md(
            patterns, output_dir, max_lines, existing_claude_md,
        ))

    if "claude_rules" in formats:
        files.extend(generate_claude_rules(patterns, output_dir, max_lines))

    if "agents_md" in formats:
        files.append(generate_agents_md(patterns, output_dir, max_lines))

    return files


def write_rule_files(rule_files: list[RuleFile], dry_run: bool = False) -> list[Path]:
    """Write generated rule files to disk. Returns list of written paths."""
    written: list[Path] = []
    for rf in rule_files:
        content = rf.render()
        if dry_run:
            continue
        rf.path.parent.mkdir(parents=True, exist_ok=True)

        # Add glob frontmatter for .claude/rules/ files
        if rf.format == "claude_rules" and rf.rules:
            globs = {r.source_pattern_id for r in rf.rules}
            # Only add frontmatter if we have actual glob patterns from the patterns
            pass

        rf.path.write_text(content)
        written.append(rf.path)

    return written
