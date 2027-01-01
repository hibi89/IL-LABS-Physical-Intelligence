"""PD87. Causal harmonic background subtraction ahead of both vibration readers."""

import argparse, json
from pathlib import Path
from time import perf_counter_ns
import numpy as np
from .change_test import trial, record, run, model, guard, flag
from .reflection import save

CASES = ("clean", "white", "locked", "sync", "drift", "stop")
METHODS = ("raw", "mean", "f1", "f3", "rolling")
READERS = ("11", "cpuA0")


def signal(seed, case, n):
    period = 48 if case == "sync" else 37
    t = np.arange(-8 * period, n)
    rng = np.random.default_rng(seed + 87000)
    phases = rng.uniform(-np.pi, np.pi, 3)
    y = rng.normal(0, 100, len(t))
    if case == "clean":
        y.fill(0)
    elif case != "white":
        phase = (
            2
            * np.pi
            * (t + (0.005 * np.maximum(t, 0) if case == "drift" else 0))
            / period
        )
        waves = sum(
            a * np.sin(k * phase + b)
            for k, (a, b) in enumerate(zip((420, 170, 90), phases), 1)
        )
        if case == "stop":
            waves[t >= n // 2] = 0
        y += waves
    z = np.rint(y).astype(np.int32)
    return z[:-n].reshape(8, period), z[-n:]


def project(x, k):
    p = x.shape[-1]
    angle = np.outer(np.arange(p), np.arange(1, k + 1)) * 2 * np.pi / p
    basis = np.column_stack((np.cos(angle), np.sin(angle)))
    return ((x @ basis) * (2 / p)) @ basis.T


def remove(x, bg, method):
    if method == "raw":
        return x
    p = bg.shape[1]
    if method == "rolling":
        # For block j the window ends at block j-1. Discard partial future blocks.
        history = np.r_[bg, x[: len(x) // p * p].reshape(-1, p)]
        windows = np.lib.stride_tricks.sliding_window_view(history, 8, axis=0)
        estimate = project(
            np.median(windows[: (len(x) + p - 1) // p], axis=-1), 3
        ).ravel()
    else:
        template = bg[-4:].mean(axis=0)
        estimate = (
            template - template.mean()
            if method == "mean"
            else project(template, int(method[1]))
        )
        estimate = np.tile(estimate, (len(x) + p - 1) // p)
    return x - np.rint(estimate[: len(x)]).astype(np.int32)


def grade(rows, y, single):
    bins = [[] for _ in y]
    for r in rows:
        bins[r["start"] // 48].append(r)
    return dict(
        correct=(
            sum(
                len(b) == 1 and b[0]["end"] // 48 == i and b[0]["final"] == y[i]
                for i, b in enumerate(bins)
            )
            if not single
            else 0
        ),
        wrong=sum(
            r["final"] >= 0 and (single or r["final"] != y[i])
            for i, b in enumerate(bins)
            for r in b
        ),
        held=sum(r["final"] < 0 for r in rows),
        missing=sum(not b for b in bins),
        extra=sum(max(0, len(b) - 1) for b in bins),
        cross=sum(r["start"] // 48 != r["end"] // 48 for r in rows),
    )


def process(raw, bg, method, w, reader, measure):
    t = perf_counter_ns()
    filtered = remove(raw, bg, method)
    f = perf_counter_ns()
    x, info, _ = record(filtered.tolist(), measure)
    events = run(x, w, reader)
    guard(events, x)
    flag(events, info, True)
    return events, [f - t, perf_counter_ns() - t], len(info["changes"])


def study():
    w = model()
    report = {}
    times = {}
    for case in CASES:
        for seed in range(8701, 8706):
            for single in (False, True):
                x, y, measure = trial(seed, single, "unknown")
                bg, noise = signal(seed, case, len(x))
                raw = noise + x
                for method in np.random.default_rng(seed).permutation(METHODS).tolist():
                    for reader in READERS:
                        key = f"{case}/{seed}/{int(single)}/{method}/{reader}"
                        rows, times[key], probes = process(
                            raw, bg, method, w, reader, measure
                        )
                        report[key] = dict(**grade(rows, y, single), probes=probes)
        print(case, flush=True)
    return report, times


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--replay", type=Path)
    args = parser.parse_args()
    report, times = study()
    if args.out:
        save(args.out, report, times)
    elif report != json.loads((args.replay / "run.json").read_text()):
        raise ValueError("PD87 replay mismatch")
