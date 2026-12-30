import json
from pathlib import Path
import unittest

from src.bundle import HDR, DATA, BARRIER, WAIT, TICK, size
from src.session_clock import Timeline, pack, fields
from src.signal_tape import Hold


class SessionClockTest(unittest.TestCase):
    def test_fields(self):
        for cursor in (0, 1559, 2059, 4095):
            for count in (0, 96, 384):
                for events in (0, count):
                    self.assertEqual(
                        fields(pack(cursor, count, events)), (cursor, count, events)
                    )
        for args in ((4096, 0, 0), (1, 385, 1), (0, 3, 4), (0, 2, -1)):
            with self.assertRaises(Hold):
                pack(*args)

    def test_size(self):
        for magic, extra in ((b"PI69", 0), (b"PI70", WAIT.size)):
            self.assertEqual(
                size(HDR.pack(magic, BARRIER, 3, 0, 0, 0, pack(2059, 96, 1))),
                TICK.size + extra,
            )
            self.assertEqual(
                size(HDR.pack(magic, DATA, 3, 16, 0, 0, pack(0, 96, 1))),
                2112 + TICK.size,
            )
            with self.assertRaises(Hold):
                size(HDR.pack(magic, DATA, 3, 16, 0, 0, pack(0, 97, 0)))

    def test_pauses(self):
        t = Timeline()
        t.extend(2, 3, [(0, 64000)], 16, True)
        t.extend(2, 5, [(3, 200000)], 32, False)
        self.assertEqual(t.times[2], [64000, 96000, 128000, 200000, 232000])
        self.assertEqual(t.pauses[2], {3})
        self.assertFalse(t.ready(2))
        with self.assertRaises(Hold):
            t.extend(2, 4, [], 32, False)

    def test_bad_changes(self):
        for n, items in (
            (17, []),
            (3, [(1, 0)]),
            (2, [(0, 32000)]),
            (3, [(2, 100000), (1, 33000)]),
            (1, [(0, 1), (0, 2)]),
            (2, [(0, 4294967295)]),
        ):
            with self.assertRaises(Hold):
                Timeline().extend(0, n, items, 16, False)
        t = Timeline()
        t.extend(1, 2, [], 16, True)
        with self.assertRaises(Hold):
            t.extend(1, 3, [], 16, False)

    def test_recovery(self):
        def evidence(n):
            return json.loads(
                (
                    Path(__file__).resolve().parents[1] / f"reports/pd{n}-v1/run.json"
                ).read_text()
            )

        old, wait, early = map(evidence, (69, 70, 71))
        for mode in ("cell", "cold", "direct"):
            if mode != "direct":
                self.assertFalse(old[mode]["timed"]["same_media"])
                self.assertGreater(wait[mode]["omit"]["storage"], 0)
                self.assertGreater(early[mode]["fixed"]["observations"], 0)
            for r in (wait[mode]["full"], early[mode]["timed"]):
                self.assertEqual(r["end"], [4, 3, 2059, 1])
                for k in ("rows", "observations", "model", "storage"):
                    self.assertEqual(r[k], 0)
        self.assertEqual([x["end"][-1] for x in early["cell"]["reject"]], [42, 42])
