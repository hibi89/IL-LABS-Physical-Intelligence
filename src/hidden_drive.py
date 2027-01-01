"""PD92. Fixed analog rectifiers and two conductance matrices."""

import numpy as np


def score(a, w):
    u = w[:736].reshape(23, 32)
    b = w[736:].reshape(33, 5)
    return np.maximum(0, a[:, :22] @ u[:-1] + u[-1]) @ b[:-1] + b[-1]


def fit(x, y):
    rng = np.random.default_rng(92)
    w = rng.normal(0, 0.18, 901)
    u = w[:736].reshape(23, 32)
    b = w[736:].reshape(33, 5)
    m = np.zeros_like(w)
    v = np.zeros_like(w)
    t = 0
    for _ in range(60):
        order = rng.permutation(len(x))
        for i in range(0, len(x), 128):
            idx = order[i : i + 128]
            a = x[idx, :22]
            h = np.maximum(0, a @ u[:-1] + u[-1])
            d = (h @ b[:-1] + b[-1] - y[idx]) / len(idx)
            q = (d @ b[:-1].T) * (h > 0)
            g = np.r_[(a.T @ q).ravel(), q.sum(0), (h.T @ d).ravel(), d.sum(0)]
            t += 1
            m = 0.9 * m + 0.1 * g
            v = 0.999 * v + 0.001 * g * g
            w -= 0.003 * (m / (1 - 0.9**t)) / (np.sqrt(v / (1 - 0.999**t)) + 1e-8)
    return w
