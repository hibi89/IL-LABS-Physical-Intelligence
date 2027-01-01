"""PD110: one-step echo forecast; only innovations enter delay storage."""

from pathlib import Path
import argparse, json
import numpy as np
from numba import njit
from . import phase_memory as pm
from .field_queue import prepare, evaluate, accuracy, PROFILES

LENGTHS = (12, 24, 32, 40)
MODES = (0, 2, 4, 8)
CONFIG = {f"h{m}-{l}": (m, l, bool(m)) for m in MODES for l in LENGTHS}
CONFIG.update({f"raw4-{l}": (4, l, False) for l in LENGTHS})


EXTRA = {f"raw8-{l}": (8, l, False) for l in (32, 40)}
ALL = {**CONFIG, **EXTRA}


@njit
def states(x, p):
    # State before x[t]. No observation of the current sample in forecast.
    z = np.zeros(len(p), np.complex128)
    out = np.empty((len(x) + 1, 2 * len(p)))
    for i in range(len(x) + 1):
        for k in range(len(p)):
            out[i, 2 * k] = z[k].real
            out[i, 2 * k + 1] = z[k].imag
            if i < len(x):
                z[k] = p[k] * z[k] + x[i]
    return out


def bank(x, m):
    p = np.exp(-5 / 80 + 1j * np.pi * (np.arange(m) + 0.5) / max(m, 1))
    return states(x, p)


