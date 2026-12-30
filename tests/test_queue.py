import json
import unittest
from pathlib import Path


def report(number):
    return json.loads(
        (
            Path(__file__).resolve().parents[1] / f"reports/pd{number}-v1/run.json"
        ).read_text()
    )


class RecorderEvidence(unittest.TestCase):
    def test_deadline(self):
        self.assertEqual(
            report(61)["cold_stall_packed"]["end"][:2], ["hold", "overrun"]
        )
        for mode in ("packed", "adaptive"):
            r = report(62)["cold_stall_" + mode]
            self.assertEqual(r["published"], 1664)
            self.assertFalse(r["grade"]["mismatch"])
            for device in r["recorder"]:
                self.assertLessEqual(device["service"], 32000)
                self.assertLessEqual(device["bytes"], 13312)
                self.assertLessEqual(device["stack"] + 15580, 16384)

    def test_sweep(self):
        narrow = report(63)
        wide = report(64)["sweep"]
        self.assertEqual(len(narrow["runs"]), 108)
        self.assertEqual(wide["audits"], [17408 // 132])
        for row in narrow["runs"]:
            if row["seed"] == 6301:
                self.assertEqual(row["status"], "full")
            elif row["mode"]:
                self.assertEqual(row["saved"], 384)
        self.assertEqual(len(wide["runs"]), 38)
        for row in wide["runs"]:
            self.assertEqual(row["status"], "full" if row["phase"] == -1 else "ok")
            self.assertLessEqual(row["bytes"], 17408)
            self.assertLessEqual(row["stack"] + 19676, 20480)

    def test_decisions(self):
        for key, r in report(64)["paired"].items():
            expected = 1664 if key.startswith("cold") else 640
            self.assertEqual(r["published"], expected)
            self.assertFalse(r["grade"]["mismatch"])
            self.assertEqual(r["grade"]["held"], 129)
            self.assertLess(
                r["combined"], report(62)[key.replace("_raw", "_adaptive")]["combined"]
            )
