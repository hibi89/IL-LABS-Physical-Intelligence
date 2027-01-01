import unittest
import numpy as np
from src.ringdown import front, generate, ring, detect, pole, ft


class Ringdown(unittest.TestCase):
    def test_match(self):
        x = np.zeros(180)
        x[[5, 29, 60]] = 1.0
        y = ring(x, pole(), 0.12)
        self.assertGreater(abs(y[6]), 0.1)
        _, clean = detect(y, 0, np.ones(3, complex), 22, pole(), 0.12)
        np.testing.assert_allclose(clean, x, atol=1e-13)

    def test_old(self):
        for seed in range(12001, 12006):
            for case in ft.CASES:
                args = seed, 125, case, False
                for a, b in zip(
                    generate(*args), generate(*args, frontend=(front, "plain", False))
                ):
                    np.testing.assert_array_equal(a, b)
