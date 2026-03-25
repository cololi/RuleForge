"""Tests for pattern extraction heuristics."""

from __future__ import annotations

from pathlib import Path

from ruleforge.extractors import (
    extract_correction_pairs,
    extract_negative_rules,
    extract_tool_preferences,
    is_correction,
)
from ruleforge.parsers import parse_session_file


def test_is_correction_detects_no() -> None:
    assert is_correction("No, use pnpm not npm")
    assert is_correction("Actually, we use functional components")
    assert is_correction("I said use ast-grep")
    assert is_correction("Don't modify the migrations folder")


def test_is_correction_rejects_normal() -> None:
    assert not is_correction("Create a new component for the dashboard")
    assert not is_correction("Run the tests please")
    assert not is_correction("What does this function do?")


def test_extract_correction_pairs(sample_session_files: list[Path]) -> None:
    sessions = [parse_session_file(f) for f in sample_session_files if parse_session_file(f)]
    pairs = extract_correction_pairs(sessions)

    assert len(pairs) >= 3  # Multiple corrections across our fixtures
    # Each pair should have required fields
    for pair in pairs:
        assert "session_id" in pair
        assert "user_corrected" in pair
        assert "assistant_said" in pair


def test_extract_tool_preferences(sample_session_files: list[Path]) -> None:
    sessions = [parse_session_file(f) for f in sample_session_files if parse_session_file(f)]
    prefs = extract_tool_preferences(sessions)

    # pnpm and ast-grep should be frequently mentioned in our fixtures
    assert prefs["pnpm"] >= 3
    assert prefs["ast-grep"] >= 2


def test_extract_negative_rules(sample_session_files: list[Path]) -> None:
    sessions = [parse_session_file(f) for f in sample_session_files if parse_session_file(f)]
    negatives = extract_negative_rules(sessions)

    assert len(negatives) >= 1
    # Should find the "never modify migrations" pattern
    actions = [n["action"].lower() for n in negatives]
    assert any("migrat" in a for a in actions)
