"""Domain models for RuleForge."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from pathlib import Path

from pydantic import BaseModel, Field


# ── Session Models ──────────────────────────────────────────────


class MessageRole(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL_USE = "tool_use"
    TOOL_RESULT = "tool_result"


class SessionMessage(BaseModel):
    role: MessageRole
    content: str
    timestamp: datetime | None = None
    tool_name: str | None = None
    tool_input: dict | None = None  # type: ignore[type-arg]


class Session(BaseModel):
    session_id: str
    project_path: Path
    messages: list[SessionMessage]
    started_at: datetime | None = None
    ended_at: datetime | None = None
    summary: str | None = None

    @property
    def user_messages(self) -> list[SessionMessage]:
        return [m for m in self.messages if m.role == MessageRole.USER]

    @property
    def corrections(self) -> list[tuple[SessionMessage, SessionMessage]]:
        """Find user→assistant→user triplets where user corrects assistant."""
        pairs: list[tuple[SessionMessage, SessionMessage]] = []
        for i in range(2, len(self.messages)):
            if (
                self.messages[i].role == MessageRole.USER
                and self.messages[i - 1].role == MessageRole.ASSISTANT
                and self.messages[i - 2].role == MessageRole.USER
            ):
                pairs.append((self.messages[i - 1], self.messages[i]))
        return pairs


# ── Pattern Models ──────────────────────────────────────────────


class PatternCategory(str, Enum):
    CORRECTION = "correction"          # User corrected agent behavior
    PREFERENCE = "preference"          # User consistently chose option A over B
    ANTIPATTERN = "antipattern"        # "Don't do X" signals
    TOOL_PREFERENCE = "tool_preference"  # Preferred tools/commands
    WORKFLOW = "workflow"              # Consistent task sequences
    ARCHITECTURE = "architecture"      # Structural decisions
    STYLE = "style"                   # Code style / naming / formatting


class PatternEvidence(BaseModel):
    session_id: str
    timestamp: datetime | None = None
    user_message: str
    assistant_context: str | None = None


class Pattern(BaseModel):
    """A recurring pattern extracted from conversation history."""
    id: str = Field(description="Unique pattern identifier")
    category: PatternCategory
    description: str = Field(description="Human-readable description of the pattern")
    imperative: str = Field(description="Rule in imperative voice, ready for CLAUDE.md")
    frequency: int = Field(description="Number of sessions where this pattern appeared")
    confidence: float = Field(ge=0.0, le=1.0, description="Confidence score from classifier")
    evidence: list[PatternEvidence] = Field(default_factory=list)
    glob_scope: str | None = Field(
        default=None,
        description="File glob if this rule is path-specific (e.g., 'src/**/*.tsx')",
    )
    is_negative: bool = Field(default=False, description="Whether this is a NEVER/DON'T rule")
    first_seen: datetime | None = None
    last_seen: datetime | None = None

    @property
    def impact_score(self) -> float:
        """Combined score for ranking: frequency × confidence."""
        return self.frequency * self.confidence


# ── Rule Models ─────────────────────────────────────────────────


class RuleSection(str, Enum):
    PROJECT_OVERVIEW = "project_overview"
    TECH_STACK = "tech_stack"
    CODE_STYLE = "code_style"
    COMMANDS = "commands"
    TOOL_PREFERENCES = "tool_preferences"
    ARCHITECTURE = "architecture"
    PROHIBITIONS = "prohibitions"
    WORKFLOW = "workflow"


class Rule(BaseModel):
    """A single rule ready for output."""
    text: str = Field(description="The rule text in imperative voice")
    section: RuleSection
    impact_score: float
    source_pattern_id: str
    is_negative: bool = Field(default=False, description="Whether this is a NEVER/DON'T rule")


class RuleFile(BaseModel):
    """A complete generated rules file."""
    path: Path
    rules: list[Rule]
    total_lines: int = 0
    format: str  # claude_md, claude_rules, agents_md
    generated_at: datetime = Field(default_factory=datetime.now)

    def render(self) -> str:
        """Render rules to formatted markdown string."""
        sections: dict[RuleSection, list[Rule]] = {}
        for rule in sorted(self.rules, key=lambda r: r.impact_score, reverse=True):
            sections.setdefault(rule.section, []).append(rule)

        lines: list[str] = []
        section_headers = {
            RuleSection.PROJECT_OVERVIEW: "# Project",
            RuleSection.TECH_STACK: "# Tech Stack",
            RuleSection.CODE_STYLE: "# Code Style",
            RuleSection.COMMANDS: "# Commands",
            RuleSection.TOOL_PREFERENCES: "# Tool Preferences",
            RuleSection.ARCHITECTURE: "# Architecture",
            RuleSection.PROHIBITIONS: "# Prohibitions",
            RuleSection.WORKFLOW: "# Workflow",
        }

        for section_key in RuleSection:
            if section_key not in sections:
                continue
            lines.append(section_headers[section_key])
            for rule in sections[section_key]:
                prefix = "- NEVER " if rule.is_negative else "- "
                lines.append(f"{prefix}{rule.text}")
            lines.append("")

        content = "\n".join(lines).strip() + "\n"
        self.total_lines = content.count("\n") + 1
        return content
