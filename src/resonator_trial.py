"""End-to-end matched PD87 streams, with blind event detection and calibration."""

import argparse, json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter_ns as clock
import numpy as np
from . import fourier_trial as ft
from .resonator import array, digital, SCALE

METHODS = (
    "raw",
    "mean",
    "f3",
    "rolling",
    "iir",
    "q10",
    "q40",
    "mistuned",
    "ref",
    "leak",
)


def reference(seed, case, raw, bg, noise, x):
    n = len(raw)
    rng = np.random.default_rng(seed + 87000)
    rng.uniform(-np.pi, np.pi, 3)
    white = rng.normal(0, 100, bg.size + n)
    independent = np.random.default_rng(seed + 89000).normal(0, 100, bg.size + n)
    total = np.r_[bg.ravel(), noise].astype(float)
    if case != "clean":
        total += independent - white
    return total


def front(method, raw, bg, ref, x):
    p = bg.shape[1]
    meta = {}
    if method in ft.METHODS:
        y = ft.remove(raw, bg, method)
    else:
        signal = np.r_[bg.ravel(), raw] / SCALE
        if method == "iir":
            out = digital(signal, p)
        else:
            aux = method in ("ref", "leak")
            drive = ref / SCALE if aux else signal
            if method == "leak":
                drive[bg.size :] += 0.1 * x / SCALE
            out, meta = array(
                drive,
                p,
                40 if method == "q40" else 10,
                0.005 if method == "mistuned" else 0.0,
            )
            if aux:
                out = signal - (drive - out)
        y = np.rint(out[bg.size :] * SCALE)
    meta["clip"] = int(np.count_nonzero(abs(y) > 8192))
    return np.clip(y, -8192, 8192).astype(np.int32), meta


def task(pair):
    case, seed = pair
    results, times = {}, {}
    for single in (False, True):
        x, labels, measure = ft.trial(seed, single, "unknown")
        x = np.asarray(x)
        bg, noise = ft.signal(seed, case, len(x))
        raw = x + noise
        ref = reference(seed, case, raw, bg, noise, x)
        for method in np.random.default_rng(seed).permutation(METHODS).tolist():
            key = f"{case}/{seed}/{int(single)}/{method}"
            start = clock()
            y, meta = front(method, raw, bg, ref, x)
            after = clock()
            z, info, buf = ft.record(y.tolist(), measure)
            calibrated = clock()
            rows = ft.run(z, None, "cpuA0")
            ft.guard(rows, z)
            ft.flag(rows, info, True)
            done = clock()
            times[key] = [
                after - start,
                calibrated - after,
                done - calibrated,
                done - start,
            ]
            results[key] = dict(
                **ft.grade(rows, labels, single),
                **meta,
                probes=len(info["changes"]),
                probe_bytes=len(buf),
                rmse=round(float(np.sqrt(np.mean((y - x) ** 2))), 5),
            )
    print(case, seed, flush=True)
    return results, times


def study(workers):
    result, times = {}, {}
    with ProcessPoolExecutor(workers) as pool:
        for r, t in pool.map(
            task, [(case, seed) for case in ft.CASES for seed in range(8701, 8706)]
        ):
            result.update(r)
            times.update(t)
    old = json.loads(Path("reports/pd87-v1/run.json").read_text())
    for k, r in result.items():
        if k.split("/")[-1] in ft.METHODS:
            assert all(r[f] == v for f, v in old[k + "/cpuA0"].items())
    return result, times


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--workers", type=int, default=3)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = p.parse_args()
    r, t = study(a.workers)
    if a.out:
        ft.save(a.out, r, t)
    elif r != json.loads((a.replay / "run.json").read_text()):
        raise ValueError("PD89 replay mismatch")
