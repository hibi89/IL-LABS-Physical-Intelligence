import unittest
import numpy as np
from src.rescue_trial import groups, route
from src.wake_model import batches


class Rescue(unittest.TestCase):
    def test_groups(self):
        for n in (0, 1, 128, 512):
            x = np.cumsum(np.random.default_rng(14).integers(30, 74, n))
            hist, _ = batches(x, 800, 6)
            np.testing.assert_array_equal(hist, np.bincount(groups(x), minlength=27))

    def test_split(self):
        z = {20: np.array([[0.1, 0, 0, 0, 0], [0, 0, 0, 0, 0.1]], complex)}
        b, use = route(z, "split20")
        self.assertEqual(b.tolist(), [0, 4])
        self.assertEqual(use.tolist(), [True, False])

    def test_absolute_disagreement(self):
        z = {14: np.array([[1, 0.5 + 2j, 0, 0, 0]], complex)}
        self.assertTrue(route(z, "abs14")[1][0])
