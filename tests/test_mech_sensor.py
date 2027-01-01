import unittest
import numpy as np
from src.mech_sensor import motion, integrate, step, work, probes, matrices
from src.mech_trial import capture, selected
from src.field_queue import evaluate, prepare, PROFILES


class Mechanics(unittest.TestCase):
    def test_identity(self):
        for seed in range(13701, 13706):
            args = seed, "dense", "drift", False
            for a, b in zip(capture(*args, "identity"), capture(*args, "original")):
                np.testing.assert_array_equal(a, b)

    def test_static_and_work(self):
        for name, row in selected().items():
            q = tuple(row["q"])
            m, c, k = matrices(q)
            x = integrate(step(q), np.ones(500), np.zeros(500))
            np.testing.assert_allclose(
                x[-1, :2], np.linalg.solve(k, [100.0, 0.0]), atol=1e-12
            )
            info = work(q, name.split("-")[0])
            self.assertGreater(info["work_J"], 0)
            self.assertLess(info["remaining_J"], 1e-8 * info["work_J"])

    def test_same_and_common(self):
        q = tuple(selected()["common-coupled"]["q"])
        d = probes()[1]
        z = np.zeros_like(d)
        self.assertLess(np.abs(motion(q, z, d, "common")).max(), 1e-12)
        self.assertGreater(motion(q, d, z, "common").max(), 1)
        np.testing.assert_array_equal(motion(q, z, d, "same"), motion(q, d, z, "same"))

    def test_empty(self):
        row = prepare(
            dict(times=[24], at=[], out=[], y=[0], single=False, n=90, warm=30)
        )
        result = evaluate(
            [row], PROFILES["base"], ("D", 300, 3), np.array([1442, 5756])
        )
        self.assertIsNone(result["max"])
        self.assertEqual(result["ok"], 0)
        self.assertGreater(result["front"], 0)

    def test_equilibrium(self):
        from src.mech_thermal import factors, thermal

        for key in ("common-free", "wave-coupled"):
            q = tuple(selected()[key]["q"])
            A, L, R = factors(q)
            P = L @ L.T
            np.testing.assert_allclose(A @ P @ A.T + R @ R.T, P, atol=1e-12)
            probe = np.array([1, -q[-1], 0, 0])
            expected = probe @ P @ probe
            self.assertAlmostEqual(
                thermal(q, 123, 50000).var() / expected, 1.0, delta=0.04
            )
