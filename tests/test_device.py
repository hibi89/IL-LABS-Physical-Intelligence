import unittest
import numpy as np
from src.device import decide, memory, signals, arrivals, fit


class Device(unittest.TestCase):
    def test_readout(self):
        t = np.array(
            [
                [100, 102, 120, 130],
                [100, 103, 120, 130],
                [104, 100, 120, 130],
                [100, 100, 120, 130],
                [100, np.nan, 120, 130],
            ]
        )
        np.testing.assert_array_equal(decide(t, 3), [-1, -1, 1, -1, -1])

    def test_isolation(self):
        x, _ = signals(7, 16)
        np.testing.assert_array_equal(memory(x)[2], memory(x[2:3])[0])
        np.testing.assert_array_equal(memory(x, False)[:, 0], x[:, -1])
        self.assertRaises(ValueError, memory, x * 10)

    def test_weights(self):
        x, y = signals(7, 64)
        v = memory(x)
        w = fit(v, y)
        t = arrivals(v, w, np.ones((2, 16, 4)))
        np.testing.assert_allclose(400 / t, 4 + v @ w[:-1] + w[-1], atol=1e-10)
