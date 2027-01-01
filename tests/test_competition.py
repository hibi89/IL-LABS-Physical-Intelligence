import unittest
import numpy as np
from src.competition import race, taps, grade


class Competition(unittest.TestCase):
    def test_tie_and_timeout(self):
        out, d = race(np.array([[1.0, 1, 0, 0, 0], [0.0, 0, 0, 0, 0]]), 0)
        self.assertEqual(out.tolist(), [4, 4])
        self.assertEqual((d["ties"], d["timeout"]), (1, 1))

    def test_growth(self):
        out, d = race(np.eye(5), 0)
        self.assertEqual(out.tolist(), list(range(5)))
        t = 0.5 * np.log((1 / 0.05**2 - 1) / (1 / 0.65**2 - 1))
        self.assertLess(abs(d["wait_ns"] / 5000 - t), 0.101)

    def test_inhibition(self):
        s = np.array([[0.7, 0.69, 0, 0, 0]])
        self.assertGreater(race(s)[1]["wait_ns"], race(s, 0)[1]["wait_ns"])

    def test_duplicates(self):
        v = np.zeros(100)
        v[[3, 8, 35]] = 1
        i, a = taps(v)
        self.assertEqual(i.tolist(), [3, 35])
        d = grade(i, np.array([1, 1]), np.array([1, 1]), False)
        self.assertEqual((d["correct"], d["missing"], d["extra"]), (0, 1, 1))
