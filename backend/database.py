import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

DB_PATH = Path(os.getenv("BRIEFREADY_DB") or Path(__file__).parent / "briefready.db")


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        yield conn
        conn.commit()
    except BaseException:
        try:
            conn.rollback()
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create a new database. Never migrates an existing one automatically."""
    from .migrate import migrate

    with get_connection() as conn:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        exists = conn.execute("SELECT 1 FROM sqlite_master WHERE name='items'").fetchone()
    if exists:
        if version < 2:
            raise RuntimeError("Old database. Run: python -m backend.migrate --apply")
        return
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                original_text TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id INTEGER NOT NULL,
                category TEXT NOT NULL,
                value TEXT NOT NULL,
                label TEXT NOT NULL CHECK(label IN ('CONFIRMED', 'UNCLEAR', 'MISSING')),
                source_quote TEXT,
                conflict_quote TEXT,
                question TEXT,
                edited_by_user INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (request_id) REFERENCES requests(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id INTEGER NOT NULL,
                text TEXT NOT NULL,
                related_item_category TEXT NOT NULL,
                priority INTEGER NOT NULL DEFAULT 3,
                answered INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (request_id) REFERENCES requests(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS versions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id INTEGER NOT NULL,
                brief_snapshot_json TEXT NOT NULL,
                client_reply TEXT,
                changes_summary TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (request_id) REFERENCES requests(id) ON DELETE CASCADE
            );
            """
        )
        conn.commit()
    migrate(DB_PATH)
