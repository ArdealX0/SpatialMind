"""CLI reads must never create, migrate, or otherwise modify the database."""
import json
from contextlib import closing
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ReadOnlyCLITests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.db = self.work / "memory.db"

    def cli(self, db, *args):
        return subprocess.run([sys.executable, "-m", "spatialmind", "--db", str(db), *args],
                              cwd=ROOT, capture_output=True, text=True, timeout=15)

    def reads(self, db):
        return (("last-seen", "bottle"), ("history", "bottle"),
                ("zone-changes", "bottle"),
                ("snapshot", "--video", "bench", "--at-ms", "1000"))

    def seed(self, db):
        source = self.work / "rows.jsonl"
        source.write_text(json.dumps(dict(video="bench", object_id="bottle", t_ms=1000,
                                          label="blue bottle", zone="desk",
                                          tracklet_id="track-1")) + "\n", encoding="utf-8")
        result = self.cli(db, "ingest", str(source))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_all_reads_of_missing_database_fail_without_creating_anything(self):
        for args in self.reads(self.db):
            with self.subTest(command=args[0]):
                result = self.cli(self.db, *args)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertFalse(self.db.exists())
        self.assertEqual(list(self.work.iterdir()), [])

    def test_valid_database_reads_preserve_bytes_schema_and_tracklet_data(self):
        self.seed(self.db)
        original_bytes = self.db.read_bytes()
        with closing(sqlite3.connect(self.db)) as connection:
            original_schema = connection.execute(
                "SELECT type,name,sql FROM sqlite_master ORDER BY type,name").fetchall()
            original_row = connection.execute(
                "SELECT video,object_id,t_ms,label,zone,tracklet_id FROM observations").fetchall()

        checks = [(("last-seen", "bottle"), {"video": "bench", "object_id": "bottle",
                  "t_ms": 1000, "label": "blue bottle", "zone": "desk", "tracklet_id": "track-1"}),
                  (("history", "bottle"), [{"video": "bench", "object_id": "bottle",
                  "t_ms": 1000, "label": "blue bottle", "zone": "desk", "tracklet_id": "track-1"}]),
                  (("zone-changes", "bottle"), []),
                  (("snapshot", "--video", "bench", "--at-ms", "1000"), None)]
        for args, expected in checks:
            with self.subTest(command=args[0]):
                result = self.cli(self.db, *args)
                self.assertEqual(result.returncode, 0, result.stderr)
                value = json.loads(result.stdout)
                if expected is not None:
                    self.assertEqual(value, expected)
                else:
                    self.assertEqual(value["objects"][0]["observation"]["tracklet_id"], "track-1")
                self.assertEqual(self.db.read_bytes(), original_bytes)
        with closing(sqlite3.connect(self.db)) as connection:
            self.assertEqual(connection.execute(
                "SELECT type,name,sql FROM sqlite_master ORDER BY type,name").fetchall(), original_schema)
            self.assertEqual(connection.execute(
                "SELECT video,object_id,t_ms,label,zone,tracklet_id FROM observations").fetchall(), original_row)

    def test_unknown_object_keeps_existing_exit_code_contract(self):
        self.seed(self.db)
        for args in (("last-seen", "missing"), ("history", "missing"),
                     ("zone-changes", "missing")):
            with self.subTest(command=args[0]):
                result = self.cli(self.db, *args)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, "")
                self.assertTrue(result.stderr.strip())
        result = self.cli(self.db, "snapshot", "--video", "missing", "--at-ms", "1000")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["objects"], [])

    def test_incompatible_legacy_schema_is_not_migrated_by_reads(self):
        with closing(sqlite3.connect(self.db)) as connection:
            connection.execute("CREATE TABLE observations (legacy_value TEXT)")
        before = self.db.read_bytes()
        for args in self.reads(self.db):
            with self.subTest(command=args[0]):
                result = self.cli(self.db, *args)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertEqual(self.db.read_bytes(), before)
                with closing(sqlite3.connect(self.db)) as connection:
                    self.assertEqual(connection.execute("PRAGMA table_info(observations)").fetchall()[1:], [])
                    self.assertEqual(connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall(),
                        [("observations",)])

    def test_uri_delimiters_in_filename_are_literal(self):
        db = self.work / "scene?#mode=rw.db"
        self.seed(db)
        before = db.read_bytes()
        result = self.cli(db, "last-seen", "bottle")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["tracklet_id"], "track-1")
        self.assertEqual(db.read_bytes(), before)

    def test_symlink_cycle_fails_cleanly_without_creating_database(self):
        db = self.work / "loop.db"
        db.symlink_to(db.name)
        result = self.cli(db, "last-seen", "bottle")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertNotIn("Traceback", result.stderr)
        self.assertTrue(result.stderr.strip())
        self.assertEqual(list(self.work.iterdir()), [db])
        self.assertFalse(db.exists())


if __name__ == "__main__":
    unittest.main()
