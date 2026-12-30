"""Check archived decisions separately from the emulator replay tools."""

import json, unittest
from pathlib import Path
from src.embedded.basis import generate

ROOT = Path(__file__).resolve().parents[1]


def archive(n):
    return json.loads((ROOT / f"reports/pd{n}-v1/run.json").read_text())


class Controller(unittest.TestCase):
    def test_basis(self):
        self.assertEqual(
            generate(), (ROOT / "src/embedded/basis.h").read_text(encoding="ascii")
        )

    def test_readout(self):
        for n in [22, 23]:
            rows = archive(n)["rows"]
            self.assertEqual(len(rows), 20)
            for r in rows:
                self.assertEqual(r["diff"]["marks"] + r["diff"]["final"], 0)
                self.assertLessEqual(r["diff"]["max_tick"], 1)
                self.assertEqual(r["extra"] + r["cross"] + r["missing"], 0)
                self.assertFalse(r["wrong"])
                self.assertEqual(len(r["decisions"]), 128 if r["single"] else 512)
                if r["single"]:
                    self.assertTrue(all(d[2] == -1 for d in r["decisions"]))
                else:
                    self.assertLessEqual(len(r["review"]), 5)

    def test_ablation(self):
        r = archive(24)

        def final(path):
            return {
                (s["seed"], s["kind"], s["single"]): [v[:3] for v in s["decisions"]]
                for s in r[path]["rows"]
            }

        self.assertEqual(len(final("base")), 16)
        for path in ["table", "both", "direct"]:
            self.assertEqual(final("base"), final(path))
        counts = [
            sum(r[k]["test"].values()) for k in ["base", "table", "both", "direct"]
        ]
        self.assertEqual(counts, sorted(counts, reverse=True))
