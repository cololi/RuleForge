"""Install RuleForge as a Claude Code hook for automatic analysis."""

from __future__ import annotations

import json
from pathlib import Path

CLAUDE_SETTINGS_PATH = Path.home() / ".claude" / "settings.json"

HOOK_SCRIPT = '''\
#!/usr/bin/env python3
"""RuleForge SessionEnd hook — auto-analyze after every N sessions."""

import json
import os
import sys
from pathlib import Path

COUNTER_FILE = Path.home() / ".ruleforge" / "session_counter.json"
TRIGGER_EVERY = int(os.environ.get("RULEFORGE_EVERY_N", "{every_n}"))


def increment_counter() -> int:
    """Increment and return session counter."""
    COUNTER_FILE.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    if COUNTER_FILE.exists():
        try:
            data = json.loads(COUNTER_FILE.read_text())
            count = data.get("count", 0)
        except (json.JSONDecodeError, KeyError):
            pass
    count += 1
    COUNTER_FILE.write_text(json.dumps({{"count": count}}))
    return count


def main() -> None:
    count = increment_counter()
    if count % TRIGGER_EVERY != 0:
        sys.exit(0)

    # Trigger RuleForge analysis
    import subprocess
    cwd = json.loads(sys.stdin.read() or "{{}}").get("cwd", os.getcwd())
    subprocess.Popen(
        ["ruleforge", "generate", "--project", cwd, "--dry-run"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


if __name__ == "__main__":
    main()
'''


def install_hook(every_n: int = 10) -> None:
    """Install RuleForge as a Claude Code SessionEnd hook."""
    # Write hook script
    hook_dir = Path.home() / ".ruleforge" / "hooks"
    hook_dir.mkdir(parents=True, exist_ok=True)
    hook_file = hook_dir / "session_end.py"
    hook_file.write_text(HOOK_SCRIPT.format(every_n=every_n))
    hook_file.chmod(0o755)

    # Update Claude Code settings
    settings = _load_settings()
    hooks = settings.setdefault("hooks", {})
    session_end_hooks = hooks.setdefault("SessionEnd", [])

    # Check if already installed
    hook_cmd = f"python3 {hook_file}"
    for existing in session_end_hooks:
        if "ruleforge" in str(existing.get("command", "")):
            existing["command"] = hook_cmd
            _save_settings(settings)
            return

    session_end_hooks.append({
        "command": hook_cmd,
        "description": "RuleForge: auto-analyze sessions for rules generation",
    })
    _save_settings(settings)


def uninstall_hook() -> None:
    """Remove RuleForge hook from Claude Code settings."""
    settings = _load_settings()
    hooks = settings.get("hooks", {})
    session_end_hooks = hooks.get("SessionEnd", [])

    hooks["SessionEnd"] = [
        h for h in session_end_hooks
        if "ruleforge" not in str(h.get("command", ""))
    ]
    _save_settings(settings)

    # Clean up hook script
    hook_file = Path.home() / ".ruleforge" / "hooks" / "session_end.py"
    if hook_file.exists():
        hook_file.unlink()


def _load_settings() -> dict:  # type: ignore[type-arg]
    if CLAUDE_SETTINGS_PATH.exists():
        return json.loads(CLAUDE_SETTINGS_PATH.read_text())
    return {}


def _save_settings(settings: dict) -> None:  # type: ignore[type-arg]
    CLAUDE_SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    CLAUDE_SETTINGS_PATH.write_text(json.dumps(settings, indent=2) + "\n")
