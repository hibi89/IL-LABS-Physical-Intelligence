import json
import os
from pathlib import Path
import unittest

from src.bundle import HDR, DATA, BARRIER, size


class OutputController(unittest.TestCase):
    def test_receipt_size(self):
        for kind in range(BARRIER + 1):
            args = (kind, 2, 16 if kind == DATA else 0, 0, 0, 0)
            self.assertEqual(
                size(HDR.pack(b"PI75", *args)), size(HDR.pack(b"PI69", *args)) + 4
            )

    def test_cost_and_reconstruction(self):
        def report(i):
            return json.loads(Path(f"reports/pd{i}-v1/run.json").read_text())

        initial, timing, receipts = map(report, (73, 74, 75))
        for name in ("cell", "direct", "cold"):
            slow, fast = (timing[name][k] for k in ("linear", "bisect"))
            r = receipts[name]
            for run in (initial[name], slow, fast, r):
                e = run["engine"]
                self.assertLessEqual(e["static"] + e["stack"], 16384)
                self.assertEqual(
                    run["all_cpu"], run["arm"] + run["recorder"] + sum(e["cost"])
                )
            for run in (slow, fast):
                self.assertEqual(
                    run["match"],
                    dict(rows=0, raw=0, file=True, model=True, media=True, finish=True),
                )
            self.assertLess(fast["engine"]["maximum"][3], slow["engine"]["maximum"][3])
            self.assertEqual(fast["vs_linear"]["class_changes"], 0)
            self.assertTrue(all(r["match"].values()))
            self.assertEqual(r["repeat_finish"], r["finish"] - r["last_wait"])
            self.assertEqual(r["bytes"], fast["size"] + 4 * r["writes"])

    @unittest.skipUnless(
        os.getenv("PI_OUTPUT_BUILD"), "needs built ARM output firmware"
    )
    def test_wrapped_cutoffs_and_wrong_ack(self):
        from src.output_arm import Engine, RAM, load

        for name in ("pd73.elf", "pd74.elf"):
            q = Engine(load(Path(os.environ["PI_OUTPUT_BUILD"]) / name))
            q.invoke(7, 2)
            for op, n in ((1, 190), (2, 153)):
                for i in range(n):
                    q.invoke(op, 2, t=1)
            q.invoke(4, 2, t=1)
            q.invoke(5, 2, 3)
            pinned = q.state()
            q.invoke(6, 2, 2, expected=4)
            self.assertEqual(q.state(), pinned)
            q.invoke(6, 2, 1)
            rings = [[i // 3 + 1 for i in range(n)] for n in (200, 160)]
            for op, stamps in enumerate(rings, 1):
                for t in stamps:
                    q.invoke(op, 2, t=t)
            snapshot = bytes(q.vm.mem_read(RAM, 16064))
            for cutoff in range(71):
                q.vm.mem_write(RAM, snapshot)
                q.invoke(4, 2, t=cutoff)
                self.assertEqual(
                    q.state()[10:12],
                    tuple(sum(t <= cutoff for t in stamps) for stamps in rings),
                )
