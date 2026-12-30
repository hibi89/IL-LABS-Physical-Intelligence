from .stream import generate, detect, prepare, grade, infer
from .device import direct, decide, arrivals
from time import perf_counter_ns as tick
from statistics import median
from pathlib import Path
import numpy as np
import json, argparse, subprocess, platform


def pairs(data):
    if (
        data.ndim != 1
        or not np.isfinite(data).all()
        or np.max(abs(data), initial=0) > 1.5
    ):
        raise ValueError("input")
    peaks = np.flatnonzero(data >= 0.35)
    if len(peaks) % 2:
        return None
    gap = peaks[1::2] - peaks[::2]
    if not ((gap >= 2) & (gap <= 15)).all():
        return None
    return peaks[::2], peaks[1::2]


def windows(data):
    p = pairs(data)
    if p is None:
        return detect(data)
    ends = p[1]
    return (
        np.lib.stride_tricks.sliding_window_view(np.pad(data, (23, 0)), 24)[ends],
        ends,
        [],
    )


def run(data, model, drift, m):
    if m == "serial":
        return infer(data, model, drift, False)
    if m == "gap":
        p = pairs(data)
        if p is not None:
            l, r = p
            y = 2 * (r - l >= 8).astype(int) + (data[l] > data[r])
            return r, [], y, y, None, None
    x, ends, missed = windows(data)
    if m in ("gap", "peaks"):
        y = direct(x)
        return ends, missed, y, y, None, None
    k, w, threshold = model
    if m == "fused":
        net = np.maximum(w[:-1], 0) * drift[0] - np.maximum(-w[:-1], 0) * drift[1]
        amps = 4 + w[-1] + x @ (k @ net)
        t = np.divide(
            400.0, amps, out=np.full_like(amps, np.nan), where=(amps > 0) & (amps < 10)
        )
    elif m == "matrix":
        t = arrivals(x @ k, w, drift)
    else:
        raise ValueError(m)
    y = decide(t, threshold)
    held = y < 0
    final = y.copy()
    if held.any():
        final[held] = direct(x[held])
    return ends, missed, y, final, t, None


def benchmark(model, seed, pct, saved=None):
    data, ends, y = generate(seed, 512)
    drift = np.random.default_rng(seed + (1000 if pct == 2 else 2000)).uniform(
        1 - pct / 100, 1 + pct / 100, (2, 16, 4)
    )
    names = ["serial", "matrix", "fused", "peaks", "gap"]
    results = {m: run(data, model, drift, m) for m in names}
    measured = {m: [] for m in names}
    if saved is None:
        rng = np.random.default_rng(seed + 3000)
        for _ in range(21):
            for m in rng.permutation(names):
                start = tick()
                r = run(data, model, drift, m)
                elapsed = tick() - start
                measured[m].append(elapsed)
                np.testing.assert_array_equal(r[3], results[m][3])
    else:
        measured = saved
    for m in names:
        if len(measured[m]) != 21 or min(measured[m]) <= 0:
            raise ValueError("timing")
        grade(results[m], ends, y)
    for m in ("matrix", "fused"):
        np.testing.assert_allclose(
            results[m][4], results["serial"][4], atol=1e-9, rtol=0
        )
        for i in (2, 3):
            np.testing.assert_array_equal(results[m][i], results["serial"][i])
    np.testing.assert_array_equal(results["gap"][2], results["peaks"][2])
    return dict(
        seed=seed,
        pct=pct,
        raw_ns=measured,
        median_ns={m: median(measured[m]) for m in names},
        truth=y.tolist(),
        ends=ends.tolist(),
        methods={
            m: dict(
                **grade(results[m], ends, y),
                first=results[m][2].tolist(),
                final=results[m][3].tolist()
            )
            for m in ("fused", "gap")
        },
    )


def main():
    p = argparse.ArgumentParser()
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--replay", type=Path)
    a = p.parse_args()
    model = prepare()[0]["AB"]
    saved = json.loads((a.replay / "run.json").read_text()) if a.replay else None
    rows = []
    for pct in (2, 5):
        for seed in range(701, 706):
            rows.append(
                benchmark(
                    model,
                    seed,
                    pct,
                    None if saved is None else saved[len(rows)]["raw_ns"],
                )
            )
        group = rows[-5:]
        print(
            pct,
            {
                m: median(r["median_ns"][m] for r in group)
                for m in group[0]["median_ns"]
            },
        )
        print(
            [
                (
                    r["methods"]["fused"]["wrong"],
                    r["methods"]["fused"]["held"],
                    r["methods"]["gap"]["wrong"],
                    r["median_ns"],
                )
                for r in group
            ]
        )
    if a.out:
        a.out.mkdir(parents=True, exist_ok=False)
        (a.out / "run.json").write_text(json.dumps(rows) + "\n")
        (a.out / "manifest.json").write_text(
            json.dumps(
                dict(
                    source=subprocess.check_output(
                        ["git", "rev-parse", "HEAD"], text=True
                    ).strip(),
                    python=platform.python_version(),
                    numpy=np.__version__,
                    cpu=platform.processor(),
                    threads=1,
                )
            )
            + "\n"
        )
    elif rows != saved:
        raise ValueError("replay")
    else:
        print("PASS")


if __name__ == "__main__":
    main()
