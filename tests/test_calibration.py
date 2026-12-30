import unittest
from src.calibration import reference, guard, correct
from src.live import initial
from src.echo import inverse
from src.lookup import table
from src.drift import references, signal


class Calibration(unittest.TestCase):
    def test_chunk(self):
        s = initial()
        c = reference(references(2301))[1]
        raw = signal(2301, False, False)[0].tolist()[:530]
        ref, _ = inverse(raw, c)
        y = []
        for i in range(0, len(raw), 11):
            v, context, start = correct(s, raw[i : i + 11], c)
            y.extend(v)
            s["n"] += len(v)
            self.assertEqual(context, ref[start : len(y)])
        self.assertEqual(y, ref)

    def test_no_future(self):
        r = dict(final=1, end=30, at=46, memory=[])
        guard([r], [0] * 46 + [-2000])
        self.assertEqual(r["final"], 1)
        guard([r], [0] * 45 + [-2000])
        self.assertEqual(r["final"], -1)
        self.assertNotIn("memory", r)

    def test_bad_size(self):
        with self.assertRaises(ValueError):
            reference(b"")

    def test_table(self):
        self.assertEqual(table([2, 13108, 5734, 8192])[-1], 65535)