def vectors(x, at, z, l, coef):
    end = at + min(14, l // 2)
    resid = x if coef is None else x - z[:-1] @ coef
    return np.c_[z[end + 1], np.r_[np.zeros(l - 1), resid][end[:, None] + np.arange(l)]]


def dataset(seed, gaps):
    return {str(g): list(pm.stream(seed, g, truth=True)) for g in gaps}


def predictors(data):
    fitted = {}
    for m in MODES[1:]:
        gram = np.eye(2 * m) * 0.01
        rhs = np.zeros(2 * m)
        for rows in data.values():
            for _, _, _, x, _, y in rows:
                z = bank(x, m)[:-1]
                gram += z.T @ z
                rhs += z.T @ y
        fitted[m] = np.linalg.solve(gram, rhs)
    return fitted


def design(rows, tag, coefs):
    m, l, sub = ALL[tag]
    return np.vstack(
        [
            vectors(x, at, bank(x, m), l, coefs[m] if sub else None)
            for _, at, _, x, _, _ in rows
        ]
    )


def fit(reader, repeat=False):
    data = dataset(13201, (120, 130, 145, 165, 180, "dense"))
    coefs = predictors(data)
    training = sum(data.values(), [])
    y = np.concatenate([r[4] for r in training])
    val = dataset(13301, (120, 125, 130, 145, 150, 165, 180, "dense"))
    refs = {gap: [reader.reference(r[2]) for r in rows] for gap, rows in val.items()}
    models = {}
    ranks = []
    for tag, (m, l, sub) in (EXTRA if repeat else CONFIG).items():
        w = pm.train(design(training, tag, coefs), y)
        grid = {str(k): [] for k in (0, 0.5, 1, 2, 3, 4)}
        for gap, rows in val.items():
            z = pm.score(design(rows, tag, coefs), w)
            chunks = np.split(z, np.cumsum([len(r[1]) for r in rows])[:-1])
            for k in grid:
                raw = []
                for row, s, out in zip(rows, chunks, refs[gap]):
                    take = s >= float(k)
                    raw.append(dict(row[0], at=row[1][take], out=out[take], diff=0))
                grid[k].append(accuracy(raw))

        def rank(k):
            return (
                sum(
                    a["correct"] >= 3648 and a["wrong"] <= 38 and a["false"] <= 9
                    for a in grid[k]
                ),
                sum(a["correct"] for a in grid[k]),
                -float(k),
            )

        k = max(grid, key=rank)
        best = rank(k)
        if sub:
            ranks.append((*best[:2], -m, -l, tag))
        models[tag] = dict(
            weights=[a.tolist() for a in w],
            threshold=float(k),
            rank=list(best[:2]),
            grid=grid,
        )
        print(tag, k, best[:2], flush=True)
    if repeat:
        old = json.loads(Path("reports/pd110-v1/run.json").read_text())
        assert old["coef"] == {str(m): a.tolist() for m, a in coefs.items()}
        for key in ("h8-32", "h8-40", "h0-32", "h0-40", "raw4-40"):
            models[key] = old["models"][key]
        ranks = [("h8-32",)]
    return dict(
        selected=max(ranks)[-1],
        models=models,
        coef={str(m): a.tolist() for m, a in coefs.items()},
    )


def extra(tag, v, count, power=0.1):
    if tag not in ALL:
        return pm.extra(tag, v, count, power)
    m, l, sub = ALL[tag]
    mw = 0.10 + 0.03 + 0.05 + power * m + 0.00025 * l
    if sub:
        mw += 0.01 + (2 * m + 1) * 0.00001 / 0.005
    weights = (2 * m + l + 1) * 24 + 25 * 4
    return mw * v["ms"] + 0.09 * (m + 1) + count * (0.001 + weights * 0.00001)


def arm(reader, x):
    out = np.concatenate(
        [reader.execute(x[j : j + 256]) for j in range(0, len(x), 256)]
    )
    assert np.array_equal(out, reader.reference(x))
    return out


def tabulate(tag, rows, mask, steps):
    raw = []
    types = np.zeros((2, 4), int)
    count = 0
    for (r, at, out, ty), keep in zip(rows, mask):
        if not r["single"]:
            count += len(at)
        types[0] += np.bincount(ty, minlength=4)
        types[1] += np.bincount(ty[keep], minlength=4)
        raw.append(dict(r, at=at[keep], out=out[keep], diff=0))
    ready = list(map(prepare, raw))
    if tag in pm.LONG:
        for row in ready:
            row[1][:] += 60
    grid = {}
    for speed in ("base", "slow"):
        for wait, k in ((520, 4), (300, 3), (0, 1)):
            v = evaluate(ready, PROFILES[speed], ("D", wait, k), steps, 24.2)
            v["extra"] = round(extra(tag, v, count), 6)
            grid[f"{speed}/{wait}"] = v
    return dict(a=accuracy(raw), grid=grid, candidates=count, types=types.tolist())


def confirm(reader, trained):
    previous = json.loads(Path("reports/pd105-v1/run.json").read_text())["safe"]
    assert reader.meta == previous["arm"]
    steps = np.array([max(v) for v in previous["counts"]])
    coefs = {int(k): np.array(w) for k, w in trained["coef"].items()}
    models = trained["models"].copy()
    for number in (108, 109):
        old = json.loads(Path(f"reports/pd{number}-v1/run.json").read_text())["models"]
        for tag in ("delay", "delay64", "iq24", "iq32"):
            if tag in old:
                models[tag] = old[tag]
    weights = {
        tag: ([np.array(q) for q in v["weights"]], v["threshold"])
        for tag, v in models.items()
    }
    panels = {}
    errors = {}
    for seed in ((13601,) if "raw8-32" in models else (13401, 13501)):
        panel = {tag: {} for tag in [*models, "short"]}
        for gap in pm.GAPS:
            rows = []
            votes = {tag: [] for tag in models}
            err = np.zeros(5)
            for r, at, x, s, ty, target in pm.stream(seed, gap, truth=True):
                rows.append((r, at, arm(reader, x), ty))
                banks = {m: bank(s, m) for m in MODES}
                err[0] += len(s)
                err[1] += target @ target
                for j, m in enumerate(MODES[1:]):
                    diff = target - banks[m][:-1] @ coefs[m]
                    err[j + 2] += diff @ diff
                for tag, (w, c) in weights.items():
                    if tag in ALL:
                        m, l, sub = ALL[tag]
                        xx = vectors(s, at, banks[m], l, coefs[m] if sub else None)
                    else:
                        xx = pm.features(s, at, tag)
                    votes[tag].append(pm.score(xx, w) >= c)
            errors[f"{seed}/{gap}"] = err.tolist()
            for tag in models:
                panel[tag][str(gap)] = tabulate(tag, rows, votes[tag], steps)
            panel["short"][str(gap)] = pm.check(reader, steps, seed, gap, "short")
            print(seed, gap, flush=True)
        panels[str(seed)] = panel
    return dict(panels=panels, errors=errors, **trained)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("elf", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    p.add_argument("--repeat", action="store_true")
    a = p.parse_args()
    reader = pm.Reader(a.elf, 2)
    trained = fit(reader, a.repeat)
    print("selected", trained["selected"], flush=True)
    result = confirm(reader, trained)
    if a.out:
        pm.ft.save(a.out, result, {})
    else:
        assert result == json.loads((a.replay / "run.json").read_text())
