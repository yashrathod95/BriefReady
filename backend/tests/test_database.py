import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import database


class DatabaseConnectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "connections.sqlite"
        self.path_patch = patch.object(database, "DB_PATH", self.path)
        self.path_patch.start()
        self.addCleanup(self.path_patch.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_connection_closes_after_successful_context(self):
        with database.get_connection() as conn:
            conn.execute("CREATE TABLE sample (value TEXT NOT NULL)")
            conn.execute("INSERT INTO sample VALUES ('saved')")

        with self.assertRaises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")
        with sqlite3.connect(self.path) as check:
            self.assertEqual(check.execute("SELECT value FROM sample").fetchone()[0], "saved")

    def test_connection_rolls_back_and_closes_after_exception(self):
        with database.get_connection() as conn:
            conn.execute("CREATE TABLE sample (value TEXT NOT NULL)")

        with self.assertRaisesRegex(RuntimeError, "test failure"):
            with database.get_connection() as conn:
                conn.execute("INSERT INTO sample VALUES ('must roll back')")
                raise RuntimeError("test failure")

        with self.assertRaises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")
        with sqlite3.connect(self.path) as check:
            self.assertEqual(check.execute("SELECT COUNT(*) FROM sample").fetchone()[0], 0)

    def test_begin_immediate_keeps_commit_and_rollback_semantics(self):
        with database.get_connection() as conn:
            conn.execute("CREATE TABLE sample (value TEXT NOT NULL)")

        with database.get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("INSERT INTO sample VALUES ('committed')")

        with self.assertRaises(ValueError):
            with database.get_connection() as conn:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute("INSERT INTO sample VALUES ('rolled back')")
                raise ValueError("abort transaction")

        with sqlite3.connect(self.path) as check:
            self.assertEqual(check.execute("SELECT value FROM sample").fetchall(), [("committed",)])


if __name__ == "__main__":
    unittest.main()
