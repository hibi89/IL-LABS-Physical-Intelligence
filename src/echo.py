"""One delayed reflection, static compression and causal Q12 inverse."""

import numpy as np

S = 16384


def fit(probes):
    p = np.asarray(probes)
    if p.shape != (32, 16) or p.dtype.kind != "i" or np.any((p < -6144) | (p > 6144)):
        raise ValueError("expected 32 x 16 Q12 probes")
    low, high = (p[i::2].mean(0) / 4096 for i in (0, 1))
    if not (0.25 < low[0] < 0.7 and low[0] < high[0] < 1.3):
        raise ValueError("bad reference")
    b = (2 * low[0] - high[0]) / (high[0] - low[0])
    gain = high[0] * (1 + b)
    delay = int(np.argmax(high[2:])) + 2
    if not (0 <= b <= 0.35 and 0.8 <= gain <= 1.2):
        raise ValueError("bad gain")
    if gain - b * high[delay] <= 0:
        raise ValueError("bad echo")
    a = high[delay] / (gain - b * high[delay])
    if not 0.25 <= a <= 0.7:
        raise ValueError("bad reflection")
    expected = np.zeros_like(p, dtype=float)
    expected[::2, 0] = 0.5
    expected[1::2, 0] = 1
    expected[:, delay] = expected[:, 0] * a
    if np.max(abs(p / 4096 - gain * expected / (1 + b * expected))) > 0.025:
        raise ValueError("unmodelled probe")
    return [delay, *[int(round(t * S)) for t in (gain, b, a)]]


def divround(x, d):
    return (abs(x) + d // 2) // d * (1 if x >= 0 else -1)


def inverse(x, coeff, mode="11", tail=()):
    delay, g, b, a = coeff
    if not (
        2 <= delay <= 15
        and 13000 <= g <= 20000
        and 0 <= b <= 5800
        and 0 <= a <= 11500
        and mode in ("00", "10", "01", "11")
    ):
        raise ValueError("invalid filter")
    if len(tail) not in (0, delay):
        raise ValueError("bad history")
    out = list(tail) if len(tail) else [0] * delay
    for r in x:
        t = int(r)
        if abs(t) > 8192:
            raise ValueError("sensor range")
        if mode[0] == "1":
            t = divround(t * S * 4096, g * 4096 - b * abs(t))
        if mode[1] == "1":
            t -= divround(a * out[-delay], S)
        if abs(t) > 32767:
            raise ValueError("unstable")
        out.append(t)
    return out[delay:], out[-delay:]
