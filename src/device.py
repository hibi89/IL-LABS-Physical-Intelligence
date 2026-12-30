"""PD-01. End-to-end synthetic prototype, no hardware timing claims."""

import argparse
import json
from pathlib import Path
import numpy as np


def decide(times, threshold):
    if threshold < 0 or not np.isfinite(threshold):
        raise ValueError("threshold")
    ordered = np.sort(times, axis=1)
    valid = np.isfinite(times).all(1) & (ordered[:, 0] > 0)
    margin = ordered[:, 1] - ordered[:, 0]
    return np.where(valid & (margin > threshold), times.argmin(1), -1)


def direct(x):
    peaks = np.sort(np.argpartition(x, -2, axis=1)[:, -2:], axis=1)
    left, right = peaks.T
    a, b = x[np.arange(len(x))[:, None], peaks].T
    return 2 * (right - left >= 8).astype(int) + (a > b)


def signals(seed, n):
    rng = np.random.default_rng(seed)
    labels = rng.permutation(np.arange(n) % 4)
    gaps = 4 + 8 * (labels // 2) + rng.integers(-1, 2, n)
    first = np.where(labels % 2, 1.0, 0.55)
    x = np.zeros((n, 24))
    x[np.arange(n), 23 - gaps] = first
    x[:, -1] = 1.55 - first
    x *= rng.uniform(0.9, 1.1, (n, 1))
    x += rng.normal(0, 0.035, x.shape)
    return x, labels


def memory(x, enabled=True):
    if (
        x.ndim != 2
        or x.shape[1] != 24
        or not np.isfinite(x).all()
        or abs(x).max() > 1.5
    ):
        raise ValueError("input outside prototype range")
    decay = np.exp(-1 / np.geomspace(0.5, 24, 16)) if enabled else 0.0
    v = np.zeros((len(x), 16))
    for sample in x.T:
        v = decay * v + sample[:, None]
    return v


def fit(v, y):
    a = np.column_stack((v, np.ones(len(v))))
    penalty = np.diag([0.01] * 16 + [0.0])
    return np.linalg.solve(a.T @ a + penalty, a.T @ np.eye(4)[y])


def arrivals(v, w, variation):
    pos = np.maximum(w[:-1], 0) * variation[0]
    neg = np.maximum(-w[:-1], 0) * variation[1]
    current = 4 + w[-1] + v @ pos - v @ neg
    return np.divide(
        400.0,
        current,
        out=np.full_like(current, np.nan),
        where=(current > 0) & (current < 10),
    )


def calibrate(times, y):
    for limit in [0, 1, 3, 6, 12, 24]:
        first = decide(times, limit)
        if np.mean((first != -1) & (first != y)) <= 0.01:
            return limit
    return None


def experiment():
    train, val, test = [
        signals(seed, n) for seed, n in [(41, 512), (42, 256), (43, 512)]
    ]
    x, y = test
    cpu = direct(x)
    report = {"cpu_correct": int((cpu == y).sum()), "n": len(x)}
    raw = {"truth": y.tolist(), "cpu": cpu.tolist()}
    fixed = np.ones((2, 16, 4))
    drift = np.random.default_rng(44).uniform(0.98, 1.02, fixed.shape)
    for name, enabled, variation in [
        ("ideal", True, fixed),
        ("drift", True, drift),
        ("no_memory", False, fixed),
    ]:
        w = fit(memory(train[0], enabled), train[1])
        tval = arrivals(memory(val[0], enabled), w, fixed)
        limit = calibrate(tval, val[1])
        times = arrivals(memory(x, enabled), w, variation)
        initial = decide(times, 0)
        first = decide(times, limit) if limit is not None else np.full(len(x), -1)
        hold = first == -1
        final = first.copy()
        if hold.any():
            final[hold] = direct(x[hold])
        report[name] = dict(
            threshold=limit,
            raw_correct=int((initial == y).sum()),
            held=int(hold.sum()),
            wrong_accepted=int(((first != y) & ~hold).sum()),
            final_correct=int((final == y).sum()),
        )
        raw[name] = dict(
            first=first.tolist(),
            final=final.tolist(),
            raw=initial.tolist(),
            weights=w.round(10).tolist(),
            times=[
                [round(float(i), 8) if np.isfinite(i) else None for i in row]
                for row in times
            ],
        )
    return report, raw


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--out", type=Path)
    mode.add_argument("--replay", type=Path)
    args = parser.parse_args()
    summary, raw = experiment()
    print(json.dumps(summary, indent=2))
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        for name, value in [("summary", summary), ("rows", raw)]:
            (args.out / (name + ".json")).write_text(
                json.dumps(value, allow_nan=False) + "\n"
            )
    if args.replay:
        for name, value in [("summary", summary), ("rows", raw)]:
            if json.loads((args.replay / (name + ".json")).read_text()) != value:
                raise ValueError(name)
        print("PASS")
