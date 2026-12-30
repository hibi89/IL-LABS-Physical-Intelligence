from .stream import generate, grade, kernel
from .accelerate import run, windows
import numpy as np
import argparse, json, subprocess, platform
from pathlib import Path

K = kernel("AB")


def sample(seed, n=512):
    data, ends, y = generate(seed, n)
    if seed >= 800:
        rng = np.random.default_rng(seed + 4000)
        data[ends[:, None] + np.arange(-23, 1)] += rng.normal(0, 0.025, (n, 24))
    return data, ends, y


def stats(seed, n):
    data, ends, y = sample(seed, n)
    x, found, miss = windows(data)
    if miss or not np.array_equal(found, ends):
        raise ValueError("invalid training events")
    a = np.column_stack((x @ K, np.ones(n)))
    return a.T @ a, a.T @ np.eye(4)[y]


def update(old, extra):
    return tuple(a + b for a, b in zip(old, extra))


def weights(pair):
    a, b = pair
    return np.linalg.solve(a + np.diag([0.01] * 16 + [0.0]), b)


def program(w, readings):
    if (
        readings.shape != (2, 16, 4)
        or not np.isfinite(readings).all()
        or np.any(abs(readings - 1) > 0.2)
    ):
        raise ValueError("probe range")
    out = w.copy()
    out[:-1] = (
        np.maximum(w[:-1], 0) / readings[0] - np.maximum(-w[:-1], 0) / readings[1]
    )
    return out


def score(samples, w, drift):
    data, ends, y = samples
    _, found, orphan = windows(data)
    if orphan or not np.array_equal(ends, found):
        raise ValueError("detection mismatch")
    r = run(data, (K, w, 2), drift, "fused" if w is not None else "gap")
    return {**grade(r, ends, y), "first": r[2].tolist(), "final": r[3].tolist()}


def guard(old, new):
    return all(
        after["wrong"] <= before["wrong"]
        and after["held"] <= len(after["first"]) * 0.15
        for before, after in zip(old, new, strict=True)
    ) and bool(new)


def simulate():
    original = stats(501, 1024)
    a = weights(original)
    b = weights(update(original, stats(801, 512)))
    controls = [sample(502), sample(802)]
    rows = []
    for seed in range(901, 906):
        drift = np.random.default_rng(seed + 1000).uniform(0.95, 1.05, (2, 16, 4))
        measured = drift + np.random.default_rng(seed + 2000).normal(
            0, 0.005, drift.shape
        )
        old, new = [program(w, measured) for w in (a, b)]
        checks = [[score(c, w, drift) for c in controls] for w in (old, new)]
        use = guard(*checks)
        x = sample(seed)
        outcomes = {
            name: score(x, w, drift)
            for name, w in [
                ("base", a),
                ("A", old),
                ("B", b),
                ("AB", new),
                ("direct", None),
            ]
        }
        if outcomes["A"] != score(x, program(weights(original), measured), drift):
            raise ValueError("rollback")
        rows.append(
            dict(
                seed=seed,
                use="AB" if use else "A",
                checks=checks,
                truth=x[2].tolist(),
                methods=outcomes,
            )
        )
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    args = p.parse_args()
    rows = simulate()
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        (args.out / "rows.json").write_text(json.dumps(rows) + "\n")
        (args.out / "manifest.json").write_text(
            json.dumps(
                dict(
                    sha=subprocess.check_output(
                        ["git", "rev-parse", "HEAD"], text=True
                    ).strip(),
                    python=platform.python_version(),
                    numpy=np.__version__,
                )
            )
            + "\n"
        )
    elif rows != json.loads((args.replay / "rows.json").read_text()):
        raise ValueError("replay")
    for row in rows:
        print(
            row["seed"],
            row["use"],
            [
                (k, r["wrong"], r["held"], r["final_wrong"])
                for k, r in row["methods"].items()
            ],
        )
