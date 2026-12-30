import sqlite3
import tempfile
import unittest
from pathlib import Path
from src.group_log import Groups


class GroupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "log.db"
        self.log = Groups(self.path, "test", True)
        self.addCleanup(self.log.close)

    def test_atomic_abort(self):
        log = self.log
        log.read(0, 0, bytes(20))
        log.stage(0, [0] * 12)
        log.db.execute(
            "CREATE TRIGGER fault BEFORE INSERT ON decisions BEGIN SELECT RAISE(ABORT,'cut'); END"
        )
        with self.assertRaises(sqlite3.IntegrityError):
            log.commit(10)
        self.assertEqual(log.position(), 0)
        self.assertFalse(log.published())
        self.assertFalse(log.db.execute("SELECT * FROM raw").fetchall())
        log.db.execute("DROP TRIGGER fault")
        log.commit(10)
        self.assertEqual(log.position(), 10)
        self.assertEqual(len(log.published()), 1)
        self.assertEqual(len(log.db.execute("SELECT * FROM raw").fetchall()), 1)

    def test_repeat_conflict(self):
        log = self.log
        log.read(2, 0, bytes(20))
        log.stage(2, [0] * 12)
        log.commit(12)
        with self.assertRaisesRegex(ValueError, "winner"):
            log.read(2, 0, bytes([1]) * 20)
        self.assertEqual(log.read(2, 0, bytes(19) + b"x"), bytes(20))
        log.stage(2, [0] * 11 + [1])
        with self.assertRaisesRegex(ValueError, "delivery"):
            log.commit(13)
        self.assertEqual(log.position(), 12)
        self.assertFalse(log.db.execute("SELECT * FROM repeat").fetchall())
        self.assertEqual(log.published(), {(2, 0): [0] * 12})
