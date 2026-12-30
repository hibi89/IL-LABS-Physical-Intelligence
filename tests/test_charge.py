import unittest
import numpy as np
from src.charge import sample, race


class TestCharge(unittest.TestCase):
    def test_tail(self):
        x = np.zeros(80)
        x[[0, 34]] = 1
        v = sample(x, np.array([0, 34, 79]), np.array([12.0]))
        np.testing.assert_allclose(
            v[:, 0], [1, 1 + np.exp(-34 / 12), np.exp(-79 / 12) + np.exp(-45 / 12)]
        )

    def test_rc(self):
        i = np.arange(1.0, 10.0)
        t = race(i, 400, True)
        voltage = 5 * i * (1 - np.exp(-t / 2000))
        np.testing.assert_allclose(voltage, 1, atol=0.003)
        self.assertTrue(np.all(t > race(i, 400, False)))
        self.assertTrue(np.isinf(race(np.array([0, 10, np.nan]), 400, True)).all())
