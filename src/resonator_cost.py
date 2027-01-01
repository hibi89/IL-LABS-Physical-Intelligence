"""PD90. C firmware replay and accounting for sensor-side alternatives."""

import argparse, ctypes as ct, json
from pathlib import Path
from time import perf_counter_ns
from statistics import median
import numpy as np
from scipy.signal import iirnotch
from . import resonator_trial as rt
from .resonator import digital, FS

ft = rt.ft
methods = rt.METHODS + ("sub", "riir", "delay", "gain")
modes = {"mean": 1, "f3": 2, "rolling": 3, "iir": 4, "riir": 5}


def timed(f, args):
    rc = f(*args)
    times = []
    for _ in range(7):
        t = perf_counter_ns()
        result = f(*args)
        times.append(perf_counter_ns() - t)
        assert result == rc
    return rc, median(times)


def study(path, start_seed=8701):
    lib = ct.CDLL(str(path.resolve()))
    lib.filter_stream.argtypes = [ct.c_int] * 3 + [ct.c_void_p] * 3
    lib.bench.argtypes = lib.filter_stream.argtypes + [ct.c_void_p] * 3
    results, times = {}, {}
    for seed in range(start_seed, start_seed + 5):
        for single in (False, True):
            x, labels, measure = ft.trial(seed, single, "unknown")
            x = np.asarray(x)
            n = len(x)
            probes = np.stack([measure(j, 8) for j in range(0, n + 1, 64)]).astype(
                "<i2"
            )
            assert probes.size == 128 * (1 + n // 64)
            for case in ft.CASES:
                bg, noise = ft.signal(seed, case, n)
                p = bg.shape[1]
                raw = x + noise
                ref = rt.reference(seed, case, raw, bg, noise, x)
                angle = np.outer(np.arange(p), np.arange(1, 4)) * 2 * np.pi / p
                basis = np.column_stack((np.cos(angle), np.sin(angle)))
                notch = np.array(
                    [
                        np.r_[b, a[1:]]
                        for b, a in (iirnotch(k * FS / p, 10, fs=FS) for k in (1, 2, 3))
                    ]
                )
                for m in np.random.default_rng(seed).permutation(methods).tolist():
                    key = f"{case}/{seed}/{int(single)}/{m}"
                    mode = modes.get(m, 0)
                    coef = notch if mode >= 4 else basis
                    meta = {}
                    if m in ("sub", "riir"):
                        z = ref if m == "sub" else np.rint(ref)
                        y = raw - z[-n:] + (digital(z, p)[-n:] if mode == 5 else 0)
                        meta["clip"] = int(np.sum(abs(y) > 8192))
                        y = np.clip(np.rint(y), -8192, 8192).astype(int)
                    elif m in ("delay", "gain"):
                        z = 1.1 * ref if m == "gain" else np.r_[0, ref[:-1]]
                        y, meta = rt.front("ref", raw, bg, z, x)
                    else:
                        y, meta = rt.front(m, raw, bg, ref, x)
                    src = (
                        np.r_[np.rint(ref), raw]
                        if mode == 5
                        else np.r_[bg.ravel(), raw if mode else y]
                    )
                    assert abs(src).max() <= 8192
                    src = src.astype("<i2")
                    out = np.empty(n, np.int16)
                    rows = np.empty((2048, 12), np.int32)
                    count = ct.c_int()
                    args = (
                        mode,
                        n,
                        p,
                        src.ctypes.data,
                        coef.ctypes.data,
                        out.ctypes.data,
                    )
                    rc, a = timed(lib.filter_stream, args)
                    assert rc == 0
                    total, b = timed(
                        lib.bench,
                        args + (probes.ctypes.data, rows.ctypes.data, ct.byref(count)),
                    )
                    assert 0 < total <= 2048 and count.value > 0, (key, total)
                    rec = [
                        dict(start=int(v[0]), end=int(v[1]), final=int(v[6]))
                        for v in rows[:total]
                    ]
                    warm = (
                        0 if m in ("raw", "sub") else p * (4 if mode in (1, 2) else 8)
                    )
                    samples = n * (1 + (mode == 5)) + (warm if mode else 0)
                    results[key] = dict(
                        **ft.grade(rec, labels, single),
                        **meta,
                        changed=int(np.sum(y != out)),
                        delta=int(abs(y - out).max()),
                        state=lib.state_size(),
                        records=total,
                        probes=count.value,
                        warm=warm,
                        n=n,
                        adc=samples + 128 * count.value,
                        io=2 * samples + 264 * count.value + 48 * total,
                    )
                    times[key] = [a, b]
        print(seed, flush=True)
    return results, times


def energy(m, r, t, power=1):
    units = int("heat_nj" in r) + int(
        m in ("ref", "leak", "sub", "riir", "gain", "delay")
    )
    return (
        t[1] * power
        + r["adc"]
        + 0.1 * r["io"]
        + r.get("heat_nj", 0)
        + r.get("stored_nj", 0)
        + units * 1e6 * (r["warm"] + r["n"]) / FS
    ) / 1000


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--start-seed", type=int, default=8701)
    parser.add_argument("dll", type=Path)
    g = parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = parser.parse_args()
    r, t = study(a.dll, a.start_seed)
    if a.out:
        ft.save(a.out, r, t)
    else:
        assert r == json.loads((a.replay / "run.json").read_text())
