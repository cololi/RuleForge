"""Tests for Claude Code session log parser."""

from __future__ import annotations

from pathlib import Path

from ruleforge.models import MessageRole
from ruleforge.parsers import parse_session_file


def test_parse_session_file(sample_session_files: list[Path]) -> None:
    """Test that a sample JSONL file is parsed into a Session."""
    assert len(sample_session_files) >= 1
    session = parse_session_file(sample_session_files[0])

    assert session is not None
    assert len(session.messages) > 0
    assert session.started_at is not None
    assert session.ended_at is not None


def test_parse_extracts_user_messages(sample_session_files: list[Path]) -> None:
    """Test that user messages are correctly identified."""
    session = parse_session_file(sample_session_files[0])
    assert session is not None

    user_msgs = session.user_messages
    assert len(user_msgs) >= 3
    assert all(m.role == MessageRole.USER for m in user_msgs)


def test_parse_extracts_corrections(sample_session_files: list[Path]) -> None:
    """Test that correction pairs (assistant → user correction) are detected."""
    session = parse_session_file(sample_session_files[0])
    assert session is not None

    corrections = session.corrections
    # At least some user→assistant→user triplets should be found
    assert len(corrections) >= 1
    for assistant_msg, user_correction in corrections:
        assert assistant_msg.role == MessageRole.ASSISTANT
        assert user_correction.role == MessageRole.USER


def test_parse_handles_tool_use(sample_session_files: list[Path]) -> None:
    """Test that tool_use messages are parsed."""
    session = parse_session_file(sample_session_files[0])
    assert session is not None

    tool_msgs = [m for m in session.messages if m.role == MessageRole.TOOL_USE]
    # Our fixture has at least one tool_use entry
    assert len(tool_msgs) >= 1


def test_parse_empty_file(tmp_path: Path) -> None:
    """Test parsing an empty file returns None."""
    empty_file = tmp_path / "empty.jsonl"
    empty_file.write_text("")
    assert parse_session_file(empty_file) is None


def test_parse_malformed_json(tmp_path: Path) -> None:
    """Test parsing malformed JSON lines are skipped gracefully."""
    bad_file = tmp_path / "bad.jsonl"
    bad_file.write_text("not json\n{invalid\n")
    assert parse_session_file(bad_file) is None


def test_parse_multiple_sessions(sample_session_files: list[Path]) -> None:
    """Test parsing multiple session files."""
    sessions = [parse_session_file(f) for f in sample_session_files]
    valid = [s for s in sessions if s is not None]
    assert len(valid) == len(sample_session_files)
    # Each session should have a unique session_id
    ids = [s.session_id for s in valid]
    assert len(set(ids)) == len(ids)
