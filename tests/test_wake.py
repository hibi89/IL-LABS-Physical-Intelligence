import unittest
import numpy as np
from src.wake_model import batches, account, confidence, cpu


class Wake(unittest.TestCase):
    def test_queue(self):
        a, b = batches(np.array([0, 30, 60, 90, 120, 150, 180]), 800, 6)
        self.assertEqual((a[6], a[1], b[6], b[1]), (1, 1, 750, 800))
        self.assertEqual(batches(np.array([], int), 800, 6)[0].sum(), 0)

    def test_confidence(self):
        s = np.array([[1 + 0j, 0.5 + 2j, 0, 0, 0], [1, 1, 0, 0, 0]])
        np.testing.assert_allclose(confidence(s)[1], [0.5, 0])
        self.assertLess(confidence(s, True)[1][0], 0)
        self.assertEqual(cpu(s.real, 0.2).tolist(), [0, 4])

    def test_cost(self):
        h, d = batches(np.array([2, 50]), 800, 6)
        a = account(100, 0, 2, 14, False, "A", 6, h, d, np.zeros(27))
        self.assertEqual(
            (a["used"], a["calls"], a["adc"], a["fifo"], a["latency"]),
            (2, 1, 44, 576, 927),
        )
        b = account(100, 0, 2, 14, False, "A", 6, h, d, np.zeros(27), wake=0)
        self.assertAlmostEqual(a["energy"] - b["energy"], 0.1)
