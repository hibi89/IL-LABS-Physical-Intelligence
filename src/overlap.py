"""PD-13. Compare one broad pulse against a merged pair, only on review."""

import numpy as np
from .live import feed, DECAY
from .charge import race


def bank():
    t = np.arange(-7, 8)

    def shapes(pos):
        return np.array(
            [
                np.exp(-0.5 * ((t - c) / width) ** 2)
                for c in pos
                for width in [0.65, 0.82, 0.98, 1.15]
            ]
        )

    strong = shapes(np.arange(-1.0, 1.01, 0.25))
    weak = shapes(np.arange(1.25, 4.76, 0.25)) * 0.55
    both = strong[:, None, :] + weak[None, :, :]
    return (
        np.vstack([strong, 0.55 * strong]),
        both.reshape(-1, 15),
        both.reshape(-1, 15)[:, ::-1],
    )


TEMPLATES = bank()
POWERS = DECAY ** np.arange(65)[:, None]


def recover(rows, x, origin=0):
    for r in rows:
        l = r["start"]
        if r["reason"] != "count" or r["end"] != l or l < 7 or l + 7 > r["at"]:
            continue
        if l - 7 < origin:
            raise ValueError("missing overlap history")
        window = np.asarray(x[l - 7 - origin : l + 8 - origin]) / 4096
        errors = [float(((b - window) ** 2).sum(1).min()) for b in TEMPLATES]
        r["errors"] = errors
        idx = int(np.argmin(errors))
        if idx and errors[idx] <= 0.12 and sorted(errors)[1] - errors[idx] >= 0.08:
            r.update(reason="", cpu=True, final=2 - idx, recovered=True)
    return rows


def accumulate(memory, values):
    n = len(values)
    return memory * POWERS[n] + np.asarray(values)[::-1] @ POWERS[:n] / 4096


def fast(s, x, w, finish=False):
    start = s["n"]
    base = np.array(s["memory"])
    pending = s.get("pending", [])
    prior = s.get("snapshot")
    first = s.get("first")
    prev = s["last"]
    last_end = s["end"]
    before = s["count"]
    end = start + len(x)
    rows = feed(s, x, "pair", finish=finish)
    points = {r["end"]: r for r in rows if not r["reason"]}
    if s["count"] == 2:
        points[s["end"][0]] = s
    if before == 2 and prior is not None:
        for k, r in list(points.items()):
            if k < start - 1:
                r["snapshot"] = prior
                del points[k]
    stops = sorted(
        set(range((start // 64 + 1) * 64, end + 1, 64)) | {k + 1 for k in points}
    )
    pos = start
    for stop in stops:
        pending.extend(x[pos - start : stop - start])
        if pending:
            base = accumulate(base, pending)
        pending = []
        if stop - 1 in points:
            points[stop - 1]["snapshot"] = base.tolist()
        pos = stop
    pending.extend(x[pos - start :])
    s["pending"] = pending
    s["memory"] = base.tolist()
    targets = [r for r in rows if not r["reason"]]
    if targets:
        v = np.array([r.pop("snapshot") for r in targets])
        w = np.asarray(w)
        times = race(
            4 + w[-1] + v @ np.maximum(w[:-1], 0) - v @ np.maximum(-w[:-1], 0),
            400,
            True,
        )
        for r, m, t in zip(targets, v, times):
            valid = bool(np.isfinite(t).all())
            order = np.argsort(t)
            choice = (
                int(order[0]) if valid and t[order[1]] - t[order[0]] > 2.267 else -1
            )
            r.update(
                memory=m.tolist(), race=choice, times=t.tolist() if valid else None
            )
            if choice != r["pair"]:
                l, b = r["start"], r["end"]
                a = first[1] if l < start - 1 else x[l - start] if l >= start else prev
                z = (
                    last_end[1]
                    if b < start - 1
                    else x[b - start] if b >= start else prev
                )
                r.update(cpu=True, final=2 * int(b - l >= 8) + int(a > z))
    return rows
