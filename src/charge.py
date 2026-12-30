"""Continuous charge injection and parallel leaky threshold race. PD-10."""

import argparse, json, subprocess
from pathlib import Path
import numpy as np
from .pulse import make, groups, hardware, K
from .adapt import program
from .device import fit


def sample(x, ends, tau):
    if (
        np.any(np.diff(ends) <= 0)
        or np.any(ends < 0)
        or np.any(ends >= len(x))
        or np.any(tau <= 0)
    ):
        raise ValueError("sampling")
    state = np.zeros(len(tau))
    decay = np.exp(-1 / tau)
    result = np.empty((len(ends), len(tau)))
    prev = 0
    for j, end in enumerate(ends):
        for value in x[prev : end + 1]:
            state *= decay
            state += value
        result[j] = state
        prev = end + 1
    return result


def race(i, c, leak):
    # pF / microampere at 1 V gives microseconds
    valid = np.isfinite(i) & (i >= 1) & (i <= 9)
    safe = np.where(valid, i, 1.0)
    t = -5 * c * np.log1p(-0.2 / safe) if leak else c / safe
    return np.where(valid, np.rint(t * 4) / 4, np.inf)


def classify(v, model, c, trim, leak):
    w, g = model
    net = np.maximum(w[:-1], 0) * g[0] - np.maximum(-w[:-1], 0) * g[1]
    i = (v @ net + 4 + w[-1]) * trim
    t = race(i, c, leak)
    good = np.isfinite(t).all(1)
    top = np.sort(t[good], axis=1)
    result = np.full(len(v), -1)
    result[good] = np.where(top[:, 1] - top[:, 0] > 2.267, t[good].argmin(1), -1)
    return result


def trial(seed):
    rng = np.random.default_rng(seed + 6000)
    tau = np.geomspace(1, 12, 16) * rng.uniform(0.95, 1.05, 16)
    c = 400 * rng.uniform(0.95, 1.05, 4)
    trim = c / 400 * rng.uniform(0.995, 1.005, 4)
    base = hardware(seed)
    gain = base[1]
    readings = gain + np.random.default_rng(seed + 2000).normal(0, 0.005, gain.shape)
    features = []
    labels = []
    for train in [1451, 1452]:
        x, y, _, _ = make(train, False)
        ends = np.array([r[1] for r in groups(x) if not r[3]])
        features.append(sample(x / 4096, ends, tau))
        labels.extend(y)
    learned = (program(fit(np.vstack(features), labels), readings), gain)
    rows = []
    for damage in [False, True]:
        x, y, kind, _ = make(seed, damage)
        records = np.array(groups(x))
        ids = records[:, 0] // 48
        if len(np.unique(ids)) != len(ids) or np.any(ids != records[:, 1] // 48):
            raise ValueError("unexpected grouping")
        mask = records[:, 3] == 0
        l, r = records[mask, :2].T
        direct = 2 * (r - l >= 8) + (x[l] > x[r])
        window = np.pad(x / 4096, (23, 0))[r[:, None] + np.arange(24)] @ K
        cont = sample(x / 4096, r, tau)
        methods = dict(
            direct=direct,
            window=classify(window, base, 400, 1, False),
            continuous=classify(cont, base, 400, 1, False),
            leaky=classify(cont, base, c, 1, True),
            trimmed=classify(cont, base, c, trim, True),
            learned=classify(cont, learned, c, trim, True),
        )
        for name, p in methods.items():
            final = np.where(p < 0, direct, p)
            wrong = int(((p >= 0) & (p != y[ids[mask]])).sum())
            cpu = int((p < 0).sum())
            rows.append(
                dict(
                    seed=seed,
                    damage=damage,
                    method=name,
                    review=int((~mask).sum()),
                    missing=np.setdiff1d(np.arange(len(y)), ids).tolist(),
                    damaged_accepted=int((kind[ids[mask]] != 0).sum()),
                    ids=ids[mask].tolist(),
                    wrong=wrong,
                    cpu=cpu,
                    final_wrong=int((final != y[ids[mask]]).sum()),
                    candidate=(
                        not wrong and cpu <= 0.15 * len(p) if not damage else None
                    ),
                    choices=p.tolist(),
                )
            )
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--replay", type=Path)
    args = parser.parse_args()
    rows = [r for s in range(1501, 1506) for r in trial(s)]
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        (args.out / "run.json").write_text(json.dumps(rows) + "\n")
        (args.out / "manifest.json").write_text(
            json.dumps(
                dict(
                    source=subprocess.check_output(
                        ["git", "rev-parse", "HEAD"], text=True
                    ).strip(),
                    numpy=np.__version__,
                )
            )
            + "\n"
        )
    elif json.loads((args.replay / "run.json").read_text()) != rows:
        raise ValueError("replay mismatch")
    for name in sorted(set(r["method"] for r in rows)):
        a = [r for r in rows if r["method"] == name and not r["damage"]]
        print(
            name,
            [
                sum(r[k] for r in a)
                for k in ["wrong", "cpu", "final_wrong", "candidate"]
            ],
            max(r["cpu"] for r in a),
        )
