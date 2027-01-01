"""PD93 matched controls and validation-only architecture selection."""

import argparse, json, ctypes as ct
from pathlib import Path
from time import perf_counter_ns as clock
import numpy as np
from . import competition as cp
from .hidden_drive import score
from .coupled import evolve, fit, latch


def train():
    x, y = [], []
    for i in range(10):
        for single in (False, True):
            signals, labels, _, _ = cp.streams(8601 + i, cp.ft.CASES[i % 6], single)
            for v in signals.values():
                at, a = cp.taps(v)
                x.append(a[:, 2:20])
                y.extend([4] * len(at) if single else labels[at // 48])
    return np.vstack(x), np.asarray(y)


def direct(v):
    j = (
        np.flatnonzero(
            (v[2:-19] >= 0.3) & (v[2:-19] > v[1:-20]) & (v[2:-19] >= v[3:-18])
        )
        + 2
    )
    ids = []
    for i in j:
        if not ids or i >= ids[-1] + 30:
            ids.append(i)
    at = np.asarray(ids, dtype=int)
    return at, v[at[:, None] + np.arange(18)]


def energy(v, t, scale=1, power=1, link=2, node=50):
    if "nodes" not in v:
        return cp.energy(v["method"], v, t, power, 3)
    common = cp.energy("max", v, t, power, 0.05)
    return (
        common
        + v["records"]
        * (v["nodes"] + scale * 0.09 * (node * v["nodes"] + link * v["links"]))
        / 1000
    )


def choose(r, t):
    pairs = len(set(k.split("/")[1] for k in r)) * 6 * 512
    rows = []
    for name in sorted(set(k.split("/", 3)[3] for k in r)):
        ks = [k for k in r if k.split("/", 3)[3] == name]
        pair = [k for k in ks if k.split("/")[2] == "0"]
        good = sum(r[k]["correct"] for k in pair)
        wrong = sum(r[k]["wrong"] for k in pair)
        false = sum(r[k]["wrong"] for k in ks if k not in pair)
        # constant 1 us budget for receive in validation, independent of host load
        cost = sum(energy(r[k], [1000, 0]) for k in pair) / len(pair)
        rows.append((good, cost, name, wrong, false))
    safe = [a for a in rows if a[3] <= 0.01 * pairs and a[4] <= 0.01 * pairs / 4]
    accurate = [a for a in safe if a[0] >= 0.95 * pairs]
    best = lambda pool: min(pool, key=lambda a: (-a[0], a[1]))[2] if pool else None
    return [
        best(rows),
        best(safe),
        min(accurate, key=lambda a: a[1])[2] if accurate else None,
    ], rows


def evaluate(lib, models, start, count, w, selected=()):
    results, times = {}, {}
    valid = start in (9301, 9501)
    for seed in range(start, start + count):
        for case in cp.ft.CASES:
            for single in (False, True):
                signals, y, meta, warm = cp.streams(seed, case, single)
                for f, v in signals.items():
                    prefix = f"{case}/{seed}/{int(single)}/{f}/"
                    n = len(v)
                    info = dict(
                        n=n, **(dict(**meta, warm=warm) if f == "ref" else dict(warm=0))
                    )
                    out = np.empty(n, np.uint8)

                    def save(name, at, z, elapsed, **extra):
                        _, read = cp.timed(
                            lib.receive, (z.ctypes.data, out.ctypes.data, len(z))
                        )
                        assert np.array_equal(z, out[: len(z)])
                        results[prefix + name] = dict(
                            **info, **extra, **cp.grade(at, z, y, single)
                        )
                        times[prefix + name] = [read, elapsed]

                    tic = clock()
                    at, x = direct(v)
                    prep = clock() - tic
                    ids, a = cp.taps(v)
                    assert np.array_equal(ids, at) and np.array_equal(x, a[:, 2:20])
                    if not valid:
                        adc = np.clip(np.rint(v * 4096), -8192, 8192).astype("<i2")
                        buf = np.empty(n, np.int32)
                        size, t = cp.timed(
                            lib.classify,
                            (
                                adc.ctypes.data,
                                n,
                                w.ctypes.data,
                                buf.ctypes.data,
                                out.ctypes.data,
                            ),
                        )
                        chk, b = cp.taps(adc / 4096)
                        assert np.array_equal(chk, buf[:size]) and np.array_equal(
                            cp.comparator(score(b, w)), out[:size]
                        )
                        results[prefix + "cpu"] = dict(
                            **info, method="cpu", **cp.grade(chk, out[:size], y, single)
                        )
                        times[prefix + "cpu"] = t
                        tic = clock()
                        z, _ = cp.race(score(a, w))
                        save("race", at, z, clock() - tic, method="race")
                    for name, h in models.items():
                        variants = {"base": h}
                        if not valid and any(
                            s and s.startswith(f + "/" + name + "/") for s in selected
                        ):
                            rng = np.random.default_rng(seed + 93000)
                            e = rng.normal(0, 0.05, h.shape)
                            q = h * (1 + np.triu(e, 1) + np.triu(e, 1).T) + np.diag(
                                rng.normal(0, 0.01, len(h))
                            )
                            d = np.diag(np.diag(h))
                            variants.update(error=q, uniform=h - d, isolated=d)
                        for variant, matrix in variants.items():
                            tic = clock()
                            s = evolve(
                                (
                                    np.maximum(x - 0.18, 0)
                                    if name.startswith("gate")
                                    else x
                                ),
                                matrix,
                            )
                            sim = clock() - tic + prep
                            for gap in (0, 0.03, 0.08, 0.15):
                                label = f"{name}/{gap}"
                                if (
                                    variant != "base"
                                    and f + "/" + label not in selected
                                ):
                                    continue
                                tic = clock()
                                z = latch(s, gap)
                                save(
                                    label
                                    + ("" if variant == "base" else "/" + variant),
                                    at,
                                    z,
                                    sim + clock() - tic,
                                    nodes=len(h),
                                    links=int(np.count_nonzero(np.triu(h, 1))),
                                )
        print(seed, flush=True)
    return results, times


def study(path, robust=False):
    lib = ct.CDLL(str(path.resolve()))
    assert lib.weight_count() == 901
    p = ct.c_void_p
    lib.classify.argtypes = [p, ct.c_int, p, p, p]
    lib.receive.argtypes = [p, p, ct.c_int]
    lib.receive.restype = None
    w = np.asarray(json.loads(Path("reports/pd92-v1/run.json").read_text())["weights"])
    times = {}
    tic = clock()
    if robust:
        from .tune_network import training, tune

        x, y = training()
        times["data"] = clock() - tic
        old = json.loads(Path("reports/pd93-v1/run.json").read_text())["models"]
        models = {key: np.asarray(old[key]) for key in ("d14", "d20")}
        for name, base in [("t14", "d14"), ("gate14", "d14"), ("gate20", "d20")]:
            tic = clock()
            models[name] = tune(models[base], x, y, name.startswith("gate"))
            times[name] = clock() - tic
            print(name, flush=True)
        r, t = evaluate(lib, models, 9501, 5, w)
    else:
        x, y = train()
        times["data"] = clock() - tic
        models = {}
        for name, n, sparse in [
            ("d8", 8, False),
            ("ring", 14, True),
            ("d14", 14, False),
            ("d20", 20, False),
        ]:
            tic = clock()
            models[name] = fit(x, y, n, sparse)
            times[name] = clock() - tic
            print(name, flush=True)
        r, t = evaluate(lib, models, 9301, 3, w)
    selected, rows = choose(r, t)
    print(selected, flush=True)
    report = dict(
        models={k: v.tolist() for k, v in models.items()},
        selected=selected,
        ranking=rows,
        validation=r,
    )
    times["validation"] = t
    for start in ((9601,) if robust else (8701, 9401)):
        r, t = evaluate(lib, models, start, 5, w, selected)
        report[str(start)] = r
        times[str(start)] = t
    return report, times


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--robust", action="store_true")
    parser.add_argument("dll", type=Path)
    g = parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = parser.parse_args()
    r, t = study(a.dll, a.robust)
    if a.out:
        cp.ft.save(a.out, r, t)
    else:
        assert json.loads(json.dumps(r)) == json.loads(
            (a.replay / "run.json").read_text()
        )
