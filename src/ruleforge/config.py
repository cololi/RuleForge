"""Configuration model for RuleForge."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field


class AnalyzerConfig(BaseModel):
    min_frequency: int = Field(default=3, description="Min sessions with same correction to emit a rule")
    lookback_days: int = Field(default=30, description="How far back to analyze")
    provider: Literal["anthropic", "openai", "local"] = "anthropic"
    model: str = "claude-haiku-4-5-20251001"
    max_sessions: int | None = Field(default=None, description="Cap sessions to analyze (for cost control)")


class GeneratorConfig(BaseModel):
    formats: list[Literal["claude_md", "claude_rules", "agents_md"]] = Field(
        default=["claude_md", "claude_rules"]
    )
    max_lines: int = Field(default=150, description="Max lines per generated file")
    merge_strategy: Literal["append", "replace", "interactive"] = "interactive"
    output_dir: Path = Field(default=Path("."), description="Where to write generated files")


class TrackerConfig(BaseModel):
    enabled: bool = True
    db_path: Path = Field(default=Path(".ruleforge/tracking.db"))


class HookConfig(BaseModel):
    every_n_sessions: int = 10
    event: Literal["SessionEnd", "PreCompact"] = "SessionEnd"


class RuleForgeConfig(BaseModel):
    analyzer: AnalyzerConfig = Field(default_factory=AnalyzerConfig)
    generator: GeneratorConfig = Field(default_factory=GeneratorConfig)
    tracker: TrackerConfig = Field(default_factory=TrackerConfig)
    hook: HookConfig = Field(default_factory=HookConfig)

    @classmethod
    def load(cls, path: Path | None = None) -> RuleForgeConfig:
        """Load config from ruleforge.yaml, falling back to defaults."""
        candidates = [path] if path else [Path("ruleforge.yaml"), Path(".ruleforge/config.yaml")]
        for candidate in candidates:
            if candidate and candidate.exists():
                raw = yaml.safe_load(candidate.read_text())
                return cls.model_validate(raw or {})
        return cls()

    def save(self, path: Path) -> None:
        """Write config to YAML file."""
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.dump(self.model_dump(mode="json"), default_flow_style=False, sort_keys=False))
