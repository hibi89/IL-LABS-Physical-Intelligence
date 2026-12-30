import unittest
import numpy as np
from src.adapt import program, guard, stats, update, weights


class Update(unittest.TestCase):
    def test_restore(self):
        base = stats(501, 1024)
        original = weights(base)
        self.assertFalse(
            np.array_equal(original, weights(update(base, stats(801, 512))))
        )
        np.testing.assert_array_equal(original, weights(base))
        for bad in [np.nan, 0, 2]:
            self.assertRaises(ValueError, program, original, np.full((2, 16, 4), bad))

    def test_guard(self):
        def row(e, h):
            return dict(wrong=e, held=h, first=[0] * 100)

        old = [row(0, 10), row(1, 11)]
        self.assertTrue(guard(old, [row(0, 15), row(0, 1)]))
        self.assertFalse(guard(old, [row(0, 16), row(0, 1)]))
        self.assertFalse(guard(old, [row(1, 1), row(0, 1)]))
