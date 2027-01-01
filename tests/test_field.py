import unittest
import numpy as np
from src.field_queue import service


class Field(unittest.TestCase):
    def test_deadline(self):
        done, c, b, _, p = service(
            np.array([95.0, 335.0, 575.0, 815.0]), np.full(4, 45.0), 800, 4, 8, 25.0
        )
        self.assertEqual((c, b, p), (1, 180, 4))
        self.assertEqual(done.tolist(), [885, 930, 975, 1020])

    def test_busy(self):
        done, c, b, _, p = service(
            np.array([0.0, 10.0, 20.0, 30.0]), np.full(4, 80.0), 0, 1, 1, 5.0
        )
        self.assertEqual((c, b, p), (1, 160, 1))
        self.assertEqual(done.tolist(), [85, 165, -1, -1])

    def test_last(self):
        done, c, *_ = service(
            np.array([0.0, 2000.0]), np.full(2, 20.0), 600, 3, 8, 25.0
        )
        self.assertEqual(c, 2)
        self.assertEqual(done.tolist(), [645, 2645])
