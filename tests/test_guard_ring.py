import json
import unittest
from pathlib import Path


def report(n):
    return json.loads(
        (Path(__file__).resolve().parents[1] / f"reports/pd{n}-v1/run.json").read_text()
    )


class GuardRingEvidence(unittest.TestCase):
    def test_repeated_delay(self):
        data = report(65)
        self.assertEqual(data["faults"], {"150": [3, 3, 3, 4], "240": [3, 3, 3, 4]})
        self.assertEqual(len(data["rows"]), 150)
        for seed in (3201, 6301):
            rows = [
                x
                for x in data["rows"]
                if x["seed"] == seed and x["kind"] == "240" and x["length"] == 2
            ]
            self.assertEqual([x["pos"] for x in rows], list(range(23)))
            for x in rows:
                self.assertEqual(
                    (x["status"], x["saved"], x["pending"]), ("ok", 384, 0)
                )
                self.assertLessEqual(x["stack"] + x["static"], x["ram"])
                self.assertLessEqual(x["service"], 32000)

    def test_output(self):
        old = report(65)["paired"]
        new = report(66)
        for key, n in (
            ("cell_240_2", 640),
            ("cell_host_2", 640),
            ("direct_240_2", 640),
            ("cold_240_2", 1664),
        ):
            if not key.startswith("direct"):
                self.assertEqual(old[key]["end"], ["hold", "output_full"])
            r = new[key]
            self.assertEqual(r["published"], n)
            self.assertEqual(r["grade"]["mismatch"], [])
            self.assertLessEqual(r["output_bytes"], 16384)
            self.assertGreater(r["extra_sync"], 0)

    def test_replay(self):
        r = report(67)
        self.assertEqual(r["cell"]["fixed"]["hold"], "winner_changed")
        self.assertEqual(report(66)["direct_240_3"]["restart"]["end"][-1], 231)
        for mode in ("cell", "direct"):
            case = r[mode]
            self.assertEqual(case["saved"][2], 320)
            a = case["recorded"]
            self.assertEqual(a["end"][-1], 31)
            self.assertEqual(a["error"][:2], [2, 320])
            self.assertEqual(a["confirmed"], case["published"])
            self.assertEqual(a["changed"], [])
            self.assertEqual(a["reused"], 191 if mode == "cell" else 0)
            self.assertGreater(a["unpublished"], 0)
