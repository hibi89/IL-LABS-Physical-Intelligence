"""PD108 continuous fading-memory peak sorter. Time unit is 5 us."""

import argparse, json
from pathlib import Path
import numpy as np
from numba import njit
from .field_input import generate, ft
from .ringdown import front
from .field_arm import Reader
from .field_queue import accuracy, evaluate, prepare, PROFILES

MODES = {"iq12": 12, "iq24": 24, "mag": 24, "delay": 0}
WIDTH = {"iq12": 24, "iq24": 48, "mag": 24, "delay": 48}
GAPS = [*range(120, 181, 5), "dense"]


@njit
def sample_bank(x, p, at):
    state = np.zeros(len(p), np.complex128)
    out = np.empty((len(at), len(p)), np.complex128)
    pos = 0
    for i, u in enumerate(x):
        for k in range(len(p)):
            state[k] = state[k] * p[k] + u
        if pos < len(at) and i == at[pos] + 14:
            out[pos] = state
            pos += 1
    assert pos == len(at)
    return out


LONG = {"iq32": 32, "delay64": 0}


def features(x, at, name, shift=False):
    if name in LONG:
        buf = np.r_[x, np.zeros(12)]
        if name == "delay64":
            return np.r_[np.zeros(32), buf][at[:, None] + np.arange(64)]
        p = np.exp(-5 / 110 + 1j * np.pi * (np.arange(32) + 0.5) / 32)
        z = sample_bank(buf, p, at + 17)
        return np.c_[z.real, z.imag]
    m = MODES[name]
    if not m:
        return np.r_[np.zeros(47), x][at[:, None] + 14 + np.arange(48)]
    p = np.exp(-5 / 80 + 1j * np.pi * (np.arange(m) + 0.5) / m * (1.01 if shift else 1))
    z = sample_bank(x, p, at)
    return abs(z) if name == "mag" else np.c_[z.real, z.imag]


def targets(t, dt, single, a, b, lag, at, n):
    # Diagnostics only. The physical filters never see the event schedule.
    labels = np.full(n, 3)
    second = t + dt if not single else np.array([], int)
    impulses = np.r_[t, second]
    for d in [lag, 8]:
        centers = impulses + d
        mix = (centers >= a) & (centers < b)
        for delta in (-1, 0, 1):
            j = centers[mix if d == 8 else ~mix] + delta
            labels[j[j < n]] = 2
    for delta in (-1, 0, 1):
        labels[second + delta] = 1
        labels[t + delta] = 0
    return labels[at]


def stream(start, gap, hold=1, shift=False, truth=False):
    for seed in range(start, start + 5):
        for case in ft.CASES:
            for single in (False, True):
                data = generate(
                    seed,
                    gap,
                    case,
                    single,
                    hold=hold,
                    frontend=(front, "shift" if shift else "ring", True),
                    details="echo" if truth else True,
                )
                t, y, at, x, n, warm, clip, clean, dt, a, b, *target = data
                ty = targets(
                    t, dt, single, a, b, [3, 4, 5, 11, 13][(seed - 1) % 5], at, n
                )
                yield dict(
                    times=t, y=y, n=n, warm=warm, clip=clip, single=single
                ), at, x, clean, ty, *target


def train(x, y, width=24):
    rng = np.random.default_rng(108)
    mean = x.mean(0)
    std = x.std(0) + 1e-8
    x = (x - mean) / std
    w = [
        rng.normal(0, np.sqrt(2 / x.shape[1]), (x.shape[1], width)),
        np.zeros(width),
        rng.normal(0, 0.2, (width, 4)),
        np.zeros(4),
    ]
    m = [0.0] * 4
    v = [0.0] * 4
    step = 0
    for _ in range(20):
        order = rng.permutation(len(x))
        for i in range(0, len(x), 256):
            j = order[i : i + 256]
            u = x[j]
            h = np.maximum(u @ w[0] + w[1], 0)
            logits = h @ w[2] + w[3]
            d = np.exp(logits - logits.max(1, keepdims=True))
            d /= d.sum(1, keepdims=True)
            d[np.arange(len(j)), y[j]] -= 1
            d /= len(j)
            dh = (d @ w[2].T) * (h > 0)
            step += 1
            for k, g in enumerate((u.T @ dh, dh.sum(0), h.T @ d, d.sum(0))):
                m[k] = 0.9 * m[k] + 0.1 * g
                v[k] = 0.999 * v[k] + 0.001 * g * g
                w[k] -= (
                    0.003
                    * (m[k] / (1 - 0.9**step))
                    / (np.sqrt(v[k] / (1 - 0.999**step)) + 1e-8)
                )
    # Fold input normalization into the front-end weights.
    w[0] /= std[:, None]
    w[1] -= mean @ w[0]
    return [a.astype("f").astype(float) for a in w]


def score(x, w):
    z = np.maximum(x @ w[0] + w[1], 0) @ w[2] + w[3]
    return z[:, 0] - z[:, 1:].max(1)


def fit(name):
    pairs = [
        (features(s, a, name), ty)
        for seed in (12601, 12606)
        for gap in (120, 130, 145, 165, 180, "dense")
        for _, a, _, s, ty in stream(seed, gap)
    ]
    return train(
        *(np.concatenate(seq) for seq in zip(*pairs)), width=48 if name in LONG else 24
    )


