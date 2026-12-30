"""Shared unsigned magnitude lookup, symmetric signed rounding."""

import numpy as np
from .echo import inverse, S


def table(coeff):
    inverse([], coeff)
    d, g, b, a = map(int, coeff)
    x = np.arange(8193, dtype=np.int64)
    den = g * 4096 - b * x
    return np.minimum(65535, (x * S * 4096 + den // 2) // den).astype("<u2")


def filter_block(values, coeff, tail=(), lut=None):
    d, _, _, a = coeff
    if lut is None:
        lut = table(coeff).tolist()
    if len(tail) not in (0, d):
        raise ValueError("bad history")
    result = list(tail) if len(tail) else [0] * d
    for v in values:
        if not -8192 <= v <= 8192:
            raise ValueError("sensor range")
        prior = a * result[-d]
        delta = (abs(prior) + 8192) >> 14
        corrected = (lut[v] if v >= 0 else -lut[-v]) - (delta if prior >= 0 else -delta)
        if abs(corrected) > 32767:
            raise ValueError("unstable")
        result.append(corrected)
    return result[d:], result[-d:]
