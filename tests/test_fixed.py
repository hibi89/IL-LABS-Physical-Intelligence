import unittest
import numpy as np
from src.fixed import parameters, hardware, predict, read
from src.pulse import groups


class Fixed(unittest.TestCase):
    def test_saturation(self):
        p = np.zeros((25, 4), dtype=np.int64)
        x = np.zeros(24, dtype=np.int16)
        self.assertIsNone(read(x, p, 1))
        p[-1] = 4 * 2**20
        self.assertEqual(read(x, p, 4), [100] * 4)
        self.assertRaises(ValueError, read, x, p, 3)

    def test_end_of_input(self):
        p = parameters(hardware(8))
        x = np.zeros(40, dtype=np.int16)
        x[[0, 4]] = 4096
        self.assertEqual(predict(x[:19], p, 1)[0][3:6], [3, -1, -1])
        self.assertEqual(predict(x[:20], p, 1)[0][3], 0)

    def test_invisible_replacement(self):
        a = np.zeros(24, dtype=np.int16)
        a[[0, 4]] = [2253, 4096]
        b = a.copy()
        b[4] = 0
        b[4] += 4096
        self.assertEqual(groups(a), groups(b))

    def test_quantization_edge(self):
        p = np.zeros((25, 4), dtype=np.int64)
        p[-1] = np.rint(400 * 2**20 / np.array([100, 104, 120, 132]))
        x = np.zeros(36, dtype=np.int16)
        x[[0, 4]] = [2253, 4096]
        self.assertEqual(predict(x, p, 16)[0][4], -1)
        self.assertEqual(predict(x, p, 1)[0][4], 0)
