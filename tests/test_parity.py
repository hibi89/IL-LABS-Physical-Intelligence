import unittest
import numpy as np
from src.parity import respond
from src.mech_sensor import probes, matrices
from src.mech_trial import price


class TestParity(unittest.TestCase):
    def test_same_projection(self):
        d, e, _ = probes()
        z = d * 0
        tag = "mode_.02_1_0"
        np.testing.assert_allclose(respond(tag, 1, d, e), respond(tag, 1, d + e, z))

    def test_modes(self):
        q = (0.5, 1.0, 100.0, 1.0, 0.35, 0.02, 0.0)
        _, _, k = matrices(q)
        np.testing.assert_allclose(k @ [1, 1], [100, 100])
        np.testing.assert_allclose(k @ [1, -1], [104, -104])
        d = probes()[1]
        z = d * 0
        for leak in (0, 0.25, 1):
            tag = f"mode_.02_{leak}_0"
            ratio = respond(tag, 1, z, d).sum() / respond(tag, 1, d, z).sum()
            self.assertAlmostEqual(ratio, leak + (1 - leak) * 2 / 102, places=9)

    def test_power(self):
        v = {"ms": 100}
        self.assertAlmostEqual(
            price("common-free", v, 5) - price("mode_.02_0_100", v, 5), 5
        )
