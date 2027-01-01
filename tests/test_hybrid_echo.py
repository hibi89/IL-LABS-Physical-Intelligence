import unittest
import numpy as np
from src.hybrid_echo import bank, vectors, extra, pm


class Hybrid(unittest.TestCase):
    def test_causal_forecast(self):
        x = np.arange(60, dtype=float) / 60
        y = x.copy()
        y[27:] += 1
        np.testing.assert_array_equal(bank(x, 4)[:28], bank(y, 4)[:28])
        z = bank(x, 4)
        a = np.array([12])
        w = np.ones(8)
        row = vectors(x, a, z, 24, w)[0]
        np.testing.assert_allclose(row[:8], z[25])
        np.testing.assert_allclose(row[8:], x[1:25] - z[1:25] @ w)
        np.testing.assert_array_equal(row, vectors(y, a, bank(y, 4), 24, w)[0])

    def test_bypass(self):
        x = np.arange(64, dtype=float)
        v = vectors(x, np.array([12]), bank(x, 0), 12, None)
        np.testing.assert_array_equal(v[0], x[7:19])
        # 4-mode extra 0.01 mW and 9 products per 5 us at 10 pJ.
        self.assertAlmostEqual(
            extra("h4-24", {"ms": 10}, 3) - extra("raw4-24", {"ms": 10}, 3), 0.28
        )

    def test_truth_is_separate(self):
        old = next(pm.stream(13201, "dense"))
        paired = next(pm.stream(13201, "dense", truth=True))
        for x, y in zip(old[1:], paired[1:-1]):
            np.testing.assert_array_equal(x, y)
        self.assertEqual(len(paired[-1]), len(old[3]))
