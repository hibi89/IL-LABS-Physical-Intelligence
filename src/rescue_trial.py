"""PD99: dispatch only requested windows, including selective second reads."""

import argparse, ctypes as ct, json, hashlib
from pathlib import Path
from time import perf_counter_ns as clock
from statistics import median
import numpy as np
from .wake_model import events, ft, confidence, account, scores, cpu


def groups(at):
    sizes = []
    for j in at:
        if not sizes or sizes[-1] == 6 or j - first > 160:
            first = j
            sizes.append(1)
        else:
            sizes[-1] += 1
    return sizes


def route(z, name):
    if name == "cpu":
        return np.zeros(len(z[14]), np.uint8), np.ones(len(z[14]), bool)
    b, g = confidence(z[14 if name == "abs14" else 20], name == "abs14")
    threshold = (
        0.08
        if name == "abs14"
        else np.where((name == "split20") & (b == 4), 0.06, 0.15)
    )
    return b, g < threshold


def evaluate(start, models, w, lib):
    raw = []
    rng = np.random.default_rng(99000 + start)
    for seed in range(start, start + 5):
        for case in ft.CASES:
            for single in (False, True):
                at, x, z, y, c, _, _ = events(seed, case, single, models)
                idx = at // 48
                uniq = np.bincount(idx)[idx] == 1
                noisy = c[at[:, None] + np.arange(-2, 20)] + rng.normal(
                    0, 0.005, x.shape
                )
                noise = np.clip(np.rint(noisy * 4096), -8192, 8192).astype("<i2")
                raw.append((at, x, z, y[idx], single, uniq, noise))
    single = np.concatenate([np.full(len(a), s) for a, _, _, _, s, _, _ in raw])
    valid = ~single
    truth = np.concatenate([a[3] for a in raw])
    uniq = np.concatenate([a[5] for a in raw])
    n = int(valid.sum())
    report, timing = {}, {}
    for policy in ("cpu", "abs14", "real20", "split20"):
        decisions = [route(a[2], policy) for a in raw]
        physical = np.concatenate([a[0] for a in decisions])
        mask = np.concatenate([a[1] for a in decisions])
        sizes = [
            np.array(
                [
                    j
                    for row, (_, use) in zip(raw, decisions)
                    if row[4] == s
                    for j in groups(row[0][use])
                ],
                np.int32,
            )
            for s in (False, True)
        ]
        hist = np.bincount(sizes[0], minlength=27)
        k = {"cpu": 0, "abs14": 14, "real20": 20, "split20": 20}[policy]
        for channel in (1, 6):
            x = np.vstack([a[channel] for a in raw])
            packed = [x[mask & b] for b in (valid, single)]
            small, large = [scores(x.astype(float) / 4096, v.astype(float)) for v in w]
            b, d = confidence(small)
            for m, title in enumerate(("small", "large", "guard", "two25", "two50")):
                key = policy + "/" + title + ("/noise" if channel == 6 else "")
                ans = physical.copy()
                again = 0
                for j, eligible in enumerate((valid, single)):
                    windows = packed[j]
                    out = np.empty(len(windows), np.uint8)
                    assert sizes[j].sum() == len(out)
                    args = (
                        windows.ctypes.data,
                        w[0].ctypes.data,
                        w[1].ctypes.data,
                        m,
                        out.ctypes.data,
                        sizes[j].ctypes.data,
                        len(sizes[j]),
                    )
                    count = lib.dispatch(*args)
                    if j == 0:
                        again = count
                        ticks = []
                        for _ in range(11):
                            tic = clock()
                            rc = lib.dispatch(*args)
                            ticks.append(clock() - tic)
                            assert rc == count
                        duration = median(ticks)
                    ans[mask & eligible] = out
                fallback = (d < (0.25 if m == 3 else 0.5)) | (small.max(1) < 0.4225)
                if m == 0:
                    ref = cpu(small, 0.1)
                elif m < 3:
                    ref = cpu(large, 0 if m == 1 else 0.1)
                else:
                    ref = np.where(fallback, cpu(large, 0.1), b)
                dif = int(np.sum((ref != ans) & mask))
                good = int((valid & uniq & (truth == ans) & (ans < 4)).sum())
                wrong = int((valid & (truth != ans) & (ans < 4)).sum())
                false = int((single & (ans < 4)).sum())
                used = int((valid & mask).sum())
                assert 0 <= again <= used
                work = (
                    used * (120 if m in (1, 2) else 60)
                    + 120 * again
                    + 20 * len(sizes[0])
                )
                warm = 8 * (37 * 5 + 48) * 5
                storage = (341 if m == 0 else 901 if m < 3 else 1242) * 4

                def bill(ns, p=1, wake=100, scale=1, hold=1):
                    a = account(
                        30 * 24576,
                        warm,
                        n,
                        k,
                        policy == "abs14",
                        "E" if not k else "A",
                        6,
                        hist,
                        np.full(27, 800),
                        np.zeros(27),
                        p,
                        wake,
                        scale,
                        hold,
                    )
                    a["weights"] = storage * 5e-6 * (24576 * 30 + warm) * 5 / 1000
                    a["cpu"] = ns / 1000
                    a["energy"] += a["weights"] + a["cpu"] * p + 0.003 * 29
                    a["latency"] += (20 + 6 * 180) / 1000
                    return {
                        k: (
                            round(v / 30, 6)
                            if k not in ("adc", "calls", "fifo", "used", "latency")
                            else v
                        )
                        for k, v in a.items()
                    }

                report[key] = dict(
                    good=good,
                    wrong=wrong,
                    false=false,
                    held=int(np.sum(valid & (ans == 4))),
                    again=again,
                    single_used=int((single & mask).sum()),
                    single_calls=len(sizes[1]),
                    diff=dif,
                    digest=hashlib.sha256(ans.tobytes()).hexdigest(),
                    **bill(work)
                )
                timing[key] = dict(
                    **bill(duration),
                    sensitivity=[
                        bill(duration, *a)["energy"]
                        for a in [
                            (1, 0),
                            (1, 10),
                            (1, 1000),
                            (0.1, 100),
                            (10, 100),
                            (1, 100, 0.1),
                            (1, 100, 10),
                            (1, 100, 1, 5),
                        ]
                    ]
                )
    return report, timing


