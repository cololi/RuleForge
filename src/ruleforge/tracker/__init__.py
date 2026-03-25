"""Track rule effectiveness over time using SQLite."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

from ruleforge.models import Pattern, RuleFile

SCHEMA = """\
CREATE TABLE IF NOT EXISTS generated_rules (
    id TEXT PRIMARY KEY,
    imperative TEXT NOT NULL,
    category TEXT NOT NULL,
    frequency INTEGER NOT NULL,
    confidence REAL NOT NULL,
    generated_at TEXT NOT NULL,
    source_file TEXT NOT NULL,
    active INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS correction_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    timestamp TEXT,
    user_message TEXT NOT NULL,
    matched_rule_id TEXT,
    FOREIGN KEY (matched_rule_id) REFERENCES generated_rules(id)
);

CREATE TABLE IF NOT EXISTS effectiveness_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rule_id TEXT NOT NULL,
    snapshot_date TEXT NOT NULL,
    corrections_before INTEGER NOT NULL,
    corrections_after INTEGER NOT NULL,
    reduction_pct REAL,
    FOREIGN KEY (rule_id) REFERENCES generated_rules(id)
);

CREATE INDEX IF NOT EXISTS idx_corrections_session ON correction_events(session_id);
CREATE INDEX IF NOT EXISTS idx_corrections_rule ON correction_events(matched_rule_id);
CREATE INDEX IF NOT EXISTS idx_snapshots_rule ON effectiveness_snapshots(rule_id);
"""


class RuleTracker:
    """Track generated rules and measure whether they reduce corrections."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: sqlite3.Connection | None = None

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = sqlite3.connect(str(self.db_path))
            self._conn.row_factory = sqlite3.Row
            self._conn.executescript(SCHEMA)
        return self._conn

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    def record_generation(self, patterns: list[Pattern], rule_files: list[RuleFile]) -> None:
        """Record which rules were generated and when."""
        now = datetime.now().isoformat()
        source_files = {rf.path.name for rf in rule_files}
        source_str = ", ".join(sorted(source_files))

        for pattern in patterns:
            self.conn.execute(
                """\
                INSERT OR REPLACE INTO generated_rules
                    (id, imperative, category, frequency, confidence, generated_at, source_file)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pattern.id,
                    pattern.imperative,
                    pattern.category.value,
                    pattern.frequency,
                    pattern.confidence,
                    now,
                    source_str,
                ),
            )
        self.conn.commit()

    def record_correction(
        self,
        session_id: str,
        user_message: str,
        matched_rule_id: str | None = None,
        timestamp: datetime | None = None,
    ) -> None:
        """Record a correction event from a session."""
        self.conn.execute(
            """\
            INSERT INTO correction_events (session_id, timestamp, user_message, matched_rule_id)
            VALUES (?, ?, ?, ?)
            """,
            (
                session_id,
                (timestamp or datetime.now()).isoformat(),
                user_message[:1000],
                matched_rule_id,
            ),
        )
        self.conn.commit()

    def compute_effectiveness(self, rule_id: str, days_before: int = 14, days_after: int = 14) -> dict[str, object]:
        """Compare correction frequency before vs after a rule was generated."""
        row = self.conn.execute(
            "SELECT generated_at FROM generated_rules WHERE id = ?", (rule_id,)
        ).fetchone()

        if not row:
            return {"error": "Rule not found"}

        gen_date = datetime.fromisoformat(row["generated_at"])

        # Count corrections before generation
        before_start = gen_date.replace(day=max(1, gen_date.day - days_before)).isoformat()
        before_count = self.conn.execute(
            """\
            SELECT COUNT(*) as cnt FROM correction_events
            WHERE matched_rule_id = ? AND timestamp < ? AND timestamp >= ?
            """,
            (rule_id, gen_date.isoformat(), before_start),
        ).fetchone()["cnt"]

        # Count corrections after generation
        after_count = self.conn.execute(
            """\
            SELECT COUNT(*) as cnt FROM correction_events
            WHERE matched_rule_id = ? AND timestamp >= ?
            """,
            (rule_id, gen_date.isoformat()),
        ).fetchone()["cnt"]

        reduction = 0.0
        if before_count > 0:
            reduction = ((before_count - after_count) / before_count) * 100

        # Record snapshot
        self.conn.execute(
            """\
            INSERT INTO effectiveness_snapshots
                (rule_id, snapshot_date, corrections_before, corrections_after, reduction_pct)
            VALUES (?, ?, ?, ?, ?)
            """,
            (rule_id, datetime.now().isoformat(), before_count, after_count, reduction),
        )
        self.conn.commit()

        return {
            "rule_id": rule_id,
            "corrections_before": before_count,
            "corrections_after": after_count,
            "reduction_pct": round(reduction, 1),
        }

    def get_stale_rules(self, inactive_days: int = 30) -> list[dict[str, object]]:
        """Find rules that haven't matched any recent corrections (candidates for removal)."""
        rows = self.conn.execute(
            """\
            SELECT r.id, r.imperative, r.category, r.generated_at,
                   MAX(c.timestamp) as last_correction
            FROM generated_rules r
            LEFT JOIN correction_events c ON c.matched_rule_id = r.id
            WHERE r.active = 1
            GROUP BY r.id
            HAVING last_correction IS NULL
               OR julianday('now') - julianday(last_correction) > ?
            ORDER BY last_correction ASC
            """,
            (inactive_days,),
        ).fetchall()

        return [dict(row) for row in rows]

    def get_summary(self) -> dict[str, object]:
        """Get overall tracking summary."""
        total_rules = self.conn.execute(
            "SELECT COUNT(*) as cnt FROM generated_rules WHERE active = 1"
        ).fetchone()["cnt"]

        total_corrections = self.conn.execute(
            "SELECT COUNT(*) as cnt FROM correction_events"
        ).fetchone()["cnt"]

        matched_corrections = self.conn.execute(
            "SELECT COUNT(*) as cnt FROM correction_events WHERE matched_rule_id IS NOT NULL"
        ).fetchone()["cnt"]

        return {
            "active_rules": total_rules,
            "total_corrections_tracked": total_corrections,
            "matched_corrections": matched_corrections,
            "unmatched_corrections": total_corrections - matched_corrections,
        }
