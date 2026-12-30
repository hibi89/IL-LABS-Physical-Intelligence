import unittest
import numpy as np
from src.stream import detect, generate
from src.accelerate import windows


class Detector(unittest.TestCase):
    def test_edges(self):
        for p in (
            [],
            [0],
            [0, 1, 3],
            [0, 2],
            [0, 15],
            [0, 16],
            [1, 3, 5, 6, 7],
            [0, 3, 4, 8],
        ):
            x = np.zeros(32)
            x[p] = 1
            for a, b in zip(windows(x), detect(x)):
                np.testing.assert_array_equal(a, b)
        for bad in [np.nan, np.inf, 2]:
            self.assertRaises(ValueError, windows, np.array([bad]))

    def test_positions(self):
        x, ends, _ = generate(77, 64)
        samples, found, orphans = windows(x)
        self.assertFalse(orphans)
        np.testing.assert_array_equal(ends, found)
        np.testing.assert_array_equal(samples[-1], x[-24:])
