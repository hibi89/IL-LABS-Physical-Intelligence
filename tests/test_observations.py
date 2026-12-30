import json, sqlite3, struct, tempfile, unittest
from pathlib import Path
from src.measurement_log import Observations
from src.receiver import deliver, initialize


def report(n):
    p = Path(__file__).resolve().parents[1] / f"reports/pd{n}-v1/run.json"
    return json.loads(p.read_text())


class Measurement(unittest.TestCase):
    def test_observations(self):
        with tempfile.TemporaryDirectory(dir="..") as tmp:
            p = Path(tmp) / "test.db"
            old = struct.pack("<5i", 2, 412, 400, 333, 425)
            new = struct.pack("<5i", 2, 412, 401, 333, 425)
            d = Observations(p, "job", True)
            self.assertEqual(d.read(2, 129, old), old)
            d.close()
            with self.assertRaisesRegex(ValueError, "wrong job"):
                Observations(p, "different")
            d = Observations(p, "job")
            try:
                self.assertEqual(d.read(2, 129, new), old)
                with self.assertRaisesRegex(ValueError, "changed winner"):
                    d.read(2, 129, struct.pack("<5i", 1, 412, 333, 400, 425))
                self.assertEqual(
                    d.db.execute("SELECT value FROM raw").fetchone()[0], old
                )
                self.assertEqual(
                    d.db.execute("SELECT count(*) FROM repeat").fetchone()[0], 2
                )
                d.db.execute("UPDATE raw SET value=?", (new,))
                d.db.commit()
                with self.assertRaisesRegex(ValueError, "damaged observation"):
                    d.read(2, 129, new)
            finally:
                d.close()

    def test_conflicting_delivery(self):
        db = sqlite3.connect(":memory:")
        try:
            initialize(db)
            (stream, k), old, new = report(41)["rejected"][0]
            self.assertEqual(old[:8], new[:8])
            self.assertEqual(k, old[0])
            self.assertTrue(deliver(db, stream, old))
            db.commit()
            with self.assertRaisesRegex(ValueError, "conflicting delivery"):
                deliver(db, stream, new)
            self.assertEqual(
                json.loads(db.execute("SELECT data FROM events").fetchone()[0]), old
            )
        finally:
            db.close()

    def test_dma(self):
        r = report(40)
        for key in ("", "leak_"):
            a, b = r[key + "scalar"], r[key + "dma"]
            for field in ("digest", "holds", "payload_bytes", "crossing"):
                self.assertEqual(a[field], b[field])
            self.assertEqual(b["crossing"], 209)
            self.assertEqual(b["descriptors"], 985)
            self.assertEqual(b["delays"]["dma_read"], 61440)
            self.assertEqual(b["transfers"]["sample"], 30720)
            self.assertEqual(b["delays"]["setup"], 985 * 6)
            self.assertEqual(b["total"], b["arm"] + sum(b["delays"].values()))
        self.assertEqual(r["bad"][::3], [5, 41])

    def test_latch(self):
        r = report(41)
        self.assertEqual(r["early_loss"]["worst"], 10)
        self.assertEqual(r["late_loss"]["grade"]["race_wrong"], [3572, 5099])
        self.assertEqual(r["early_loss"]["grade"]["race_wrong"], [])
        r = report(42)["cases"]
        self.assertEqual(len(r), 5)
        for case in r:
            self.assertEqual(case["wrong"], [])
            self.assertEqual(
                case["pending"]["count"] == 2, case["restored"] is not None
            )
            if case["restored"] is not None:
                self.assertEqual(case["pending"]["latch"], case["restored"])
            for _, old, new in case["changed"]:
                self.assertEqual(old[:8], new[:8])
        self.assertEqual(sum(len(c["receipt"]["rejected"]) for c in r), 7)

    def test_wal_reopen(self):
        with tempfile.TemporaryDirectory(dir="..") as tmp:
            p = Path(tmp) / "journal.db"
            d = Observations(p, "case", True, True)
            old = struct.pack("<5i", 0, 320, 415, 421, 400)
            self.assertEqual(d.read(2, 7, old), old)
            d.close()
            d = Observations(p, "case", wal=True)
            try:
                self.assertEqual(d.read(2, 7, old), old)
                self.assertEqual(d.reused, 1)
            finally:
                d.close()

    def test_raw_replay(self):
        before = report(42)["cases"]
        after = report(43)["cases"]
        self.assertEqual(len(after), 5)
        for a, b in zip(before, after):
            self.assertEqual(
                (a["seed"], a["leak"], a["cursor"]), (b["seed"], b["leak"], b["cut"])
            )
            self.assertEqual(b["receipt"], dict(accepted=640, duplicate=3, rejected=[]))
            self.assertFalse(b["wrong"])
            self.assertEqual(b["measurement_bytes"], 20 * (b["total"] + b["reused"]))
            for _, _, old, new in b["changes"]:
                self.assertEqual(old[0], new[0])
                self.assertNotEqual(old[1:], new[1:])
        self.assertEqual(sum(len(b["changes"]) for b in after), 11)
        self.assertEqual(report(44)["recovered"], [16, 16])
