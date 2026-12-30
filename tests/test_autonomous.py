import json, unittest
from pathlib import Path


def result(n):
    return json.loads(
        (Path(__file__).resolve().parents[1] / f"reports/pd{n}-v1/run.json").read_text()
    )


class Autonomous(unittest.TestCase):
    def test_totals(self):
        old, new = result(32), result(33)
        for r in [old["31"], old["32"], new["33"], new["33table"]]:
            self.assertEqual(r["sum"], sum(r["totals"].values()))
            self.assertEqual(
                r["totals"]["read"],
                sum(read for stream in r["traces"] for read, _ in stream),
            )
            self.assertEqual(r["events"], 1664)
            self.assertEqual(r["saves"], 22)
            self.assertTrue(
                all(t["32"]["first"] is None for t in r["timings"].values())
            )
        self.assertGreater(old["32"]["sum"], old["31"]["sum"])
        self.assertLess(new["33"]["sum"], old["31"]["sum"])
        self.assertLess(new["33table"]["sum"], new["33"]["sum"])
        self.assertLess(new["33"]["peaks"]["probe"], new["33table"]["peaks"]["probe"])

    def test_cuts(self):
        rows = result(33)["cuts"]
        grid = {
            (d, n, m)
            for d in range(2, 16)
            for n in [0, 1, 2, 15, 16, 63, 128, 255, 256]
            for m in range(4)
        }
        self.assertEqual(len(rows), len(grid))
        self.assertEqual({tuple(r[:3]) for r in rows}, grid)
        for d, n, mode, start, cut in rows:
            self.assertTrue(start <= cut <= start + n <= 384)
            if not mode:
                self.assertEqual(cut, start + (n + 1) // 2)

    def test_boot(self):
        r = result(34)
        self.assertLessEqual(r["rom"], 65536)
        self.assertLessEqual(r["static"] + 4096, 16384)
        for k in ["normal", "resumed"]:
            self.assertEqual(r[k]["cursor"], 2059)
            self.assertEqual(r[k]["events"], len(result(29)["rows"]))
            self.assertLess(r[k]["stack"], 4096)
        self.assertEqual(r["normal"]["duplicates"], 0)
        self.assertEqual(r["resumed"]["duplicates"], 21)
        self.assertEqual(r["resumed"]["cut"], [160, 128])
        self.assertEqual(r["rejected"], [12, 11, 16])
