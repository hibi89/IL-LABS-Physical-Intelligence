import unittest
import numpy as np
from scipy.signal import lsim
from src.resonator import FS, R, array, system, trajectory


class TankTests(unittest.TestCase):
    def test_continuous_reference(self):
        x = np.random.default_rng(89).normal(size=320)
        for p, q, err in ((37, 10, 0), (48, 40, 0), (37, 10, 0.005)):
            a, b, _, _, _ = system(p, q, err)
            self.assertTrue(np.all(np.linalg.eigvals(a).real < 0))
            _, expected, _ = lsim(
                (a, b[:, None], np.eye(6), np.zeros((6, 1))), x, np.arange(len(x)) / FS
            )
            state, _ = trajectory(x, p, q, err)
            np.testing.assert_allclose(state[:, ::4].T, expected, atol=1e-10)

    def test_energy_conservation_and_grid(self):
        x = np.random.default_rng(90).normal(size=3000) * 0.1
        states, u = trajectory(x, 37, 10, sub=32)
        incoming = np.trapezoid(u * states[:3].sum(axis=0), dx=1 / (32 * FS)) * 1e9
        y, meta = array(x, 37, 10, sub=32)
        z, coarse = array(x, 37, 10)
        np.testing.assert_allclose(y, z, atol=1e-10)
        self.assertAlmostEqual(
            incoming / (meta["heat_nj"] + meta["stored_nj"]), 1, delta=0.001
        )
        self.assertAlmostEqual(coarse["heat_nj"] / meta["heat_nj"], 1, delta=0.002)

    def test_no_future_and_dc(self):
        x = np.ones(3000)
        y, _ = array(x, 37, 10)
        self.assertAlmostEqual(y[-1], 1, places=7)
        x[100:] = 0
        z, _ = array(x, 37, 10)
        np.testing.assert_array_equal(y[:100], z[:100])

    def test_reject_tone(self):
        x = np.sin(np.arange(5000) * 2 * np.pi / 37)
        y, _ = array(x, 37, 10)
        self.assertLess(max(abs(y[-370:])), 0.11)
