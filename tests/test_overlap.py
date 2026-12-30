import unittest, json
from src.overlap import fast, recover
from src.live import initial, feed
from src.wide import make
import numpy as np


class Blocks(unittest.TestCase):
    def test_chunks(self):
        x = make(1777, n=8)[0].tolist()
        w = np.zeros((17, 4))
        w[-1, 0] = 0.9
        expected = feed(initial(), x, "hybrid", w, finish=True)
        for chunk in (1, 2, 3, 7, 15, 24, 25, 26, 63, 64, 65, 127, 1000):
            s = initial()
            actual = []
            for i in range(0, len(x), chunk):
                actual += fast(s, x[i : i + chunk], w, i + chunk >= len(x))
                s = json.loads(json.dumps(s))
            self.assertEqual(len(expected), len(actual))
            for a, b in zip(expected, actual):
                if "memory" in a:
                    np.testing.assert_allclose(a["memory"], b.pop("memory"), atol=1e-12)
                self.assertEqual({k: v for k, v in a.items() if k != "memory"}, b)

    def test_single(self):
        x = [0] * 10 + [4096] + [0] * 18
        self.assertEqual(recover(feed(initial(), x, finish=True), x)[0]["final"], -1)
