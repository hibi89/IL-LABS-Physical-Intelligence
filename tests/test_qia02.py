import unittest
import numpy as np
from src.qia02.model import (
    compute,
    rotate,
    normalize,
    wait,
    draw,
    dataset,
    softmax,
    CFG,
)


class Decision(unittest.TestCase):
    def test_rotation(self):
        p = np.vstack(
            (
                np.eye(4),
                CFG["known"],
                normalize(np.random.default_rng(7).random((1000, 4))),
            )
        )
        np.testing.assert_allclose(rotate(p), p, atol=1e-14, rtol=0)
        self.assertTrue((rotate(p)[p == 0] == 0).all())

    def test_boundaries(self):
        class Fixed:
            def random(self, shape):
                return np.array([[0, 0.25, 0.5, 0.75]])

        np.testing.assert_array_equal(
            draw(np.full((4, 4), 0.25), 1, Fixed()), [[0, 1, 2, 3]]
        )
        np.testing.assert_array_equal(
            wait(1, np.array([[0, 0.25, 0.5, 1]])), [[np.inf, 4, 2, 1]]
        )

    def test_counts(self):
        x, w = dataset("known", 7)
        for m in ("race", "qubit", "cdf"):
            y, v, _, _ = compute(x, w, 7, m, 16)
            self.assertTrue((v.sum(1) == 16).all())
            self.assertTrue((v[x == 0] == 0).all())
            np.testing.assert_array_equal(v.argmax(1), y)
            self.assertRaises(ValueError, compute, x, w, 7, m, 0)
        self.assertRaises(ValueError, compute, x, w, 7, "threshold", 16)

    def test_direct(self):
        x, w = dataset("evidence", 7)
        z = x @ w.T / 8
        np.testing.assert_allclose(normalize(np.exp(z)), softmax(z))
        for m, s in (("threshold", 1), ("softmax_max", 0), ("argmax", 0)):
            np.testing.assert_array_equal(compute(x, w, 7, m, s)[0], z.argmax(1))

    def test_law(self):
        p = np.array([[0.1, 0.2, 0.3, 0.4]])
        for m in ("race", "cdf", "qubit"):
            y = compute(p.repeat(40000, 0), None, 7, m, 1)[0]
            np.testing.assert_allclose(np.bincount(y) / len(y), p[0], atol=0.01, rtol=0)
