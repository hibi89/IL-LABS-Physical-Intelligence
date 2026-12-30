"""Causal PD-12 instrument. A pending peak is evaluated one sample late."""

import math
import numpy as np
from .charge import race

DECAY = np.exp(-1 / np.geomspace(1, 12, 16))


def initial():
    return dict(
        n=0,
        left=0,
        last=0,
        memory=[0.0] * 16,
        first=None,
        end=None,
        count=0,
        clip=False,
    )


def learn(records):
    a = np.array([r["memory"] + [1.0] for r, y in records])
    b = np.eye(4)[[y for r, y in records]]
    return np.linalg.solve(a.T @ a + np.diag([0.01] * 16 + [0.0]), a.T @ b).tolist()


def read(memory, w):
    v = np.asarray(memory)
    w = np.asarray(w)
    i = 4 + w[-1] + v @ np.maximum(w[:-1], 0) - v @ np.maximum(-w[:-1], 0)
    t = race(i, 400, True)
    if not np.isfinite(t).all():
        return -1, None
    order = np.argsort(t)
    return (int(order[0]) if t[order[1]] - t[order[0]] > 2.267 else -1), t.tolist()


def validate(w, data):
    if not data:
        raise ValueError("empty validation")
    hits = [(read(r["memory"], w)[0], y) for r, y in data]
    yes = [a == b for a, b in hits if a >= 0]
    return len(yes) >= 0.5 * len(hits) and len(yes) - sum(yes) <= 0.01 * len(yes)


def emit(s, mode, w, partial):
    l, a = s["first"]
    r, b = s["end"]
    gap = r - l
    reason = (
        "truncated"
        if partial
        else (
            "clip"
            if s["clip"]
            else (
                "count"
                if s["count"] != 2
                else "gap" if gap not in (2, 3, 4, 5, 6, 10, 11, 12, 13, 14) else ""
            )
        )
    )
    row = dict(start=l, end=r, at=s["n"] - 1, reason=reason, final=-1, cpu=False)
    if not reason:
        direct = 2 * int(gap >= 8) + int(a > b)
        if mode == "direct":
            row["final"] = direct
        else:
            dt = math.exp(-gap / 8.24) - math.exp(-1) + 0.008
            dv = (0.97 * a * math.exp(-gap / 250) - 1.03 * b) / 4096 - 0.007
            pair = (
                -1
                if abs(dt) <= 0.05 or abs(dv) <= 0.08
                else 2 * int(dt < 0) + int(dv > 0)
            )
            row.update(volts=[dt, dv], pair=pair)
            if mode == "hybrid":
                choice, t = read(s["snapshot"], w)
                row.update(memory=s["snapshot"], race=choice, times=t)
                if choice != pair:
                    pair = -1
            elif mode == "capture":
                row["memory"] = s["snapshot"]
            row.update(cpu=pair < 0, final=direct if pair < 0 else pair)
    s.update(first=None, end=None, count=0, clip=False)
    s.pop("snapshot", None)
    return row


def feed(s, values, mode="pair", w=None, peak=True, finish=False):
    if mode not in ("direct", "pair", "capture", "hybrid") or (
        mode == "hybrid" and w is None
    ):
        raise ValueError("mode")
    use = mode in ("capture", "hybrid")
    mem = np.array(s["memory"])
    out = []
    for raw in values:
        x = int(raw)
        if not -32768 <= x <= 32767 or x != raw:
            raise ValueError("Q12")
        k = s["n"] - 1
        s["n"] += 1
        v = s["last"]
        if (v >= 1147 and (not peak or (s["left"] < v and v >= x))) or v < -6144:
            if s["first"] is None:
                s["first"] = [k, v]
            s["end"] = [k, v]
            s["count"] += 1
            if use and s["count"] == 2:
                s["snapshot"] = mem.tolist()
        if s["first"] is not None:
            s["clip"] |= abs(v) > 6144
            if k - s["end"][0] >= 15:
                out.append(emit(s, mode, w, False))
        if use:
            mem *= DECAY
            mem += x / 4096
        s["left"], s["last"] = v, x
    s["memory"] = mem.tolist()
    if finish:
        if s["last"] >= 1147 or s["last"] < -6144:
            last = [s["n"] - 1, s["last"]]
            if s["first"] is None:
                s["first"] = last
            s["end"] = last
        if s["first"] is not None:
            out.append(emit(s, mode, w, True))
    return out
