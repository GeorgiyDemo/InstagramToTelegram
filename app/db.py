"""SQLite state: which Instagram posts were already published."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS seen (
    media_id  TEXT PRIMARY KEY,
    permalink TEXT NOT NULL DEFAULT '',
    posted_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def utcnow() -> str:
    """Return the current UTC time as an ISO string."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class StateDB:
    """Small persistent key/value store plus a set of published media ids."""

    def __init__(self, path: Path) -> None:
        """Open the database and create the schema if needed."""
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def close(self) -> None:
        """Close the underlying connection."""
        self._conn.close()

    def is_seen(self, media_id: str) -> bool:
        """Return True when the media id was already published."""
        row = self._conn.execute(
            "SELECT 1 FROM seen WHERE media_id = ?", (media_id,)
        ).fetchone()
        return row is not None

    def mark_seen(self, media_id: str, permalink: str = "") -> None:
        """Remember that a media id was published."""
        self._conn.execute(
            "INSERT OR IGNORE INTO seen (media_id, permalink, posted_at) "
            "VALUES (?, ?, ?)",
            (media_id, permalink, utcnow()),
        )
        self._conn.commit()

    def seen_count(self) -> int:
        """Return the number of stored media ids."""
        row = self._conn.execute("SELECT COUNT(*) FROM seen").fetchone()
        return int(row[0])

    def get_meta(self, key: str, default: str | None = None) -> str | None:
        """Read an arbitrary value from the meta table."""
        row = self._conn.execute(
            "SELECT value FROM meta WHERE key = ?", (key,)
        ).fetchone()
        return row[0] if row else default

    def set_meta(self, key: str, value: str) -> None:
        """Write an arbitrary value to the meta table."""
        self._conn.execute(
            "INSERT INTO meta (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        self._conn.commit()
