import json
from pathlib import Path
import unittest


def reports(n):
    return json.loads(
        (
            Path(__file__).resolve().parents[1] / "reports" / f"pd{n}-v1" / "run.json"
        ).read_text()
    )


class StorageReports(unittest.TestCase):
    def test_actual_gap(self):
        for mode, r in reports(54).items():
            first = r["cut"]
            last = r["restart"]
            self.assertEqual(first["published"], last["published"])
            self.assertEqual(last["duplicates"], 192)
            self.assertEqual(last["error"][:2], [2, first["saved"]])
            self.assertEqual(last["position"], 1559)
            self.assertLess(first["saved"], first["arrived"])
            self.assertEqual(last["reused"], 190 if mode == "cell" else 0)

    def test_one_lane(self):
        for n in (55, 56):
            for name, r in reports(n).items():
                tails = {}
                for kind, request, start, end in r["ops"]:
                    lane = kind if name.startswith("two_") else "shared"
                    self.assertEqual(start, max(tails.get(lane, 0), request))
                    self.assertGreater(end, start)
                    tails[lane] = end

    def test_model_and_pacing(self):
        for name, r in reports(56).items():
            if name.startswith("control"):
                self.assertEqual(r["end"][:2], ["hold", "full"])
                self.assertEqual(
                    r["published"], 1088 if name.endswith("cold") else 1024
                )
                continue
            self.assertEqual(r["end"], [4, 3, 2059, 1])
            self.assertEqual(r["published"], 1664)
            self.assertEqual(r["grade"]["held"], 129)
            self.assertFalse(r["grade"]["mismatch"])
            self.assertEqual(r["irq"], 1248 if name.endswith("cold") else 480)
            self.assertEqual(r["total"], r["arm"] + sum(r["delays"].values()))
            self.assertLessEqual(
                max(r["depth"]), 48 if name.startswith("defer") else 160
            )