def choose(r):
    valid = [
        k
        for k, v in r.items()
        if not k.endswith("/noise")
        and v["good"] >= 14592
        and v["wrong"] <= 153
        and v["false"] <= 38
    ]
    mix = [k for k in valid if not k.startswith("cpu/")]
    cheap = lambda k: (r[k]["energy"], -r[k]["good"], k)

    def pick(items, fn=cheap):
        return min(items, key=fn) if items else None

    return dict(
        low=pick(valid),
        mix=pick(mix),
        few=pick(mix, lambda k: (r[k]["calls"], cheap(k))),
        high=pick(valid, lambda k: (-r[k]["good"], cheap(k))),
        strict=pick([k for k in valid if r[k]["wrong"] <= 76 and r[k]["false"] <= 19]),
    )


def run(path, confirm=False):
    lib = ct.CDLL(str(path.resolve()))
    p = ct.c_void_p
    lib.dispatch.argtypes = [p, p, p, ct.c_int, p, p, ct.c_int]
    src = json.loads(Path("reports/pd94-v1/run.json").read_text())["models"]
    models = {k: np.asarray(src["gate" + str(k)]) for k in (14, 20)}
    weights = json.loads(Path("reports/pd98-v1/run.json").read_text())["weights"]
    w = [np.asarray(weights[k], np.float32) for k in ("small", "large")]
    r, t = {}, {}
    for seed in ((10701, 10801) if confirm else (10401, 10501, 10601)):
        r[str(seed)], t[str(seed)] = evaluate(seed, models, w, lib)
        if seed == 10401:
            r["selected"] = choose(r[str(seed)])
            print(r["selected"], flush=True)
        print(seed, flush=True)
    return r, t


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--confirm", action="store_true")
    p.add_argument("dll", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = p.parse_args()
    r, t = run(a.dll, a.confirm)
    if a.out:
        ft.save(a.out, r, t)
    else:
        assert r == json.loads((a.replay / "run.json").read_text())
