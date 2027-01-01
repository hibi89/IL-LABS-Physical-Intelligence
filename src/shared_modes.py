"""Single-port hybrid resonator dynamics, PD96."""

import numpy as np
from numba import njit


@njit
def exchange(a, b, c, s):
    return c * a + 1j * s * b, c * b + 1j * s * a


@njit
def loop(v, warm, rotation, u, eta, theta, switch=0, hold=30):
    if hold < 20:
        raise ValueError("Holdoff shorter than capture")
    n = len(v) - warm
    d = len(u)
    z = np.zeros(d, np.complex128)
    tmp = z.copy()
    mem = np.zeros(3, np.complex128)
    at = np.empty(n // hold + 2, np.int32)
    score = np.empty((len(at), 5))
    clean = np.empty(n)
    c, s = np.cos(theta), np.sin(theta)
    prev = 0.0
    last = -40
    count = 0
    for step in range(len(v)):
        j = step - warm
        pred = mem[0].real + mem[1].real + mem[2].real
        err = v[step] - pred
        if j >= 0:
            clean[j] = err
            if (
                j >= 2
                and j < n - 19
                and j - last >= hold
                and err >= 0.30
                and err > prev
                and err >= v[step + 1] - sum_real_next(mem, rotation)
            ):
                at[count] = j
                last = j
                z[:] = 0
            prev = err
        rate = 0.035 if j < 0 else (eta if j - last >= 20 and abs(err) < 0.115 else 0.0)
        for k in range(3):
            mem[k] = (mem[k] + rate * err) * rotation[k]
        if j >= 0 and j - last < 18:
            z[0] += max(err - 0.18, 0.0)
            tmp[:] = 0
            for a in range(d):
                b = 1.16 * z[a] / np.sqrt(1 + z[a].real ** 2 + z[a].imag ** 2)
                for k in range(d):
                    tmp[k] += b * u[a, k]
            z, tmp = tmp, z
            sign = (
                -1
                if (switch == 1 and (j - last) % 2) or (switch == 2 and count % 2)
                else 1
            )
            for k in range(3):
                z[0], mem[k] = exchange(z[0], mem[k], c, sign * s)
            if j - last == 17:
                for k in range(5):
                    score[count, k] = z[d - 5 + k].real
                count += 1
    return at[:count], score[:count], clean


@njit
def sum_real_next(m, r):
    return (m[0] * r[0] + m[1] * r[1] + m[2] * r[2]).real


def rotation(p, offset=0):
    return np.exp(2j * np.pi * np.arange(1, 4) * (1 + offset) / p)
