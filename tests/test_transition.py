from src.transition import locate, replay
from src.change_test import record, trial
from src.lookup import table, filter_block
from src.portable import package
from pathlib import Path
import unittest, tempfile, subprocess, sys
import numpy as np


class Change(unittest.TestCase):
    def test_location(self):
        rng = np.random.default_rng(2922)
        for d in (2, 8, 15):
            c = [d, 15000, 3000, 8200]
            lut = table(c).tolist()
            x = rng.integers(-1000, 4000, 47).tolist()
            old = rng.integers(-700, 3400, len(x) + d).tolist()
            losses = []
            for i in range(len(x) + 1):
                v = old[d : d + i] + filter_block(x[i:], c, old[i : i + d], lut)[0]
                losses.append(sum(min(0, y + 200) ** 2 for y in v))
            best = [i for i, v in enumerate(losses) if v == min(losses)]
            self.assertEqual(locate(x, old, c, lut), best[len(best) // 2])

    def test_log(self):
        x, _, measure = trial(2701, True, "unknown")
        vals, info, buf = record(x, measure)
        self.assertEqual(replay(x, buf), (vals, info))
        for bad in [buf[:-1], buf + buf, buf[264:] + buf[:264], bytes(len(buf))]:
            with self.assertRaises(ValueError):
                replay(x, bad)

    def test_portable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "station.pyz"
            package(path)
            subprocess.run(
                [sys.executable, "-I", str(path)],
                cwd=tmp,
                check=True,
                capture_output=True,
                timeout=120,
            )
