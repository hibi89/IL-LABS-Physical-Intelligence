"""Direct element-wise channel check, separate from the timed implementation."""

import cmath
import math
import unittest

import numpy as np

from src.qia import data, quantum


def reference(bits, gamma):
    # Build the entire unitary by its action on each basis ket.
    rho = np.zeros((4, 4), complex)
    rho[0, 0] = 1
    for bit in bits:
        u = np.zeros_like(rho)
        a = math.pi / 8 + bit * math.pi / 4
        b = math.pi / 8
        for col in range(4):
            c, t = divmod(col, 2)
            for row in range(4):
                i, j = divmod(row, 2)
                first = math.cos(a + (c - i) * math.pi / 2)
                second = math.cos(b + (t - (j ^ i)) * math.pi / 2)
                u[row, col] = first * second * cmath.exp(1j * (2 * i - 1) * math.pi / 6)
        evolved = u @ rho @ u.conj().T
        rho.fill(0)
        # A jump can only affect a shared excitation of bra and ket.
        for i in range(4):
            for j in range(4):
                for jumps in range(4):
                    if jumps & i & j != jumps:
                        continue
                    r, s = i ^ jumps, j ^ jumps
                    factor = gamma ** jumps.bit_count()
                    factor *= (1 - gamma) ** ((r.bit_count() + s.bit_count()) / 2)
                    rho[r, s] += factor * evolved[i, j]
    return rho.diagonal().real


class Reference(unittest.TestCase):
    def test_superposition(self):
        _, x = data.sample(7, [64, 16, 32])
        for g in (0, 0.2, 0.5, 1):
            expected = [reference(bits, g) for bits in x[:8]]
            actual = quantum.encode(x[:8], "super", g)
            np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-10)
