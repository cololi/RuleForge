"""Tests for effectiveness tracker."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from ruleforge.models import Pattern, PatternCategory, RuleFile
from ruleforge.tracker import RuleTracker


def _make_tracker(tmp_path: Path) -> RuleTracker:
    return RuleTracker(db_path=tmp_path / "test_tracking.db")


def _make_test_pattern() -> Pattern:
    return Pattern(
        id="test_p1",
        category=PatternCategory.CORRECTION,
        description="Test rule",
        imperative="Use pnpm, not npm",
        frequency=5,
        confidence=0.9,
    )


def test_record_generation(tmp_path: Path) -> None:
    tracker = _make_tracker(tmp_path)
    pattern = _make_test_pattern()
    rule_file = RuleFile(path=Path("CLAUDE.md"), rules=[], format="claude_md")

    tracker.record_generation([pattern], [rule_file])

    summary = tracker.get_summary()
    assert summary["active_rules"] == 1
    tracker.close()


def test_record_correction(tmp_path: Path) -> None:
    tracker = _make_tracker(tmp_path)

    tracker.record_correction(
        session_id="sess_001",
        user_message="No, use pnpm!",
        matched_rule_id=None,
    )

    summary = tracker.get_summary()
    assert summary["total_corrections_tracked"] == 1
    assert summary["unmatched_corrections"] == 1
    tracker.close()


def test_get_summary_empty(tmp_path: Path) -> None:
    tracker = _make_tracker(tmp_path)
    summary = tracker.get_summary()

    assert summary["active_rules"] == 0
    assert summary["total_corrections_tracked"] == 0
    tracker.close()


def test_stale_rules_detection(tmp_path: Path) -> None:
    tracker = _make_tracker(tmp_path)
    pattern = _make_test_pattern()
    rule_file = RuleFile(path=Path("CLAUDE.md"), rules=[], format="claude_md")

    tracker.record_generation([pattern], [rule_file])

    # No corrections recorded → should be flagged as stale
    stale = tracker.get_stale_rules(inactive_days=0)
    assert len(stale) >= 1
    assert any(r["id"] == "test_p1" for r in stale)
    tracker.close()
