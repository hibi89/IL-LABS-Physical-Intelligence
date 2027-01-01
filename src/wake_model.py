"""PD98 readout, confidence, deadline queues and storage accounting."""

import numpy as np
from numba import njit
from .coupled import propagator
from .shared_modes import loop, rotation
from .competition import ft


def scores(x, w):
    k = (len(w) - 5) // 28
    u = w[: 23 * k].reshape(23, k)
    b = w[23 * k :].reshape(k + 1, 5)
    return np.maximum(0, x @ u[:-1] + u[-1]) @ b[:-1] + b[-1]


def train(x, y, k):
    rng = np.random.default_rng(9800 + k)
    w = rng.normal(0, 0.18, 28 * k + 5)
    u = w[: 23 * k].reshape(23, k)
    b = w[23 * k :].reshape(k + 1, 5)
    m = v = 0.0
    for epoch in range(60):
        order = rng.permutation(len(x))
        for i in range(0, len(x), 128):
            j = order[i : i + 128]
            a = x[j]
            h = np.maximum(0, a @ u[:-1] + u[-1])
            d = (h @ b[:-1] + b[-1] - y[j]) / len(j)
            q = (d @ b[:-1].T) * (h > 0)
            g = np.r_[(a.T @ q).ravel(), q.sum(0), (h.T @ d).ravel(), d.sum(0)]
            t = epoch * ((len(x) + 127) // 128) + i // 128 + 1
            m = 0.9 * m + 0.1 * g
            v = 0.999 * v + 0.001 * g * g
            w -= 0.003 * (m / (1 - 0.9**t)) / (np.sqrt(v / (1 - 0.999**t)) + 1e-8)
    return w


def events(seed, case, single, models):
    x, y, measure = ft.trial(seed, single, "unknown")
    bg, noise = ft.signal(seed, case, len(x))
    v = np.r_[bg.ravel(), np.asarray(x) + noise] / 4096.0
    physical = {}
    for k, h in models.items():
        i, s, c = loop(
            v,
            bg.size,
            rotation(bg.shape[1]),
            np.ascontiguousarray(propagator(h)),
            0.03,
            0.0,
        )
        if physical:
            assert np.array_equal(at, i) and np.array_equal(c, clean)
        at, clean = i, c
        # Preserve full complex modal amplitudes for envelope control.
        z = np.zeros((len(i), k), complex)
        u = propagator(h)
        for j in range(18):
            z[:, 0] += np.maximum(c[i + j] - 0.18, 0.0)
            z = (1.16 * z / np.sqrt(1 + abs(z) ** 2)) @ u
        np.testing.assert_allclose(z[:, -5:].real, s, atol=1e-11)
        physical[k] = z[:, -5:]
    a = np.clip(
        np.rint(clean[at[:, None] + np.arange(-2, 20)] * 4096), -8192, 8192
    ).astype("<i2")
    return at, a, physical, np.asarray(y), clean, measure, bg.shape[1]


def confidence(s, absolute=False):
    z = s.real
    b = z.argmax(1)
    u = abs(s) if absolute else z.copy()
    top = u[np.arange(len(s)), b]
    u[np.arange(len(s)), b] = -np.inf
    return b.astype(np.uint8), top - u.max(1)


def cpu(s, m):
    b, gap = confidence(s)
    return np.where((s.max(1) < 0.4225) | (gap < m), 4, b).astype(np.uint8)


@njit
def batches(at, wait, cap):
    hist = np.zeros(27, np.int64)
    maxwait = np.zeros(27, np.int64)
    start = 0
    while start < len(at):
        end = start + 1
        while end < len(at) and end - start < cap and (at[end] - at[start]) * 5 <= wait:
            end += 1
        size = end - start
        elapsed = (at[end - 1] - at[start]) * 5 if size == cap else wait
        hist[size] += 1
        maxwait[size] = max(maxwait[size], elapsed)
        start = end
    return hist, maxwait


def account(
    n,
    warm,
    events,
    k,
    absolute,
    buffer,
    cap,
    hist,
    maxwait,
    ns,
    power=1,
    wake=100,
    scale=1,
    hold=1,
):
    # nJ. Input sampled continuously. Sensor itself common and excluded.
    calls = int(sum(hist))
    used = int(np.arange(27) @ hist)
    span = (n + warm) * 5
    cpu_ns = float(np.dot(ns, hist))
    analog = span * (0.15 + 0.15 * scale) + 3
    decision = events * (1 + k + 0.09 * scale * (k * 50 + k * (k - 1))) if k else events
    gating = events * (1 + 2 * absolute) if k and buffer != "none" else 0
    adc = {"A": 22 * used, "D": n, "E": 22 * events, "none": 0}[buffer]
    fifo = 96 * cap if buffer != "none" else 0
    ring = {
        "A": (0.2 * n + 0.01 * n * 5) * hold,
        "D": 0.1 * (2 * n + 44 * used),
        "E": (0.05 * n + 0.002 * n * 5) * hold,
        "none": 0,
    }[buffer]
    storage = ring + fifo * 0.000005 * span + 9.6 * used
    sleep = span * 0.001 if buffer != "none" else 0
    total = (
        analog
        + decision
        + gating
        + adc
        + storage
        + sleep
        + calls * wake
        + power * cpu_ns
        + 0.1 * events
    )
    latency = max(
        [95]
        + [
            95 + (22 if buffer == "A" else 0) + 10 + maxwait[j] + ns[j] / 1000
            for j in range(1, 27)
            if hist[j]
        ]
    )
    return dict(
        energy=total / 1000,
        latency=float(latency),
        calls=calls,
        used=used,
        adc=adc,
        storage=storage / 1000,
        fifo=fifo,
        cpu=cpu_ns / 1000,
        front=analog / 1000,
        decision=decision / 1000,
        gate=gating / 1000,
        sleep=sleep / 1000,
        output=0.0001 * events,
    )
