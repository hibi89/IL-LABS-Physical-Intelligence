import unittest
import numpy as np
from src.qia import quantum as q, data, readout as r


class Physics(unittest.TestCase):
    def test_order(self):
        # Reset leaves one step. Control=1 swaps target probabilities.
        p = q.encode([[1] * 8], "base", 0, "reset", True)
        c = np.cos(np.pi / 8) ** 2
        np.testing.assert_allclose(p, [[0, 0, 1 - c, c]], atol=1e-12)
        np.testing.assert_allclose(
            q.encode([[0] * 8], "super", 0, "reset", True),
            [[c * c, c * (1 - c), (1 - c) ** 2, c * (1 - c)]],
            atol=1e-12,
        )

    def test_channels(self):
        _, x = data.sample(7, [64, 16, 32])
        for kind in ("base", "super"):
            for g in (0, 0.2, 0.5, 1):
                for v in ("full", "reset", "noCX", "noRZ"):
                    p = q.encode(x, kind, g, v, True)
                    np.testing.assert_allclose(
                        p[:1], q.encode(x[:1], kind, g, v), atol=1e-10
                    )
                    if g == 1:
                        np.testing.assert_allclose(
                            p, np.tile([1, 0, 0, 0], (len(x), 1)), atol=1e-10
                        )

    def test_bad(self):
        for g in (-1, 1.2, np.nan, np.inf):
            self.assertRaises(ValueError, q.encode, [[0] * 8], "base", g)
        for s in (0, -1, np.nan, np.inf, 1.5):
            self.assertRaises(ValueError, r.features, np.eye(4), s, 7)
        self.assertRaises(ValueError, q.audit, np.diag([1.1, -0.1, 0, 0])[None])
        self.assertRaises(ValueError, r.features, np.array([[np.nan, 0, 0, 1]]), 32, 7)

    def test_samples(self):
        p = np.array([[0.1, 0.3, 0.2, 0.4], [0.2, 0.3, 0.3, 0.2]])
        u = np.random.Generator(np.random.PCG64([7, 1])).random((2, 512))
        np.testing.assert_array_equal(r.features(np.eye(4), None, 7), r.OBS)
        for s in (32, 128, 512):
            expected = [
                r.OBS[np.searchsorted(row.cumsum(), v[:s], side="right")].mean(0)
                for row, v in zip(p, u)
            ]
            np.testing.assert_array_equal(r.features(p, s, 7), expected)

    def test_train_only(self):
        f = np.ones((6, 3))
        f[4:] = 99
        m = r.fit(f, np.arange(6)[:, None] % 2, 4)
        np.testing.assert_array_equal(m[0], np.ones(3))
        np.testing.assert_array_equal(m[1], np.ones(3))
        self.assertEqual(m[-1][0], 0)
        self.assertEqual(r.predict(f, m).min(), 1)
