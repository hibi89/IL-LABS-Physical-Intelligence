import unittest
import numpy as np
from src.fourier_trial import project, remove, grade, signal


class FourierTrial(unittest.TestCase):
    def test_harmonics_and_dc(self):
        t = 2 * np.pi * np.arange(37) / 37
        wave = 5 * np.sin(t) - 9 * np.cos(3 * t)
        np.testing.assert_allclose(
            project(7 + wave + np.sin(4 * t), 3), wave, atol=1e-12
        )

    def test_no_future_samples(self):
        bg, x = signal(8702, "drift", 297)
        for n in (1, 37, 38, 74, 75, 233, 296):
            for method in ("mean", "f1", "f3", "rolling"):
                np.testing.assert_array_equal(
                    remove(x[:n], bg, method), remove(x, bg, method)[:n]
                )

    def test_duplicate_boundary_and_false_accept(self):
        rows = [
            dict(start=a, end=b, final=v)
            for a, b, v in [(1, 4, 0), (2, 4, -1), (92, 96, 1)]
        ]
        self.assertEqual(
            grade(rows, [0, 1, 2], False),
            dict(correct=0, held=1, missing=1, extra=1, cross=1, wrong=0),
        )
        self.assertEqual(grade(rows, [0, 1, 2], True)["wrong"], 2)

    def test_clean_passthrough(self):
        bg, _ = signal(8703, "clean", 4096)
        x = np.arange(4096)
        np.testing.assert_array_equal(remove(x, bg, "f3"), x)
