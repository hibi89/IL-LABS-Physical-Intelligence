"""PD93. Reciprocal resonators with identical local saturating kicks."""

import numpy as np


def propagator(h):
    d, v = np.linalg.eigh(h)
    return (v * np.exp(1j * d)) @ v.T


def evolve(x, h, target=None, beta=12):
    u = propagator(h)
    z = np.zeros((len(x), len(h)), complex)
    history = []
    for a in x.T:
        z[:, 0] += a
        inv = 1 / (1 + abs(z) ** 2)
        b = 1.16 * np.sqrt(inv) * z
        if target is not None:
            history.append((z, b, inv))
        z = b @ u
    logits = z[:, -5:].real.copy()
    if target is None:
        return logits
    p = np.exp(beta * logits)
    p /= p.sum(axis=1, keepdims=True)
    loss = -np.log(p[np.arange(len(x)), target]).mean()
    p[np.arange(len(x)), target] -= 1
    dz = np.zeros_like(z)
    dz[:, -5:] = beta * p / len(x)
    du = np.zeros_like(u)
    for z, b, inv in reversed(history):
        du += b.conj().T @ dz
        db = dz @ u.conj().T
        dz = 1.16 * np.sqrt(inv) * (db - z * inv * (db * z.conj()).real)
    # Frechet derivative of exp(iH) for real symmetric perturbations.
    d, v = np.linalg.eigh(h)
    kernel = (
        1j * np.exp(0.5j * (d[:, None] + d)) * np.sinc((d[:, None] - d) / (2 * np.pi))
    )
    g = v @ ((v.T @ du @ v) * kernel.conj()).real @ v.T
    return loss, (g + g.T) / 2


def fit(x, y, n, sparse=False):
    rng = np.random.default_rng(9300 + n)
    idx = np.arange(n)
    distance = abs(idx[:, None] - idx)
    mask = np.minimum(distance, n - distance) <= (2 if sparse else n)
    a = rng.normal(0, 0.9 / np.sqrt(n), size=(n, n))
    h = (a + a.T) * mask + np.diag(rng.uniform(-1, 1, n))
    m = v = 0.0
    for t in range(1, 1601):
        i = rng.integers(len(x), size=96)
        loss, g = evolve(x[i], h, y[i])
        m = 0.9 * m + 0.1 * g
        v = 0.999 * v + 0.001 * g * g
        h -= (
            mask
            * (0.008 if t <= 1200 else 0.002)
            * m
            / (1 - 0.9**t)
            / (np.sqrt(v / (1 - 0.999**t)) + 1e-8)
        )
    return h


def latch(s, margin):
    wins = (s[:, :, None] - s[:, None, :] > margin).sum(axis=2) == 4
    code = np.full(len(s), 4, dtype=np.uint8)
    i, j = np.nonzero(wins)
    code[i] = j
    return code
