import unittest
import numpy as np
from src.phase_memory import features, extra
from src.ringdown import detect


class Memory(unittest.TestCase):
    def test_no_holdoff(self):
        x = np.zeros(60)
        x[[4, 8, 17, 28]] = 1.0
        at, _ = detect(x, 0, np.ones(3, complex), 1, 0.7j, 0.0)
        self.assertEqual(at.tolist(), [4, 8, 17, 28])

    def test_state_and_prefix(self):
        x = np.zeros(90)
        x[20] = 1
        at = np.array([20, 23])
        z = features(x, at, "iq12")
        p = np.exp(-5 / 80 + 1j * np.pi * (np.arange(12) + 0.5) / 12)
        np.testing.assert_allclose(
            z[:, :12] + 1j * z[:, 12:], p ** np.array([[14], [17]])
        )
        for name in ("iq12", "iq24", "mag", "delay"):
            a = features(x, at, name)
            x[38:] += 1
            np.testing.assert_array_equal(a, features(x, at, name))

    def test_extended_readout(self):
        x = np.arange(90, dtype=float)
        at = np.array([38, 39])
        np.testing.assert_array_equal(features(x, at, "delay64")[0], x[6:70])
        for name in ("iq32", "delay64"):
            a = features(x, at, name)
            x[71:] += 1
            np.testing.assert_array_equal(a, features(x, at, name))

    def test_mode_power(self):
        row = {"ms": 10}
        for tag, modes in (("delay", 0), ("delay64", 0), ("iq24", 24), ("iq32", 32)):
            delta = extra(tag, row, 100, 0.2) - extra(tag, row, 100, 0.1)
            self.assertAlmostEqual(delta, modes)
