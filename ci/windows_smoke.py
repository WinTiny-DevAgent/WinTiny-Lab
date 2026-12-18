"""Dependency-free native CI smoke checks. No external data or network requests."""
from contextlib import closing
from pathlib import Path
import json
import platform
import sqlite3
import subprocess
import sys
import tempfile
import unittest


class ForcedRollback(Exception):
    pass


class WindowsSmoke(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="wintiny-")
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name) / "WinTiny_\u00e5\u00e4\u00f6_\u65e5\u672c\u8a9e"
        self.directory.mkdir()

    def test_unicode_path_bytes(self):
        path = self.directory / "fixture with spaces.txt"
        payload = "WinTiny\n\u00e5\u00e4\u00f6 \u65e5\u672c\u8a9e\n".encode("utf-8")
        path.write_bytes(payload)
        self.assertEqual(path.read_bytes(), payload)
        path.rename(self.directory / "renamed.txt")
        self.assertFalse(path.exists())

    def test_sqlite_persists_after_process_reopen_and_rollback(self):
        path = self.directory / "state with spaces.sqlite"
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE state (id INTEGER PRIMARY KEY, value TEXT NOT NULL)")
            db.execute("INSERT INTO state VALUES (?, ?)", (1, "committed"))

        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute("SELECT id, value FROM state").fetchall(),
                             [(1, "committed")])
            with self.assertRaises(ForcedRollback), db:
                db.execute("INSERT INTO state VALUES (?, ?)", (2, "rolled back"))
                raise ForcedRollback

        child = (
            "from contextlib import closing; import json, sqlite3, sys\n"
            "with closing(sqlite3.connect(sys.argv[1])) as db:\n"
            "    print(json.dumps(db.execute('SELECT id, value FROM state ORDER BY id').fetchall()))"
        )
        result = subprocess.run(
            [sys.executable, "-I", "-c", child, str(path)],
            check=True, capture_output=True, encoding="utf-8", timeout=15,
        )
        self.assertEqual(json.loads(result.stdout), [[1, "committed"]])
        path.unlink()  # Also detects handles left open on Windows.
        self.assertFalse(path.exists())


if __name__ == "__main__":
    print(f"OS: {platform.platform()} | Python: {platform.python_version()} | SQLite: {sqlite3.sqlite_version}", flush=True)
    unittest.main(verbosity=2)
