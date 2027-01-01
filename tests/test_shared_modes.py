import unittest
import numpy as np
from src.shared_modes import loop, rotation, exchange
from src.coupled import evolve, propagator
from src.coupled_trial import direct


class TestShared(unittest.TestCase):
    def test_energy(self):
        a, b = exchange(1 + 2j, 3 - 4j, np.cos(0.03), np.sin(0.03))
        self.assertAlmostEqual(abs(a) ** 2 + abs(b) ** 2, 30)

    def test_isolation(self):
        rng = np.random.default_rng(1)
        v = rng.normal(0, 0.04, 192)
        v[[14, 61, 111, 158]] = 1
        h = rng.normal(size=(8, 8))
        h = h + h.T
        i, s, y = loop(v, 0, rotation(37), propagator(h), 0.03, 0.0)
        j, x = direct(y)
        np.testing.assert_array_equal(i, j)
        np.testing.assert_allclose(s, evolve(np.maximum(x - 0.18, 0), h), atol=1e-12)
        _, _, other = loop(v, 0, rotation(37), propagator(h), 0.03, 0.01)
        self.assertGreater(abs(other[32:] - y[32:]).max(), 1e-5)

    def test_tone(self):
        v = 0.1 * np.sin(np.arange(1200) * 2 * np.pi / 37)
        _, _, y = loop(v, 296, rotation(37), np.eye(8, dtype=complex), 0.03, 0.01)
        self.assertLess(abs(y[-80:]).max(), 1e-6)

    def test_prefix(self):
        v = np.zeros(150)
        v[7] = 1

        def run():
            return loop(v, 0, rotation(37), np.eye(8, dtype=complex), 0.03, 0.01)

        a = run()
        v[70:] = 1
        b = run()
        np.testing.assert_array_equal(a[1][0], b[1][0])
        np.testing.assert_array_equal(a[2][:69], b[2][:69])
