import unittest
import numpy as np
from src.qia import data, classical


class Data(unittest.TestCase):
    def test_edges(self):
        for s, y in [
            ("10110010", "01011"),
            ("00000000", "00000"),
            ("11111111", "11110"),
            ("10101010", "01110"),
            ("01010101", "10000"),
        ]:
            x = [list(map(int, s))]
            for actual in (data.labels(x), classical.encode(x, "fifo")):
                np.testing.assert_array_equal(actual, [list(map(int, y))])

    def test_reject(self):
        for x in ([[0] * 7], [[2] * 8], [[np.nan] * 8], [[np.inf] * 8]):
            self.assertRaises(ValueError, data.labels, x)

    def test_split(self):
        ids, x = data.sample(7, [64, 16, 32])
        self.assertEqual(len(set(ids)), 112)
        np.testing.assert_array_equal(ids, x @ (2 ** np.arange(15, -1, -1)))
        np.testing.assert_array_equal(data.labels(x), classical.encode(x, "fifo"))
        for m in ("ring", "ema", "fifo", "last"):
            np.testing.assert_allclose(
                classical.encode(x, m)[1], classical.encode(x[1:2], m)[0]
            )
