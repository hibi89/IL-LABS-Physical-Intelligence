import unittest
import numpy as np
from src.pulse import groups, greedy, oracle, hardware


class Pulse(unittest.TestCase):
    def test_delay(self):
        x = np.zeros(20, int)
        x[[0, 4]] = 1500
        self.assertEqual(groups(x), [[0, 4, 19, 0]])
        self.assertEqual(groups(x[:-1]), [[0, 4, 19, 3]])
        x[6] = 1500
        self.assertEqual(greedy(x), [(0, 4)])
        self.assertEqual(groups(np.pad(x, (0, 2))), [[0, 6, 21, 1]])

    def test_reject(self):
        for gap, reason in [
            (1, 2),
            (2, 2),
            (3, 0),
            (5, 0),
            (6, 2),
            (10, 2),
            (11, 0),
            (13, 0),
            (14, 2),
            (15, 2),
            (16, 1),
        ]:
            x = np.zeros(42, int)
            x[[0, gap]] = 1434
            self.assertEqual(groups(x)[0][3], reason)
        x[0] = -6200
        self.assertEqual(groups(x)[0][3], 4)
        self.assertEqual(oracle(np.zeros(24, int), hardware(7), 1), [])
