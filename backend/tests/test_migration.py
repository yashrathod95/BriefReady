import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import database, migrate

ITEMS = [  # id, category, value, label, quote, edited
    (1, "pages_and_features", "Menu page", "CONFIRMED", "menu page", 0),
    (2, "visual_style", "Modern", "UNCLEAR", "modern", 0),
    (3, "launch_date", "To be confirmed", "MISSING", None, 0),
    (4, "definition_of_done", "Works on mobile", "MISSING", None, 1),
    (5, "content_owner", "Me", "CONFIRMED", "modern", 1),
]


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "t.db"
        # Build the OLD (v0) schema: skip the migration that new databases receive.
        with patch.object(database, "DB_PATH", self.path), patch.object(migrate, "migrate"):
            database.init_db()
        c = sqlite3.connect(self.path)
        c.execute("INSERT INTO requests VALUES (1, 'A modern menu page', 't0')")
        for i, cat, value, label, quote, edited in ITEMS:
            c.execute("INSERT INTO items VALUES (?,1,?,?,?,?,NULL,NULL,?)",
                      (i, cat, value, label, quote, edited))
        c.execute("UPDATE sqlite_sequence SET seq=9 WHERE name='items'")
        c.execute("INSERT INTO versions VALUES (1,1,'[]',NULL,'Initial draft','t0')")
        c.commit()
        c.close()

    def tearDown(self):
        self.tmp.cleanup()

    def query(self, sql):
        c = sqlite3.connect(self.path)
        rows = c.execute(sql).fetchall()
        c.close()
        return rows

    def test_statuses_and_sources(self):
        migrate.migrate(self.path)
        self.assertEqual(self.query("SELECT label, source, needs_clarification FROM items ORDER BY id"), [
            ("CONFIRMED", "client", 0), ("DRAFT", "client", 1), ("MISSING", "none", 0),
            ("DRAFT", "manual", 0), ("DRAFT", "manual", 0)])

    def test_data_preserved_and_change_logged(self):
        cols = "SELECT id, value, source_quote FROM items ORDER BY id"
        before = self.query(cols)
        migrate.migrate(self.path)
        self.assertEqual(self.query(cols), before)
        self.assertEqual(self.query("SELECT brief_snapshot_json, created_at, changes_json FROM versions WHERE id=1"),
                         [("[]", "t0", None)])
        self.assertEqual(self.query("SELECT COUNT(*) FROM versions"), [(2,)])
        self.assertEqual(self.query("SELECT relation FROM evidence WHERE item_id=5"), [("related",)])
        self.assertEqual(self.query("SELECT seq FROM sqlite_sequence WHERE name='items'"), [(9,)])

    def test_running_twice_changes_nothing(self):
        self.assertTrue(migrate.migrate(self.path))
        self.assertFalse(migrate.migrate(self.path))
        self.assertEqual(self.query("SELECT COUNT(*) FROM versions"), [(2,)])

    def test_v1_database_gets_dismissal_flag_without_changing_rows(self):
        migrate.migrate(self.path)
        c = sqlite3.connect(self.path)
        c.execute("PRAGMA user_version = 1")
        c.execute("ALTER TABLE items DROP COLUMN dismissed")
        c.commit()
        c.close()
        before = self.query("SELECT id, value, label FROM items ORDER BY id")
        self.assertTrue(migrate.migrate(self.path))
        self.assertEqual(self.query("SELECT id, value, label FROM items ORDER BY id"), before)
        self.assertEqual(self.query("SELECT dismissed FROM items ORDER BY id"), [(0,)] * len(before))
        self.assertEqual(self.query("PRAGMA user_version"), [(2,)])

    def test_failure_rolls_back(self):
        before = self.path.read_bytes()
        with patch.object(migrate.json, "dumps", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                migrate.migrate(self.path)
        self.assertEqual(self.path.read_bytes(), before)

    def test_backup_matches_source(self):
        copy = migrate.backup(self.path)
        c = sqlite3.connect(copy)
        self.assertEqual(c.execute("SELECT * FROM items ORDER BY id").fetchall(),
                         self.query("SELECT * FROM items ORDER BY id"))
        c.close()


if __name__ == "__main__":
    unittest.main()
