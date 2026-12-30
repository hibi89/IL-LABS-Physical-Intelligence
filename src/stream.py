import os

for key in (
    "OPENBLAS_NUM_THREADS",
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "BLIS_NUM_THREADS",
):
    os.environ[key] = "1"
import argparse, json, platform, subprocess
from pathlib import Path
from statistics import median
from time import perf_counter_ns as tick
import numpy as np
from .device import signals, fit, direct, decide, arrivals

OPTIONS = {"base": (0.5, 24, 0), "A": (0.5, 24, 2), "B": (1, 12, 0), "AB": (1, 12, 2)}
SEEDS = range(601, 606)


def generate(seed, n):
    x, y = signals(seed, n)
    pads = np.random.default_rng(seed + 3000).integers(8, 28, n)
    ends = np.cumsum(pads + 24) - 1
    data = np.zeros(ends[-1] + 1)
    data[ends[:, None] + np.arange(-23, 1)] = x
    return data, ends, y


def detect(data):
    if (
        data.ndim != 1
        or not np.isfinite(data).all()
        or np.max(abs(data), initial=0) > 1.5
    ):
        raise ValueError("invalid samples")
    first = None
    ends = []
    missed = []
    for i in np.flatnonzero(data >= 0.35):
        if first is None:
            first = i
        elif i - first > 15:
            missed.append(first)
            first = i
        elif i - first >= 2:
            ends.append(i)
            first = None
    if first is not None:
        missed.append(first)
    ends = np.array(ends, dtype=int)
    windows = np.pad(data, (23, 0))[ends[:, None] + np.arange(24)]
    return windows, ends, missed


def kernel(name):
    lo, hi, _ = OPTIONS[name]
    return np.exp(-np.arange(23, -1, -1)[:, None] / np.geomspace(lo, hi, 16))


def state(x, k, fast):
    if fast:
        return x @ k
    v = np.zeros((len(x), 16))
    for a in x.T:
        v = v * k[-2] + a[:, None]
    return v


def prepare():
    data, ends, y = generate(501, 1024)
    x, found, missed = detect(data)
    if missed or not np.array_equal(found, ends):
        raise ValueError("train detection")
    val, expected, truth = generate(502, 512)
    models = {}
    score = {}
    candidates = []
    for name in OPTIONS:
        k = kernel(name)
        w = fit(state(x, k, False), y)
        models[name] = (k, w, OPTIONS[name][2])
        result = infer(val, models[name], np.ones((2, 16, 4)), False)
        metrics = grade(result, expected, truth)
        score[name] = metrics
        if metrics["wrong"] <= 0.01 * len(truth) and metrics["held"] <= 0.15 * len(
            truth
        ):
            candidates.append((metrics["wrong"], metrics["held"], name))
    return models, score, min(candidates)[2] if candidates else None


def infer(data, model, drift, fast):
    x, ends, missed = detect(data)
    cut = tick()
    t = None
    if model is None:
        first = direct(x)
    else:
        k, w, limit = model
        t = arrivals(state(x, k, fast), w, drift)
        first = decide(t, limit)
    final = first.copy()
    held = first < 0
    if held.any():
        final[held] = direct(x[held])
    return ends, missed, first, final, t, cut


def grade(result, ends, y):
    found, missed, first, final, _, _ = result
    if missed or not np.array_equal(found, ends):
        raise ValueError(
            dict(
                missing=len(set(ends) - set(found)),
                extra=len(set(found) - set(ends)),
                orphan=len(missed),
            )
        )
    return dict(
        wrong=int(((first >= 0) & (first != y)).sum()),
        held=int((first < 0).sum()),
        final_wrong=int((final != y).sum()),
    )


def trial(seed, models, choice, measure):
    data, ends, y = generate(seed, 512)
    drift = np.random.default_rng(seed + 1000).uniform(0.98, 1.02, (2, 16, 4))
    jobs = {**models, "direct": None, "fast": models[choice]}
    runs = {m: infer(data, v, drift, m == "fast") for m, v in jobs.items()}
    if measure:
        times = {m: [] for m in jobs}
        rng = np.random.default_rng(seed + 2000)
        for _ in range(15):
            for m in rng.permutation(list(jobs)):
                model = jobs[m]
                start = tick()
                r = infer(data, model, drift, m == "fast")
                end = tick()
                times[m].append([int(r[-1] - start), int(end - start)])
                if not np.array_equal(r[3], runs[m][3]):
                    raise ValueError("unstable")
    else:
        times = None
    slow, quick = runs[choice], runs["fast"]
    np.testing.assert_allclose(slow[4], quick[4], atol=1e-9, rtol=0)
    for i in (2, 3):
        np.testing.assert_array_equal(slow[i], quick[i])
    return (
        dict(
            ends=ends.tolist(),
            truth=y.tolist(),
            methods={
                m: dict(**grade(r, ends, y), first=r[2].tolist(), final=r[3].tolist())
                for m, r in runs.items()
            },
        ),
        times,
    )


def summarize(rows, times, choice):
    result = {}
    for m in [*OPTIONS, "fast", "direct"]:
        totals = {
            k: sum(row["methods"][m][k] for row in rows)
            for k in ("wrong", "held", "final_wrong")
        }
        for t in times:
            if len(t[m]) != 15 or not all(0 < a <= b for a, b in t[m]):
                raise ValueError("time")
        totals["ns"] = [median(b for a, b in t[m]) for t in times]
        totals["detect_ns"] = [median(a for a, b in t[m]) for t in times]
        result[m] = totals
    faster = lambda other: all(
        a < b for a, b in zip(result["fast"]["ns"], result[other]["ns"])
    )
    return dict(
        results=result,
        faster_sim=faster(choice or "AB"),
        beats_direct=bool(
            choice
            and faster("direct")
            and all(
                result["fast"][k] <= result["direct"][k]
                for k in ("wrong", "held", "final_wrong")
            )
        ),
    )


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--replay", type=Path)
    args = parser.parse_args()
    models, validation, choice = prepare()
    rows, times = map(
        list,
        zip(*(trial(seed, models, choice or "AB", bool(args.out)) for seed in SEEDS)),
    )
    if args.replay:
        saved = json.loads((args.replay / "run.json").read_text())
        times = saved["times"]
    record = dict(
        seeds=list(SEEDS),
        validation=validation,
        choice=choice,
        rows=rows,
        times=times,
        summary=summarize(rows, times, choice),
    )
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        meta = dict(
            sha=subprocess.check_output(
                ["git", "rev-parse", "HEAD"], text=True
            ).strip(),
            python=platform.python_version(),
            numpy=np.__version__,
            cpu=platform.processor(),
            threads=1,
        )
        (args.out / "manifest.json").write_text(json.dumps(meta, indent=2) + "\n")
        (args.out / "run.json").write_text(json.dumps(record) + "\n")
    elif record != saved:
        raise ValueError("replay mismatch")
    print(validation, choice, record["summary"])


if __name__ == "__main__":
    main()
