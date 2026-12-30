import tempfile, json, unittest
from pathlib import Path
from src.mount import source, library
from src.profiles import parse, select, quarantine
from src.station import open_db, ingest, results, train
from src.drift import references
from src.calibration import guard
from src.sweep import run
from src.wide import labels


class Profiles(unittest.TestCase):
    def test_bank(self):
        with self.assertRaises(ValueError):
            parse(references(1701) * 5)
        with self.assertRaises(ValueError):
            parse(library()[:-1])

    def test_station(self):
        with tempfile.TemporaryDirectory(dir="..") as tmp:
            root = Path(tmp)
            db = open_db(root / "db")
            try:
                data = []
                for seed in (1701, 1702):
                    path = root / str(seed)
                    cal = root / "sensor.cal"
                    cal.write_bytes(references(seed))
                    x, y = source(seed, False, "fixed")
                    path.write_bytes(x.tobytes())
                    ingest(db, str(seed), path, adaptive=True, calibration=cal)
                    data.append(labels(results(db, str(seed)), y))
                v = train(db, "1701", "1702", *data)
                w = json.loads(
                    db.execute(
                        "SELECT weights FROM models WHERE id=?", (v,)
                    ).fetchone()[0]
                )
                x, y = source(2304, False, "known")
                path = root / "file"
                path.write_bytes(x.tobytes())
                bank = root / "file.bank"
                bank.write_bytes(library())
                ingest(db, "test", path, 5177, True, profiles=bank)
                db.close()
                db = open_db(root / "db")
                with self.assertRaisesRegex(ValueError, "reference changed"):
                    ingest(db, "test", path, None, True, calibration=cal)
                ingest(db, "test", path, adaptive=True, profiles=bank)
                actual = results(db, "test")
                vals, info = select(x.tolist(), parse(library())[1])
                ref = run(vals, w, "11")
                guard(ref, vals)
                quarantine(ref, info)
                self.assertEqual(len(actual), 512)
                self.assertTrue(info["switches"])
                for r, t in zip(actual, ref):
                    r.pop("memory", None)
                    t.pop("memory", None)
                    self.assertEqual(r, t)
            finally:
                db.close()
