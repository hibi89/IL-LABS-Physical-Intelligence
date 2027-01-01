import unittest
import numpy as np
from scipy.linalg import expm
from src.coupled import evolve, propagator, latch


class Network(unittest.TestCase):
    def test_exchange(self):
        h = np.array([[0, np.pi / 2], [np.pi / 2, 0]])
        np.testing.assert_allclose(propagator(h), [[0, 1j], [1j, 0]], atol=1e-14)

    def test_gradient(self):
        rng = np.random.default_rng(4)
        a, b = rng.normal(size=(2, 8, 8))
        h = (a + a.T) / 5
        delta = (b + b.T) / 2
        x = rng.normal(size=(9, 18))
        y = np.arange(9) % 5
        np.testing.assert_allclose(propagator(h), expm(1j * h), atol=1e-13)
        loss, g = evolve(x, h, y)
        fd = (
            evolve(x, h + 1e-6 * delta, y)[0] - evolve(x, h - 1e-6 * delta, y)[0]
        ) / 2e-6
        self.assertAlmostEqual(fd, (g * delta).sum(), places=5)

    def test_disconnect(self):
        self.assertFalse(evolve(np.ones((1, 18)), np.eye(8)).any())
        self.assertEqual(
            latch(np.array([[1, 1, 0, 0, 0], [0, 1, 0, 0, 0]]), 0).tolist(), [4, 1]
        )
