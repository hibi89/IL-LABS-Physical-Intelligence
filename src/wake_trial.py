"""Freeze on validation before opening the two PD98 test panels."""

import argparse, ctypes as ct, json, hashlib
from statistics import median
from pathlib import Path
from time import perf_counter_ns as clock
import numpy as np
from .wake_model import train, events, confidence, cpu, scores, batches, account, ft
from .shared_trial import hybrid, energy
from .competition import grade


def libs(folder):
    p = ct.c_void_p
    lib = ct.CDLL(str((folder / "pd98.dll").resolve()))
    lib.repeat_read.argtypes = [p, p] + [ct.c_int] * 3
    for f in [lib.read12, lib.read32]:
        f.argtypes = [p, p, ct.c_int, ct.c_double, p]
        f.restype = None
    old = ct.CDLL(str((folder / "pd92.dll").resolve()))
    assert old.weight_count() == 901
    old.classify.argtypes = [p, ct.c_int, p, p, p]
    station = ct.CDLL(str((folder / "pd90.dll").resolve()))
    station.bench.argtypes = [ct.c_int] * 3 + [p] * 6
    return lib, old, station


def benchmark(lib, x, w):
    assert len(x) >= 476
    times = []
    for j in range(1, 27):
        args = (
            x.ctypes.data,
            w.ctypes.data,
            (len(w) - 5) // 28,
            j,
            max(128, 1800 // j),
        )
        ref = lib.repeat_read(*args)
        samples = []
        for _ in range(9):
            start = clock()
            v = lib.repeat_read(*args)
            samples.append((clock() - start) / args[-1])
            assert v == ref
        times.append(round(median(samples), 3))
    return [0] + times


def panel(start, models, weights, devices):
    lib, old, station = devices
    rows = []
    legacy = {}
    times = {}
    for seed in range(start, start + 5):
        for case in ft.CASES:
            for single in (False, True):
                at, x, z, y, c, measure, p = events(seed, case, single, models)
                if start != 10101:
                    for name, d, t in hybrid(
                        old, station, weights["old"], c, p, measure, y, single
                    ):
                        key = f"{seed}/{case}/{int(single)}/{name}"
                        legacy[key] = dict(**d, n=len(c), warm=0, startup=8 * p)
                        times[key] = t
                b = at // 48
                counts = np.bincount(b, minlength=len(y))
                rows.append((at, x, z, y[b], counts[b] == 1, single, case))
    joined = np.vstack([v[1] for v in rows])
    pred = {}
    benches = {}
    for name, w in weights.items():
        s = scores(joined / 4096.0, w)
        benches[name] = benchmark(lib, joined, w)
        for m in (0, 0.1, 0.2, 0.3, 0.4):
            result = cpu(s, m)
            out = np.empty_like(result)
            (lib.read12 if name == "small" else lib.read32)(
                joined.ctypes.data, w.ctypes.data, len(joined), m, out.ctypes.data
            )
            assert np.array_equal(result, out)
            pred[name, m] = out
    y = np.concatenate([a[3] for a in rows])
    unique = np.concatenate([a[4] for a in rows])
    single = np.concatenate([np.full(len(a[0]), a[5]) for a in rows])
    valid = ~single
    cases = np.concatenate([np.full(len(a[0]), ft.CASES.index(a[6])) for a in rows])
    ph = {k: np.vstack([a[2][k] for a in rows]) for k in models}
    return rows, pred, y, unique, single, valid, cases, ph, benches, legacy, times


def schedule(rows, mask, wait, cap):
    hist = np.zeros(27, np.int64)
    delay = hist.copy()
    index = 0
    maximum = 0
    for at, _, _, _, _, single, _ in rows:
        use = mask[index : index + len(at)]
        index += len(at)
        if not single:
            a, b = batches(at[use], wait, cap)
            hist += a
            delay = np.maximum(delay, b)
            maximum = max(maximum, int(a.sum()))
    return hist, delay, maximum


def run_grid(data, keep=None):
    rows, pred, y, unique, single, valid, cases, ph, benches, legacy, times = data
    results = {}
    costs = {}
    n = int(valid.sum())
    frontwarm = 8 * (37 * 5 + 48) / 6
    conf = {}

    def branch(k, mode, gap, b, mask):
        physical = mode != "cpu"
        tag = f"{k}-{mode}-{gap}"
        if keep and not any(i.startswith(tag + "/") for i in keep):
            return
        direct = mode in ("direct", "hold")
        slots = [(0, 1)] if direct else [(0, 1), (800, 6), (3800, 26)]
        sched = {(wait, cap): schedule(rows, mask, wait, cap) for wait, cap in slots}
        options = [("none", 0)] if direct else pred.keys()
        for model, m in options:
            base = tag + f"/{model}-{m}/"
            if keep and not any(i.startswith(base) for i in keep):
                continue
            ans = b if direct else np.where(mask, pred[model, m], b)
            good = valid & unique & (ans == y) & (ans < 4)
            wrong = valid & (ans != y) & (ans < 4)
            false = single & (ans < 4)
            totals = dict(
                good=int(good.sum()),
                wrong=int(wrong.sum()),
                false=int(false.sum()),
                held=int(((ans == 4) & valid).sum()),
                single_used=int((mask & single).sum()),
            )
            if keep:
                totals.update(
                    digest=hashlib.sha256(ans.tobytes() + mask.tobytes()).hexdigest(),
                    bycase=[
                        [
                            int((q & (cases == j)).sum())
                            for q in (good, wrong, false, mask & valid)
                        ]
                        for j in range(6)
                    ],
                )
            for (wait, cap), (hist, delay, peak) in sched.items():
                for buf in (
                    ["none"] if direct else ["A", "D"] if physical else ["A", "D", "E"]
                ):
                    label = base + buf + "-" + str(wait)
                    if keep and label not in keep:
                        continue

                    ns = np.arange(27) * (60 if model == "small" else 120) + 20

                    # Fractional counts must be averaged only after summing streams.
                    def summary(speed, p=1, wake=100, scale=1, hold=1):
                        a = account(
                            24576 * 30,
                            frontwarm * 30,
                            n,
                            k,
                            mode == "abs",
                            buf,
                            cap,
                            hist,
                            delay,
                            speed,
                            p,
                            wake,
                            scale,
                            hold,
                        )
                        a["energy"] += 0.003 * 29
                        if not direct:
                            a["weights"] = (
                                (341 if model == "small" else 901)
                                * 8
                                * 0.000005
                                * (24576 + frontwarm)
                                * 5
                                * 30
                                / 1000
                            )
                            a["energy"] += a["weights"]
                        for key in a:
                            if key not in ("fifo", "latency", "calls", "used", "adc"):
                                a[key] = round(a[key] / 30, 6)
                        return a

                    a = summary(ns)
                    results[label] = dict(
                        **totals,
                        calls=a["calls"],
                        used=a["used"],
                        energy=a["energy"],
                        latency=float(a["latency"]),
                        peak=peak,
                    )
                    if keep:
                        ns = np.asarray(benches.get(model, [0] * 27))
                        costs[label] = dict(
                            **summary(ns),
                            sensitivity=[
                                summary(ns, *par)["energy"]
                                for par in [
                                    (1, 0),
                                    (1, 10),
                                    (1, 1000),
                                    (0.1, 100),
                                    (10, 100),
                                    (1, 100, 0.1),
                                    (1, 100, 10),
                                    (1, 100, 1, 5),
                                ]
                            ],
                            hist=hist.tolist(),
                        )

    ones = np.ones(len(y), bool)
    branch(0, "cpu", 0, np.zeros(len(y), np.uint8), ones)
    for k, s in ph.items():
        for absolute in (False, True):
            b, g = confidence(s, absolute)
            if not absolute:
                branch(k, "direct", 0, b, ~ones)
            mode = "abs" if absolute else "real"
            bins = np.digitize(
                g, [0, 0.02, 0.04, 0.06, 0.08, 0.10, 0.12, 0.15, 0.20, 0.30]
            )
            conf[str(k) + mode] = [
                [
                    int(np.sum((bins == j) & v))
                    for v in (
                        valid,
                        valid & (b == y),
                        valid & (b < 4) & (b != y),
                        single,
                        single & (b < 4),
                    )
                ]
                for j in range(11)
            ]
            for gap in (0.02, 0.04, 0.06, 0.08, 0.10, 0.12, 0.15, 0.20, 0.30):
                if not absolute:
                    branch(
                        k, "hold", gap, np.where(g < gap, 4, b).astype(np.uint8), ~ones
                    )
                branch(k, mode, gap, b, g < gap)
    return results, costs, conf


def select(grid):
    safe = [
        k
        for k, v in grid.items()
        if v["good"] >= 14592 and v["wrong"] <= 153 and v["false"] <= 38
    ]

    def cheap(k):
        return grid[k]["energy"], -grid[k]["good"], k

    def best(items, key=cheap):
        return min(items, key=key) if items else None

    fast = [k for k in safe if grid[k]["latency"] <= 1000]
    mix = [k for k in fast if not k.startswith("0-")]
    return dict(
        low=best(fast),
        high=best(fast, lambda k: (-grid[k]["good"], cheap(k))),
        few=best(fast, lambda k: (grid[k]["calls"], grid[k]["used"], cheap(k))),
        cpu=best([k for k in fast if k.startswith("0-")]),
        strict=best(
            [k for k in fast if grid[k]["wrong"] <= 76 and grid[k]["false"] <= 19]
        ),
        mix=best(mix),
        envelope=best([k for k in mix if "-abs-" in k]),
        slow=best(safe),
        single=best([k for k in fast if k.endswith("-0")]),
        digital=best([k for k in mix if "/D-" in k]),
    )


def study(folder):
    devices = libs(folder)
    old = json.loads(Path("reports/pd94-v1/run.json").read_text())["models"]
    models = {k: np.asarray(old["gate" + str(k)]) for k in (14, 20)}
    weights = {
        "old": np.asarray(
            json.loads(Path("reports/pd92-v1/run.json").read_text())["weights"]
        )
    }
    start = clock()
    a, b = [], []
    for i in range(30):
        for single in (False, True):
            at, x, _, y, *_ = events(
                8101 + i, ft.CASES[i % 6], single, {14: models[14]}
            )
            a.append(x)
            b.extend([4] * len(at) if single else y[at // 48])
    t = {"data": clock() - start}
    for name, k in [("small", 12), ("large", 32)]:
        start = clock()
        weights[name] = train(np.vstack(a) / 4096.0, np.eye(5)[b], k)
        t[name] = clock() - start
    print("trained", flush=True)
    val = panel(10101, models, weights, devices)
    grid, _, conf = run_grid(val)
    chosen = select(grid)
    print(chosen, flush=True)
    r = dict(
        weights={k: v.tolist() for k, v in weights.items()},
        validation=grid,
        selected=chosen,
        conf=conf,
    )
    keep = set(v for v in chosen.values() if v)
    keep.update(
        [
            "14-direct-0/none-0/none-0",
            "20-direct-0/none-0/none-0",
            "0-cpu-0/old-0/E-800",
            "0-cpu-0/small-0/E-800",
            "0-cpu-0/large-0/E-800",
        ]
    )
    keep.update(k for k in grid if "-hold-" in k)
    for k in list(keep):
        if "direct" in k or "hold" in k:
            continue
        prefix = k.rsplit("/", 1)[0]
        for buf in ("A", "D", "E"):
            for wait in (0, 800, 3800):
                keep.add(prefix + "/" + buf + "-" + str(wait))
    for seed in (10201, 10301):
        test = panel(seed, models, weights, devices)
        result, costs, conf = run_grid(test, keep)
        r[str(seed)] = dict(results=result, confidence=conf, legacy=test[-2])
        t[str(seed)] = dict(costs=costs, ns=test[-3], legacy=test[-1])
        print(seed, flush=True)
    return r, t


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = p.parse_args()
    r, t = study(a.folder)
    if a.out:
        ft.save(a.out, r, t)
    else:
        assert r == json.loads((a.replay / "run.json").read_text())
