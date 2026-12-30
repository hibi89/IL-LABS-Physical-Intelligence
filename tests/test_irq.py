import unittest, json
from pathlib import Path


def report(v):
    return json.loads(
        (Path(__file__).resolve().parents[1] / f"reports/pd{v}/run.json").read_text()
    )


class IRQ(unittest.TestCase):
    def test_scheduling(self):
        before, after = report("35-v2"), report("36-v1")
        self.assertEqual(before["32000"]["error"], [0, 305, 32])
        self.assertEqual(after["32000"]["peak"], 17)
        for r in [before, after]:
            self.assertLessEqual(r["rom"], 65536)
            for k in (
                "64000",
                "32000",
                "8000",
                "resume",
                "cut",
                "missing",
                "duplicate",
                "channel",
                "length",
            ):
                case = r[k]
                self.assertEqual(sum(case["where"].values()), case["irq"])
                self.assertLess(r["static"] + case["stack"], 16384)
                self.assertLessEqual(case["peak"], 32)
            self.assertEqual(r["64000"]["events"], 1664)
            self.assertEqual(r["resume"]["duplicates"], 21)
            self.assertEqual(r["resume"]["starts"][0], [0, 65, 128])
            self.assertEqual(r["8000"]["error"][2], 32)
            for k in ("missing", "duplicate", "channel", "length"):
                self.assertEqual(r[k]["error"], [0, 10, 0])
                self.assertEqual(r[k]["end"][0], 5)
        for k in ("page_save", "patch", "label_phase"):
            self.assertGreater(after["32000"]["where"][k], 0)

    def test_matched(self):
        r = report("37-v1")
        for period in ["32000", "24000"]:
            hybrid, direct = r[period]
            for path in [hybrid, direct]:
                self.assertEqual(path["end"], [4, 3, 2059, 1])
                self.assertEqual(path["test_events"], 640)
                self.assertEqual(path["irq"], 480)
                self.assertEqual(path["held"], 129)
                self.assertFalse(path["mismatch"])
            self.assertEqual(hybrid["starts"], direct["starts"])
            self.assertLess(direct["slots"], hybrid["slots"])
        for path in r["16000"]:
            self.assertEqual(path["end"][0], 5)
            self.assertEqual(path["error"][2], 32)
            self.assertFalse(path["mismatch"])
