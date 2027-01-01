"""PD94. Perturbed training on all five echo delays."""

import numpy as np
from .coupled import evolve
from .competition import streams, ft, taps


def training():
    x, y = [], []
    for i in range(30):
        for single in (False, True):
            signals, labels, _, _ = streams(8501 + i, ft.CASES[i % 6], single)
            at, a = taps(signals["ref"])
            x.append(a[:, 2:20])
            y.extend([4] * len(at) if single else labels[at // 48])
    return np.vstack(x), np.asarray(y)


def tune(h, x, y, gate):
    h = h.copy()
    n = len(h)
    rng = np.random.default_rng(9400 + n)
    if gate:
        x = np.maximum(x - 0.18, 0)
    m = v = 0.0
    for j in range(1, 2401):
        idx = rng.integers(len(x), size=96)
        e = np.triu(rng.normal(0, 0.025, h.shape), 1)
        factor = 1 + e + e.T
        perturbed = h * factor + np.diag(rng.normal(0, 0.005, n))
        _, g = evolve(x[idx], perturbed, y[idx], 24)
        g *= factor
        m = 0.9 * m + 0.1 * g
        v = 0.999 * v + 0.001 * g * g
        h -= (
            (0.003 if j <= 1700 else 0.0006)
            * m
            / (1 - 0.9**j)
            / (np.sqrt(v / (1 - 0.999**j)) + 1e-8)
        )
    return h
