"""PD91. Triggered analog taps, active resonator competition and latched outputs."""

import argparse, ctypes as ct, json, hashlib
from pathlib import Path
from time import perf_counter_ns as clock
import numpy as np
from . import resonator_trial as rt
from .resonator import FS, SCALE, array
from .resonator_cost import timed

ft = rt.ft


def streams(seed, case, single):
    x, y, _ = ft.trial(seed, single, "unknown")
    x = np.asarray(x)
    bg, noise = ft.signal(seed, case, len(x))
    raw = (x + noise) / SCALE
    ref = rt.reference(seed, case, raw, bg, noise, x) / SCALE
    node, meta = array(ref, bg.shape[1], 10)
    return (
        {"raw": raw, "ref": raw - (ref - node)[bg.size :]},
        np.asarray(y),
        meta,
        bg.size,
    )


def taps(v):
    i = (
        np.flatnonzero(
            (v[2:-19] >= 0.30) & (v[2:-19] > v[1:-20]) & (v[2:-19] >= v[3:-18])
        )
        + 2
    )
    idx = []
    for j in i:
        if not idx or j >= idx[-1] + 30:
            idx.append(j)
    at = np.array(idx, dtype=int)
    u = v[at[:, None] + np.arange(-2, 20)]
    return at, np.column_stack((u, u * u, np.ones(len(at))))


def train(hidden=False):
    data = []
    labels = []
    for i in range(10):
        for single in (False, True):
            signals, y, _, _ = streams(8601 + i, ft.CASES[i % 6], single)
            for v in signals.values():
                at, a = taps(v)
                data.append(a)
                labels.extend([4] * len(at) if single else y[at // 48])
    x = np.vstack(data)
    if hidden:
        from .hidden_drive import fit

        return fit(x, np.eye(5)[labels])
    return np.ascontiguousarray(
        np.linalg.solve(x.T @ x + np.eye(45), x.T @ np.eye(5)[labels])
    )


def race(s, inhibit=2, step=0.1):
    def f(a):
        u = a * a
        return a * (s + (inhibit - 1) * u - inhibit * u.sum(axis=1, keepdims=True))

    a = np.full(s.shape, 0.05)
    result = np.full(len(s), 4, dtype=np.uint8)
    ticks = np.zeros(len(s), int)
    ties = 0
    for k in range(1, round(10 / step) + 1):
        a += step * f(a + (0.5 * step) * f(a))
        cross = a >= 0.65
        n = cross.sum(axis=1)
        new = (ticks == 0) & (n > 0)
        ticks[new] = k
        ties += int(np.sum(new & (n > 1)))
        # Encode only the one-hot threshold lines. Never compare amplitudes.
        p, q = np.nonzero(cross & (new & (n == 1))[:, None])
        result[p] = q
        a[new] = 0
        if np.all(ticks):
            break
    return result, dict(
        ties=ties,
        timeout=int(np.sum(ticks == 0)),
        wait_ns=int(round(np.where(ticks, ticks * step, 10).sum() * 1000)),
    )


def comparator(s):
    return np.where(s.max(axis=1) < 0.4225, 4, s.argmax(axis=1)).astype(np.uint8)


def grade(at, out, y, single):
    b = at // 48
    n = np.bincount(b, minlength=len(y))
    valid = out < 4
    good = valid & (out == y[b]) & (n[b] == 1)
    return dict(
        correct=0 if single else int(good.sum()),
        wrong=int(np.sum(valid if single else valid & (out != y[b]))),
        held=int(np.sum(~valid)),
        missing=int(np.sum(n == 0)),
        extra=int(np.maximum(n - 1, 0).sum()),
        records=len(b),
        digest=hashlib.sha256(at.astype("<i4").tobytes() + out.tobytes()).hexdigest(),
    )


def study(dll, hidden=False):
    from .hidden_drive import score

    drive = score if hidden else np.matmul
    lib = ct.CDLL(str(dll.resolve()))
    if lib.weight_count() != (901 if hidden else 225):
        raise ValueError("Build and model do not match")
    ptr = ct.c_void_p
    lib.classify.argtypes = [ptr, ct.c_int, ptr, ptr, ptr]
    lib.receive.argtypes = [ptr, ptr, ct.c_int]
    lib.receive.restype = None
    start = clock()
    w = train(hidden)
    times = {"train_ns": clock() - start}
    r = {"weights": w.tolist()}
    for seed in list(range(8701, 8706)) + (list(range(9201, 9206)) if hidden else []):
        rng = np.random.default_rng(seed + 91000)
        gain = rng.normal(1, 0.05, 5)
        offset = rng.normal(0, 0.02, 5)
        for case in ft.CASES:
            for single in (False, True):
                signals, y, meta, warm = streams(seed, case, single)
                for front, v in signals.items():
                    key = f"{case}/{seed}/{int(single)}/{front}/"
                    n = len(v)
                    common = dict(
                        n=n,
                        **(dict(**meta, warm=warm) if front == "ref" else dict(warm=0)),
                    )
                    x = np.clip(np.rint(v * SCALE), -8192, 8192).astype("<i2")
                    ids = np.empty(n, np.int32)
                    out = np.empty(n, np.uint8)
                    size, t = timed(
                        lib.classify,
                        (
                            x.ctypes.data,
                            n,
                            w.ctypes.data,
                            ids.ctypes.data,
                            out.ctypes.data,
                        ),
                    )
                    check, features = taps(x / SCALE)
                    assert np.array_equal(check, ids[:size]) and np.array_equal(
                        out[:size], comparator(drive(features, w))
                    )
                    r[key + "cpu"] = dict(
                        **common, **grade(ids[:size], out[:size], y, single)
                    )
                    times[key + "cpu"] = t
                    start = clock()
                    at, a = taps(v)
                    s = drive(a, w)
                    pre = clock() - start
                    assert np.isfinite(s).all() and abs(s).max() < 5
                    for method in ("max", "race", "free", "error", "fine"):
                        start = clock()
                        if method == "max":
                            z, extra = comparator(s), {}
                        else:
                            z, extra = race(
                                s * gain + offset if method == "error" else s,
                                0 if method == "free" else 2,
                                0.05 if method == "fine" else 0.1,
                            )
                        sim = clock() - start + pre
                        if method == "race":
                            base = z
                        if method in ("fine", "free"):
                            extra["flips"] = int((z != base).sum())
                        _, read = timed(
                            lib.receive, (z.ctypes.data, out.ctypes.data, len(z))
                        )
                        assert np.array_equal(z, out[: len(z)])
                        r[key + method] = dict(
                            **common, **grade(at, z, y, single), **extra
                        )
                        times[key + method] = [read, sim]
        print(seed, flush=True)
    return r, times


def energy(m, v, t, power=1, analog_mw=1):
    n = v["n"]
    k = v["records"]
    ref = v.get("heat_nj", 0) + v.get("stored_nj", 0) + 2e6 * v["warm"] / FS
    if v["warm"]:
        ref += 2e6 * n / FS
    # nJ, fixed elapsed burst even if latched early
    if m == "cpu":
        core = t * power + n * 1.2
    else:
        core = (
            t[0] * power
            + 1e6 * n / FS * (analog_mw + (0.05 if m == "max" else 0))
            + k * (1 if m == "max" else 8.5)
        )
    return (ref + core + 0.1 * k) / 1000


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--hidden", action="store_true")
    p.add_argument("dll", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = p.parse_args()
    r, t = study(a.dll, a.hidden)
    if a.out:
        ft.save(a.out, r, t)
    else:
        assert r == json.loads((a.replay / "run.json").read_text())
