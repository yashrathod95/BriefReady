"""Schema v1 migration. Dry run on a copy by default; --apply backs up, then migrates."""
import json
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from .database import DB_PATH

VERSION = 2
KEPT = ("id", "request_id", "category", "value", "source_quote",
        "conflict_quote", "question", "edited_by_user")


def _norm(text):
    return " ".join((text or "").lower().split())


def classify(item, original_text):
    """Return (status, source, needs_clarification) for a pre-v1 row."""
    value = (item["value"] or "").strip()
    if not value or value.lower() == "to be confirmed":
        return "MISSING", "none", 0
    quoted = bool(item["source_quote"]) and _norm(item["source_quote"]) in _norm(original_text)
    if item["edited_by_user"]:
        return "DRAFT", "manual", int(item["label"] == "UNCLEAR")
    if item["label"] == "CONFIRMED" and quoted and not item["conflict_quote"]:
        return "CONFIRMED", "client", 0
    return "DRAFT", "client" if quoted else "unverified", 1


def backup(path):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    target = Path(f"{path}.bak-{stamp}")
    src, dst = sqlite3.connect(path), sqlite3.connect(target)
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
    return target


def _rows(conn, sql):
    return [tuple(r) for r in conn.execute(sql)]


def _upgrade(conn):
    checks = {
        "requests": "SELECT * FROM requests ORDER BY id",
        "items": f"SELECT {', '.join(KEPT)} FROM items ORDER BY id",
        "questions": "SELECT * FROM questions ORDER BY id",
        "versions": "SELECT id, request_id, brief_snapshot_json, client_reply, "
                    "changes_summary, created_at FROM versions ORDER BY id",
    }
    before = {name: _rows(conn, sql) for name, sql in checks.items()}
    seq = conn.execute("SELECT seq FROM sqlite_sequence WHERE name='items'").fetchone()
    old = conn.execute(
        "SELECT i.*, r.original_text FROM items i JOIN requests r ON r.id=i.request_id ORDER BY i.id"
    ).fetchall()

    conn.execute("""CREATE TABLE items_new (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        request_id INTEGER NOT NULL,
        category TEXT NOT NULL,
        value TEXT NOT NULL,
        label TEXT NOT NULL CHECK(label IN ('CONFIRMED','DRAFT','MISSING')),
        source_quote TEXT,
        conflict_quote TEXT,
        question TEXT,
        edited_by_user INTEGER NOT NULL DEFAULT 0,
        source TEXT NOT NULL DEFAULT 'none'
            CHECK(source IN ('client','manual','unverified','none')),
        needs_clarification INTEGER NOT NULL DEFAULT 0,
        pending_value TEXT,
        delivery_status TEXT NOT NULL DEFAULT 'not_started'
            CHECK(delivery_status IN ('not_started','done')),
        FOREIGN KEY (request_id) REFERENCES requests(id) ON DELETE CASCADE)""")

    changes, evidence = {}, []
    for row in old:
        status, source, needs = classify(row, row["original_text"])
        conn.execute(
            f"INSERT INTO items_new ({', '.join(KEPT)}, label, source, needs_clarification) "
            f"VALUES ({', '.join('?' * (len(KEPT) + 3))})",
            (*[row[k] for k in KEPT], status, source, needs),
        )
        if row["source_quote"]:
            relation = "related" if source != "client" else "supports"
            evidence.append((row["id"], row["source_quote"], relation))
        if row["conflict_quote"]:
            evidence.append((row["id"], row["conflict_quote"], "conflicts"))
        if status != row["label"]:
            changes.setdefault(row["request_id"], []).append({
                "item_id": row["id"], "category": row["category"], "field": "status",
                "old": row["label"], "new": status, "source": "migration"})

    conn.execute("DROP TABLE items")
    conn.execute("ALTER TABLE items_new RENAME TO items")
    if seq:  # never reuse the id of a previously deleted item
        conn.execute("DELETE FROM sqlite_sequence WHERE name IN ('items','items_new')")
        conn.execute("INSERT INTO sqlite_sequence (name, seq) VALUES ('items', ?)", (seq[0],))
    conn.execute("""CREATE TABLE evidence (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        item_id INTEGER NOT NULL,
        quote TEXT NOT NULL,
        relation TEXT NOT NULL CHECK(relation IN ('supports','conflicts','related','superseded')),
        recorded_at TEXT,
        FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE)""")
    # recorded_at stays NULL: the old schema never stored when a quote was captured.
    conn.executemany("INSERT INTO evidence (item_id, quote, relation) VALUES (?,?,?)", evidence)
    conn.execute("ALTER TABLE versions ADD COLUMN changes_json TEXT")

    for name, sql in checks.items():
        if _rows(conn, sql) != before[name]:
            raise RuntimeError(f"Migration check failed: {name} changed")

    now = datetime.now(timezone.utc).isoformat()
    for request_id, entry in changes.items():
        snapshot = [dict(r) for r in conn.execute(
            "SELECT * FROM items WHERE request_id=? ORDER BY id", (request_id,))]
        conn.execute(
            "INSERT INTO versions (request_id, brief_snapshot_json, client_reply, "
            "changes_summary, created_at, changes_json) VALUES (?,?,NULL,?,?,?)",
            (request_id, json.dumps(snapshot), "Migrated to new status model",
             now, json.dumps(entry)))
    if conn.execute("PRAGMA foreign_key_check").fetchall():
        raise RuntimeError("Migration check failed: foreign keys")


def _upgrade_v2(conn):
    """Add a persisted dismissal flag without changing existing requirement data."""
    columns = {row[1] for row in conn.execute("PRAGMA table_info(items)")}
    if "dismissed" not in columns:
        conn.execute("ALTER TABLE items ADD COLUMN dismissed INTEGER NOT NULL DEFAULT 0 CHECK(dismissed IN (0,1))")


def migrate(path=DB_PATH):
    """Migrate the file in place inside one transaction. Returns False if already done."""
    conn = sqlite3.connect(path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version >= VERSION:
            return False
        conn.execute("BEGIN IMMEDIATE")
        try:
            if version < 1:
                _upgrade(conn)
                version = 1
            if version < 2:
                _upgrade_v2(conn)
            conn.execute(f"PRAGMA user_version = {VERSION}")
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        return True
    finally:
        conn.close()


def summary(path):
    conn = sqlite3.connect(path)
    out = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
           for t in ("requests", "items", "questions", "versions")}
    out["statuses"] = dict(conn.execute("SELECT label, COUNT(*) FROM items GROUP BY label"))
    conn.close()
    return out


if __name__ == "__main__":
    if not Path(DB_PATH).exists():
        sys.exit(f"No database at {DB_PATH}")
    if "--apply" in sys.argv:
        print("Backup:", backup(DB_PATH))
        print("Migrated" if migrate(DB_PATH) else "Already migrated", summary(DB_PATH))
    else:
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "copy.db"
            shutil.copy(DB_PATH, copy)
            print("Before:", summary(copy))
            migrate(copy)
            print("After (copy only):", summary(copy))
