"""Paired reference records for positive-pulse files, PD-17."""

from hashlib import sha256
import numpy as np
from .echo import fit
from .lookup import filter_block


def reference(raw):
    if len(raw) != 2048:
        raise ValueError("expected two 32x16 int16 references")
    p = np.frombuffer(raw, dtype="<i2").reshape(2, 32, 16)
    start, end = map(fit, p)
    if start[0] != end[0] or any(
        abs(a - b) > 0.04 * 16384 for a, b in zip(start[1:], end[1:])
    ):
        raise ValueError("calibration changed")
    return sha256(raw).hexdigest(), start


def correct(s, raw, coeff):
    values, s["feedback"] = filter_block(raw, coeff, s.get("feedback", ()))
    left = s.get("recent", [])
    recent = left + values
    origin = s["n"] - len(left)
    s["recent"] = recent[-48:]
    return values, recent, origin


def guard(rows, values, origin=0):
    for r in rows:
        if r["final"] < 0:
            continue
        a = max(0, r["end"] - 30) - origin
        b = r["end"] + 16 - origin
        if a < 0 or b > len(values) or b - 1 + origin > r["at"]:
            raise ValueError("missing context")
        if min(values[a:b]) < -0.17 * 4096:
            r["candidate"] = r["final"]
            r.update(final=-1, reason="negative residual")
            r.pop("memory", None)
