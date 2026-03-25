"""Parse Claude Code JSONL session transcripts."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from ruleforge.models import MessageRole, Session, SessionMessage


# Default Claude Code session storage location
CLAUDE_PROJECTS_DIR = Path.home() / ".claude" / "projects"


def discover_session_files(
    project_path: Path | None = None,
    base_dir: Path = CLAUDE_PROJECTS_DIR,
) -> list[Path]:
    """Find all JSONL session files, optionally filtered by project."""
    if not base_dir.exists():
        return []

    pattern = "**/*.jsonl"
    candidates = sorted(base_dir.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)

    if project_path is None:
        return candidates

    # Claude Code encodes project paths in the directory name
    # e.g., ~/.claude/projects/-Users-cololi-myproject/
    encoded = str(project_path).replace("/", "-").lstrip("-")
    return [f for f in candidates if encoded in str(f.parent.name)]


def parse_jsonl_message(line: dict) -> SessionMessage | None:  # type: ignore[type-arg]
    """Parse a single JSONL line into a SessionMessage."""
    msg_type = line.get("type", "")

    # Map Claude Code message types to our roles
    role_map: dict[str, MessageRole] = {
        "human": MessageRole.USER,
        "assistant": MessageRole.ASSISTANT,
        "system": MessageRole.SYSTEM,
        "tool_use": MessageRole.TOOL_USE,
        "tool_result": MessageRole.TOOL_RESULT,
    }

    role = role_map.get(msg_type)
    if role is None:
        return None

    # Extract text content from various message formats
    content = ""
    message_data = line.get("message", {})

    if isinstance(message_data, str):
        content = message_data
    elif isinstance(message_data, dict):
        raw_content = message_data.get("content", "")
        if isinstance(raw_content, str):
            content = raw_content
        elif isinstance(raw_content, list):
            # Content blocks: [{"type": "text", "text": "..."}, ...]
            text_parts = [
                block.get("text", "")
                for block in raw_content
                if isinstance(block, dict) and block.get("type") == "text"
            ]
            content = "\n".join(text_parts)

    # Extract timestamp
    ts_raw = line.get("timestamp") or line.get("ts")
    timestamp = None
    if ts_raw:
        try:
            if isinstance(ts_raw, (int, float)):
                timestamp = datetime.fromtimestamp(ts_raw / 1000, tz=timezone.utc)
            else:
                timestamp = datetime.fromisoformat(str(ts_raw))
        except (ValueError, OSError):
            pass

    # Extract tool info
    tool_name = None
    tool_input = None
    if msg_type == "tool_use":
        tool_name = line.get("tool_name") or message_data.get("name")
        tool_input = line.get("tool_input") or message_data.get("input")

    return SessionMessage(
        role=role,
        content=content,
        timestamp=timestamp,
        tool_name=tool_name,
        tool_input=tool_input,
    )


def parse_session_file(path: Path) -> Session | None:
    """Parse a single JSONL session file into a Session object."""
    messages: list[SessionMessage] = []

    try:
        with open(path, encoding="utf-8") as f:
            for line_str in f:
                line_str = line_str.strip()
                if not line_str:
                    continue
                try:
                    line_data = json.loads(line_str)
                except json.JSONDecodeError:
                    continue

                msg = parse_jsonl_message(line_data)
                if msg and msg.content.strip():
                    messages.append(msg)
    except (OSError, UnicodeDecodeError):
        return None

    if not messages:
        return None

    # Derive session metadata
    session_id = path.stem
    project_path = _decode_project_path(path.parent.name)
    timestamps = [m.timestamp for m in messages if m.timestamp]

    return Session(
        session_id=session_id,
        project_path=Path(project_path),
        messages=messages,
        started_at=min(timestamps) if timestamps else None,
        ended_at=max(timestamps) if timestamps else None,
    )


def parse_all_sessions(
    project_path: Path | None = None,
    base_dir: Path = CLAUDE_PROJECTS_DIR,
    lookback_days: int = 30,
    max_sessions: int | None = None,
) -> list[Session]:
    """Parse all session files, with optional filters."""
    from datetime import timedelta

    cutoff = datetime.now(tz=timezone.utc) - timedelta(days=lookback_days)
    files = discover_session_files(project_path=project_path, base_dir=base_dir)

    sessions: list[Session] = []
    for f in files:
        # Quick mtime check before full parse
        mtime = datetime.fromtimestamp(f.stat().st_mtime, tz=timezone.utc)
        if mtime < cutoff:
            continue

        session = parse_session_file(f)
        if session:
            sessions.append(session)

        if max_sessions and len(sessions) >= max_sessions:
            break

    return sessions


def _decode_project_path(encoded_name: str) -> str:
    """Decode Claude Code's directory name back to a path.

    Claude Code encodes project paths by replacing '/' with '-' and
    removing the leading separator, e.g.:
        /Users/cololi/myproject → -Users-cololi-myproject
    """
    if not encoded_name:
        return "/"
    return "/" + encoded_name.lstrip("-").replace("-", "/")
