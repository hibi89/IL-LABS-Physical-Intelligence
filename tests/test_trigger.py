import unittest
import numpy as np
from src.trigger import estimate, track
from src.echo import inverse, S


class Trigger(unittest.TestCase):
    def test_short(self):
        p = np.zeros((8, 16), dtype=int)
        p[:, 0] = [2048, 4096] * 4
        p[:, 4] = p[:, 0] // 2
        c = estimate(p, 8)
        self.assertEqual(c, [4, S, 0, S // 2])
        raw = [0] * 63 + [2048, 0, 0, 0, 1024] + [0] * 4
        x, info = track(raw, lambda at, n: p)
        self.assertEqual(x, inverse(raw, c)[0])
        self.assertEqual(info["probes"], 128)

    def test_missing(self):
        with self.assertRaises(ValueError):
            estimate(np.zeros((7, 16), dtype=int), 8)