def choose(reader, name, w):
    grid = {str(c): [] for c in (0, 0.5, 1, 2, 3, 4)}
    for gap in (120, 135, 150, 165, 180, "dense"):
        items = [
            (r, a, reader.reference(x), score(features(s, a, name), w))
            for r, a, x, s, _ in stream(12701, gap)
        ]
        for c in grid:
            rows = [
                dict(r, at=a[z >= float(c)], out=o[z >= float(c)], diff=0)
                for r, a, o, z in items
            ]
            grid[c].append(accuracy(rows))

    def rank(c):
        return (
            sum(
                a["correct"] >= 3648 and a["wrong"] <= 38 and a["false"] <= 9
                for a in grid[c]
            ),
            sum(a["correct"] for a in grid[c]),
            -float(c),
        )

    return float(max(grid, key=rank)), grid


def extra(name, v, count, power=0.1):
    # uJ for all pair streams in the panel, 30 independent initializations.
    cost = 0.1 * v["ms"] + 0.09
    if name in ("fixed", "short"):
        return cost
    if name in LONG:
        modes = LONG[name]
        mw = 0.045 + 0.10 + modes * power + (0.016 if not modes else 0.0)
        return (
            cost
            + mw * v["ms"]
            + 0.09 * modes
            + count * (0.001 + (65 * 48 + 49 * 4) * 0.00001)
        )
    cost += 0.03 * v["ms"] + 0.001 * count
    if name == "open":
        return cost
    modes = MODES[name]
    mw = (
        0.05
        + power * modes
        + (0.005 * modes if name == "mag" else 0.0)
        + (0.012 if name == "delay" else 0.0)
    )
    weights = (WIDTH[name] + 1) * 24 + 25 * 4
    return cost + mw * v["ms"] + 0.09 * modes + count * weights * 0.00001


def check(reader, steps, seed, gap, name, model=None, shift=False):
    raw = []
    candidates = 0
    types = np.zeros((2, 4), int)
    for r, at, x, s, ty in stream(
        seed, gap, {"fixed": 30, "short": 23}.get(name, 1), shift
    ):
        keep = np.ones(len(at), bool)
        if model is not None:
            weights, c = model
            keep = score(features(s, at, name, shift), weights) >= c
        if not r["single"]:
            candidates += len(at)
        types[0] += np.bincount(ty, minlength=4)
        types[1] += np.bincount(ty[keep], minlength=4)
        x = x[keep]
        out = (
            np.concatenate(
                [reader.execute(x[i : i + 256]) for i in range(0, len(x), 256)]
            )
            if len(x)
            else np.array([], np.uint8)
        )
        raw.append(
            dict(r, at=at[keep], out=out, diff=int((out != reader.reference(x)).sum()))
        )
    rows = list(map(prepare, raw))
    if name in LONG:
        for row in rows:
            row[1][:] += 60
    grid = {}
    for speed in ("base", "slow"):
        for wait, k in [(520, 4), (300, 3), (0, 1)]:
            v = evaluate(rows, PROFILES[speed], ("D", wait, k), steps, 24.2)
            v["extra"] = round(extra(name, v, candidates), 6)
            grid[f"{speed}/{wait}"] = v
    return dict(a=accuracy(raw), types=types.tolist(), candidates=candidates, grid=grid)


def run(path, extended=False):
    reader = Reader(path, 2)
    prior = json.loads(Path("reports/pd105-v1/run.json").read_text())["safe"]
    assert reader.meta == prior["arm"]
    steps = np.array([max(q) for q in prior["counts"]])
    data = dict(models={}, panels={})
    models = {}
    if extended:
        prior_models = json.loads(Path("reports/pd108-v1/run.json").read_text())[
            "models"
        ]
        for name in ("iq24", "delay"):
            item = prior_models[name]
            models[name] = ([np.array(x) for x in item["weights"]], item["threshold"])
    for name in (LONG if extended else MODES):
        w = fit(name)
        c, grid = choose(reader, name, w)
        models[name] = (w, c)
        data["models"][name] = dict(
            threshold=c, val=grid, weights=[a.tolist() for a in w]
        )
        print(name, c, flush=True)
    for seed in ((13001, 13101) if extended else (12801, 12901)):
        panel = {}
        for tag in (
            ["short", "iq24", "delay", *LONG]
            if extended
            else ["fixed", "short", "open", *MODES, "shift"]
        ):
            name = "iq24" if tag == "shift" else tag
            panel[tag] = {
                str(g): check(
                    reader, steps, seed, g, name, models.get(name), tag == "shift"
                )
                for g in GAPS
            }
            print(
                seed,
                tag,
                sum(b["a"]["correct"] for b in panel[tag].values()),
                flush=True,
            )
        data["panels"][str(seed)] = panel
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("elf", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    p.add_argument("--extended", action="store_true")
    a = p.parse_args()
    data = run(a.elf, a.extended)
    if a.out:
        ft.save(a.out, data, {})
    else:
        assert data == json.loads((a.replay / "run.json").read_text())
