"""Cross-check recorded interruption totals independently of the emulator."""

import json
from pathlib import Path
import unittest
import numpy as np


class Trace(unittest.TestCase):
    def test_totals(self):
        for name in ["pd07-v1", "pd08-v1"]:
            path = Path("reports") / name / "run.json"
            if not path.exists():
                self.skipTest("run the ARM checkpoint study")
            report = json.loads(path.read_text())
            self.assertEqual(
                [r["stream"] for r in report["runs"]], list(range(2602, 2612))
            )
            for r in report["runs"]:
                self.assertEqual(r["events"], 512)
                self.assertEqual(len(r["ids"]), 512)
                self.assertTrue((np.diff(r["ids"]) > 0).all())
                self.assertGreaterEqual(r["retries"], r["lost_ack"])
                size = 628 if name.startswith("pd07") else 228
                bank = 0 if size == 628 else 416
                low = bank + (r["commits"] + 1) * size
                self.assertLessEqual(low, r["bytes"])
                self.assertLessEqual(r["bytes"], low + r["cuts"] * (size - 1))
            total = sum(r["bytes"] for r in report["runs"])
            self.assertEqual(total, report.get("totals", report)["bytes"])

    def test_replay_key(self):
        import sqlite3
        from src.receiver import initialize, deliver

        db = sqlite3.connect(":memory:")
        initialize(db)
        self.assertTrue(deliver(db, 1, [10, 0]))
        db.commit()
        self.assertFalse(deliver(db, 1, [10, 0]))
        db.commit()
        self.assertRaises(ValueError, deliver, db, 1, [10, 1])
        self.assertTrue(deliver(db, 2, [10, 1]))
        db.commit()
        self.assertEqual(db.execute("select count(*) from events").fetchone()[0], 2)
        db.close()
