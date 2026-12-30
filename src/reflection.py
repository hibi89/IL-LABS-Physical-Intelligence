import json, argparse, subprocess, statistics
from pathlib import Path
import numpy as np
from .echo import fit, inverse
from .wide import benchmark, make, check
from .sweep import model, run


def sensor(seed, x, noise):
    k = (seed - 1) % 5
    d = [3, 4, 5, 11, 13][k]
    a = 0.4 + 0.05 * k
    gain = 1.09 - 0.045 * k
    b = 0.12 + 0.03 * k
    u = x.copy()
    u[..., d:] += a * x[..., :-d]
    z = gain * u / (1 + b * np.abs(u))
    return np.rint(
        (z + np.random.default_rng(noise).normal(0, 0.003, x.shape)) * 4096
    ).astype("<i2")


def probes(seed):
    x = np.zeros((32, 16))
    x[:, 0] = np.tile([0.5, 1.0], 16)
    return sensor(seed, x, seed + 21000)


def samples(seed, single):
    x, y = make(seed, single)
    if single:
        x = x.reshape(-1, 48)[::4].ravel()
        y = y[::4]
    return sensor(seed, x / 4096, seed + 22000 + int(single)), y


def score(rows, y, single):
    ids = [r["start"] // 48 for r in rows]
    errors = []
    holds = []
    cpu = []
    decisions = []
    for i, r in zip(ids, rows):
        v = r["final"]
        if v < 0:
            holds.append(i)
        elif single or v != y[i]:
            errors.append(i)
        if r["cpu"]:
            cpu.append(i)
        decisions.append(
            [r["start"], r["end"], v, r.get("race"), r.get("pair"), r["reason"]]
        )
    return dict(
        missing=len(y) - len(set(ids)),
        extra=len(ids) - len(set(ids)),
        cross=sum(i != r["end"] // 48 for i, r in zip(ids, rows)),
        wrong=errors,
        review=holds,
        cpu=cpu,
        decisions=decisions,
    )


def study():
    w = model()
    costs = {}
    report = []
    for seed in range(2001, 2006):
        p = probes(seed)
        c = benchmark(lambda: fit(p), costs, str(seed))
        for single in (False, True):
            raw, y = samples(seed, single)
            raw = raw.tolist()
            for m in ["00", "10", "01", "11", "cpu00", "cpu11"]:

                def execute():
                    x = inverse(raw, c, m[-2:])[0] if m[-2:] != "00" else raw
                    return run(x, w, "cpuA0" if m.startswith("cpu") else "11")

                key = f"{seed}-{int(single)}-{m}"
                rows = benchmark(execute, costs, key)
                report.append(
                    dict(
                        seed=seed,
                        single=single,
                        mode=m,
                        coeff=c,
                        **score(rows, y, single),
                    )
                )
    return report, costs


def show(report, costs):
    for single in (False, True):
        for m in sorted({r["mode"] for r in report}):
            rows = [r for r in report if r["single"] == single and r["mode"] == m]
            print(
                single,
                m,
                [
                    sum(len(r[k]) if isinstance(r[k], list) else r[k] for r in rows)
                    for k in "missing extra cross wrong review cpu".split()
                ],
                max(len(r["review"]) for r in rows),
                round(
                    statistics.median(
                        statistics.median(costs[f'{r["seed"]}-{int(single)}-{m}'])
                        for r in rows
                    )
                    / 1e6,
                    3,
                ),
            )


def save(path, report, costs):
    path.mkdir(parents=True, exist_ok=False)
    for k, obj in [
        ("run", report),
        ("timing", costs),
        (
            "manifest",
            dict(
                source=subprocess.check_output(
                    ["git", "rev-parse", "HEAD"], text=True
                ).strip(),
                numpy=np.__version__,
            ),
        ),
    ]:
        (path / (k + ".json")).write_text(json.dumps(obj) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    args = p.parse_args()
    report, costs = study()
    show(report, costs)
    if args.out:
        save(args.out, report, costs)
    else:
        check(report == json.loads((args.replay / "run.json").read_text()))
