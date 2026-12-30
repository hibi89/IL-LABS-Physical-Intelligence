import unittest
from src.echo import inverse, fit, S
import numpy as np


class Echo(unittest.TestCase):
    def test_causal(self):
        c = [2, S, 0, S // 2]
        a, t = inverse([1000, -1000, 500], c)
        b, _ = inverse([-500, 0, 0], c, tail=t)
        self.assertEqual(a + b, [1000, -1000, 0, 0, 0, 0])

    def test_invalid(self):
        with self.assertRaises(ValueError):
            fit(np.zeros((32, 16), int))
        with self.assertRaises(ValueError):
            inverse([9000], [2, S, 0, S // 2])
