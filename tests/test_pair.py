import unittest
import numpy as np
from src.pair import compare, detect


class Pair(unittest.TestCase):
    def test_bits(self):
        x = np.array([4096, 2048, 2048, 4096])
        result = compare(
            x,
            np.array([0, 1, 0, 1]),
            np.array([2, 3, 2, 3]),
            [8, 256, 1, 1, 0, 0],
            np.array([[0, 0, -1, -1], [0] * 4]),
        )
        self.assertEqual(result.tolist(), [1, 0, 3, 2])

    def test_late_peak(self):
        x = np.zeros(40, int)
        x[[0, 5]] = 2000
        self.assertEqual(list(detect(x, 1147)), [(0, 5, True)])
        x[20] = 2000
        self.assertEqual(list(detect(x, 1147)), [(0, 20, False)])
