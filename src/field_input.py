"""PD101 continuous analog stream. The reader never receives event labels."""

import numpy as np
from .shared_modes import loop, rotation
from .competition import ft
from .reflection import sensor

PATTERNS = (120, 150, 180, 240, 500, 1000, 5000, 10000, "jitter", "burst")


def generate(
    seed,
    pattern,
    case,
    single,
    n=None,
    hold=30,
    frontend=None,
    details=False,
    physical=None,
):
    n = n or (32 if single else 128)
    rng = np.random.default_rng(seed)
    y = rng.permutation(np.arange(n) % 4)
    dt = 4 + 8 * (y // 2) + rng.integers(-1, 2, n)
    noise_rng = np.random.default_rng(seed + 110000)
    if pattern == "burst":
        jumps = np.where(np.arange(n) % 8 == 7, 1348, 36)
    elif pattern == "dense":
        jumps = noise_rng.integers(24, 37, n)
    elif pattern == "jitter":
        jumps = noise_rng.integers(36, 365, n)
    else:
        jumps = np.full(n, pattern // 5)
    times = np.r_[24, 24 + np.cumsum(jumps[:-1])]
    count = int(times[-1] + max(48, jumps[-1]))
    v = noise_rng.normal(0, 0.025, count)
    for j in range(1 if single else 2):
        where = times + j * dt
        amp = np.where(y % 2 == 1 - j, 1.0, 0.55)
        center = rng.uniform(-0.45, 0.45, n)
        width = rng.uniform(0.65, 1.15, n)
        t = np.arange(-6, 7)
        pulse = amp[:, None] * np.exp(
            -0.5 * ((t - center[:, None]) / width[:, None]) ** 2
        )
        np.add.at(v, where[:, None] + t, pulse)
    v = np.rint(v * 4096) / 4096
    raw = sensor(seed, v, seed + 33000)
    change = np.random.default_rng(seed + 41000)
    a, b = int(count * change.uniform(0.17, 0.29)), int(
        count * change.uniform(0.67, 0.83)
    )
    echo = v.copy()
    echo[8:] += 0.5 * v[:-8]
    middle_noise = noise_rng.normal(0, 0.003, b - a)
    raw[a:b] = np.rint(4096 * (echo[a:b] / (1 + 0.18 * abs(echo[a:b])) + middle_noise))
    if physical is not None:
        raw = physical(seed, v, a, b, middle_noise)
    bg, noise = ft.signal(seed, case, count)
    if frontend is not None:
        func, *options = frontend
        at, clean = func(raw, bg, noise, rotation(bg.shape[1]), hold, *options)
    else:
        samples = np.r_[bg.ravel(), raw.astype(np.int32) + noise] / 4096.0
        at, _, clean = loop(
            samples,
            bg.size,
            rotation(bg.shape[1]),
            np.zeros((5, 5), complex),
            0.03,
            0.0,
            0,
            hold,
        )
    win = clean[at[:, None] + np.arange(-2, 20)]
    chip = np.random.default_rng(seed + 870000)
    analog = (
        win * chip.uniform(0.99, 1.01)
        + chip.uniform(-0.002, 0.002)
        + noise_rng.normal(0, 0.005, win.shape)
    )
    code = np.rint(analog * 4096 / 3)
    x = (np.clip(code, -2048, 2047) * 3).astype("<i2")
    info = (clean, dt, a, b) if details else ()
    if details == "echo":
        # Noise-free counterfactual, for fitting and scoring only.
        k = (seed - 1) % 5
        gain = 1.09 - 0.045 * k
        decay = 0.12 + 0.03 * k
        u = v.copy()
        lag = (3, 4, 5, 11, 13)[k]
        u[lag:] += (0.4 + 0.05 * k) * v[:-lag]
        target = gain * (u / (1 + decay * abs(u)) - v / (1 + decay * abs(v)))
        target[a:b] = (echo / (1 + 0.18 * abs(echo)) - v / (1 + 0.18 * abs(v)))[a:b]
        info += (target,)
    return (
        times,
        y,
        at,
        x,
        count,
        bg.size,
        int(np.sum((code < -2048) | (code > 2047))),
        *info,
    )
