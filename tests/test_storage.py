"""Independent evidence checks and host-side journal tests."""

import json, unittest
from pathlib import Path


def result(n):
    return json.loads(
        (Path(__file__).resolve().parents[1] / f"reports/pd{n}-v1/run.json").read_text()
    )


class Storage(unittest.TestCase):
    def test_final_marker(self):
        s = result(29)
        self.assertEqual(
            {(a, b) for a, b, *_ in s["tests"]},
            {(a, b) for a in range(1, 32) for b in range(1, 5)},
        )
        for step, mode, code, count, cursor in s["tests"]:
            self.assertEqual(cursor, 256 if (step, mode) == (31, 3) else 128)
            self.assertGreater(code, 1)
            if cursor == 256:
                self.assertEqual(count, 6940)

    def test_memory(self):
        a, b = result(28), result(29)
        self.assertEqual(a.pop("static_bytes") - b.pop("static_bytes"), 6940 - 256)
        self.assertEqual(a, b)
        self.assertEqual(b["written"], len(b["cursors"]) * 6940)
        self.assertEqual(b["erased"], len(b["cursors"]) * 8192)

    def test_receipts(self):
        items = result(29)["rows"]
        self.assertEqual(len({(s, k) for s, k, _ in items}), len(items))
        self.assertEqual(len(items), result(26)["base"]["events"])
        for stream, k, data in items:
            row = json.loads(data)
            self.assertEqual(k, row[0])
            if stream == 3:
                self.assertEqual(row[6], -1)

    def test_spacing(self):
        r = result(27)
        self.assertEqual([x["interval"] for x in r if x["candidate"]], [128])
        self.assertEqual(r[1]["bytes"], result(29)["written"])
        self.assertTrue(all(x["events"] == r[0]["events"] for x in r))

    def test_resume(self):
        r = result(26)
        self.assertEqual(r["repeat"]["writes"], 0)
        self.assertEqual(len(r["checkpoints"]), 6)
        for k in ["events", "model", "end"]:
            self.assertEqual(r["base"][k], r["recovered"][k])
            self.assertEqual(r["base"][k], r["repeat"][k])
