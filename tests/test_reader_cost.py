import json
import unittest
from pathlib import Path


class ReaderCost(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = {
            i: json.loads(Path(f"reports/pd{i}-v1/run.json").read_text())
            for i in (75, 77, 78, 79, 80, 81)
        }

    def test_attribution(self):
        p = self.data[77]
        for k in ("cell", "direct"):
            self.assertEqual(sum(p[k].values()), self.data[75][k]["arm"])
        self.assertEqual(sum(p["difference"].values()), 481134)
        self.assertEqual(p["difference"]["release"], 469396)

    def test_fair_comparison(self):
        for i in range(78, 82):
            for name, r in self.data[i].items():
                self.assertEqual(sum(r["functions"].values()), r["arm"])
                self.assertEqual(
                    r["all_cpu"], r["arm"] + r["recorder"] + sum(r["engine"]["cost"])
                )
                self.assertLessEqual(r["static"] + r["stack"], 16384)
                if name in ("cell", "direct", "cold"):
                    self.assertFalse(r["grade"]["mismatch"])
                    self.assertTrue(all(r["match"].values()))
                    self.assertEqual(r["grade"]["held"], 129)
                    self.assertEqual(r["observations"], 0 if name == "direct" else 505)
        for k in ("cell", "direct", "cold"):
            self.assertTrue(self.data[78][k]["accepted"])
            self.assertLess(self.data[78][k]["all_cpu"], self.data[75][k]["all_cpu"])

    def test_fault_evidence(self):
        for i in (79, 80, 81):
            self.assertEqual(self.data[i]["missing"]["winner_used"], 0)
            self.assertEqual(self.data[i]["missing"]["class_changes"], 0)
            self.assertEqual(self.data[i]["cell"]["winner_used"], 491)
        self.assertEqual(self.data[79]["rotate"]["class_changes"], 491)
        self.assertEqual(self.data[80]["late"]["class_changes"], 4)
        self.assertEqual(self.data[81]["late"]["class_changes"], 0)
        self.assertEqual(self.data[81]["upstream"]["class_changes"], 491)
