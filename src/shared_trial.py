"""PD96 validation, ablations, matched holdout and cost accounting."""

import argparse, json, ctypes as ct
from time import perf_counter_ns as clock
from pathlib import Path
import numpy as np
from . import coupled_trial as net, resonator_cost as rc
from .shared_modes import rotation, loop
from .coupled import propagator, latch
from .competition import ft, grade, timed, comparator, taps
from .hidden_drive import score


def energy(v, t, power=1, scale=1):
    if "firmware" in v:
        e = rc.energy(v["firmware"], v, t, power)
    else:
        e = net.energy(v, t, scale, power)
    if "startup" not in v:
        return e
    w = v["startup"]
    # active tracking and three reciprocal links, plus detector during warm-up
    return (
        e
        + (
            (v["n"] + w)
            * 5
            * (0.05 + scale * (0.15 + (0.006 if v.get("theta", 0) else 0)))
            + 0.1 * w
            + 3
        )
        / 1000
        + v.get("switch_nj", 0) / 1000
        + 0.4 * w / 1000
        + (v["n"] * 0.5 / 1000 if "nodes" not in v else 0)
    )


def choose(data, linked):
    rows = []
    for label in sorted(set(k.split("/", 3)[3] for k in data)):
        keys = [k for k in data if k.split("/", 3)[3] == label]
        if bool(data[keys[0]]["theta"]) != linked:
            continue
        pair = [data[k] for k in keys if "/0/" in k]
        good = sum(a["correct"] for a in pair)
        wrong = sum(a["wrong"] for a in pair)
        false = sum(data[k]["wrong"] for k in keys if "/1/" in k)
        cost = sum(energy(a, [1000, 0]) for a in pair) / len(pair)
        rows.append([good, cost, label, wrong, false])
    safe = [a for a in rows if a[3] <= 153 and a[4] <= 38]
    efficient = [a for a in safe if a[0] >= 14592]
    best = lambda rows: (
        min(rows, key=lambda a: (-a[0], a[1], a[2]))[2] if rows else None
    )
    return [
        best(rows),
        best(safe),
        min(efficient, key=lambda a: (a[1], a[2]))[2] if efficient else None,
    ], rows


def hybrid(lib, station, w, clean, p, measure, y, single):
    n = len(clean)
    x = np.clip(np.rint(clean * 4096), -8192, 8192).astype("<i2")
    at = np.empty(n, np.int32)
    out = np.empty(n, np.uint8)
    size, t = timed(
        lib.classify, (x.ctypes.data, n, w.ctypes.data, at.ctypes.data, out.ctypes.data)
    )
    ids, a = taps(x / 4096)
    assert np.array_equal(ids, at[:size]) and np.array_equal(
        comparator(score(a, w)), out[:size]
    )
    yield "adaptiveCPU", dict(method="cpu", **grade(ids, out[:size], y, single)), t
    probes = np.stack([measure(j, 8) for j in range(0, n + 1, 64)]).astype("<i2")
    source = np.r_[np.zeros(8 * p, dtype="<i2"), x]
    filtered = np.empty_like(x)
    rows = np.empty((2048, 12), np.int32)
    count = ct.c_int()
    total, b = timed(
        station.bench,
        (
            0,
            n,
            p,
            source.ctypes.data,
            None,
            filtered.ctypes.data,
            probes.ctypes.data,
            rows.ctypes.data,
            ct.byref(count),
        ),
    )
    assert 0 < total <= 2048 and np.array_equal(filtered, x)
    output = [
        dict(start=int(v[0]), end=int(v[1]), final=int(v[6])) for v in rows[:total]
    ]
    yield "adaptiveCal", dict(
        firmware="raw",
        **ft.grade(output, y.tolist(), single),
        records=total,
        probes=count.value,
        adc=n + 128 * count.value,
        io=2 * n + 264 * count.value + 48 * total,
    ), [0, b]


def evaluate(lib, station, w, models, start, selected=()):
    results, times = {}, {}
    params = [
        (name, eta, theta)
        for name in models
        for eta in (0, 0.008, 0.03)
        for theta in (0, 0.002, 0.01, 0.03)
    ]
    if start in (9901, 10001):
        params = [
            (s + name, 0.03, theta)
            for name in models
            for s in ("", "a", "b")
            for theta in ((0, 0.002) if not s else (0.002, 0.01))
        ]
    for seed in range(start, start + 5):
        for case in ft.CASES:
            for single in (False, True):
                x, y, measure = ft.trial(seed, single, "unknown")
                x = np.asarray(x) / 4096
                y = np.asarray(y)
                bg, noise = ft.signal(seed, case, len(x))
                p = bg.shape[1]
                v = np.r_[bg.ravel() / 4096, x + noise / 4096]
                info = dict(n=len(x), warm=0, startup=bg.size)
                prefix = f"{case}/{seed}/{int(single)}/"
                for name, eta, theta in params:
                    base = f"{name}:{eta}:{theta}:"
                    switch = {"a": 1, "b": 2}.get(name[0], 0)
                    h = models[name[1:] if switch else name]
                    variants = {"": (h, 0)}
                    if theta and any(a and a.startswith(base) for a in selected):
                        rng = np.random.default_rng(seed + 93000)
                        e = np.triu(rng.normal(0, 0.05, h.shape), 1)
                        variants[":error"] = (
                            h * (1 + e + e.T) + np.diag(rng.normal(0, 0.01, len(h))),
                            0,
                        )
                        variants[":off"] = (h, 0.01)
                    for suffix, (matrix, offset) in variants.items():
                        u = np.ascontiguousarray(propagator(matrix))
                        rot = rotation(p, offset)
                        tic = clock()
                        at, s, clean = loop(v, bg.size, rot, u, eta, theta, switch)
                        elapsed = clock() - tic
                        assert np.isfinite(s).all() and np.isfinite(clean).all()
                        meta = dict(
                            rms=round(float(np.sqrt(np.mean((clean - x) ** 2))), 9),
                            before=round(
                                float(np.sqrt(np.mean((noise / 4096) ** 2))), 9
                            ),
                        )
                        if (
                            start in (9801, 10001)
                            and name == "g14"
                            and eta == 0.03
                            and not theta
                        ):
                            for m, r, t in hybrid(
                                lib, station, w, clean, p, measure, y, single
                            ):
                                results[prefix + m] = dict(**info, **r, **meta)
                                times[prefix + m] = t
                        if switch:
                            meta["switch_nj"] = (
                                len(at) * 0.3 * (18 if switch == 1 else 1)
                            )
                        for gap in (0, 0.03, 0.08, 0.15):
                            if suffix and base + str(gap) not in selected:
                                continue
                            key = prefix + base + str(gap) + suffix
                            tic = clock()
                            z = latch(s, gap)
                            sim = clock() - tic + elapsed
                            buf = np.empty_like(z)
                            _, read = timed(
                                lib.receive, (z.ctypes.data, buf.ctypes.data, len(z))
                            )
                            assert np.array_equal(buf, z)
                            results[key] = dict(
                                **info,
                                **meta,
                                theta=theta,
                                nodes=len(h),
                                links=len(h) * (len(h) - 1) // 2,
                                **grade(at, z, y, single),
                            )
                            times[key] = [read, sim]
        print(seed, flush=True)
    return results, times


def run(folder, alternate=False):
    lib = ct.CDLL(str((folder / "pd92.dll").resolve()))
    p = ct.c_void_p
    assert lib.weight_count() == 901
    lib.classify.argtypes = [p, ct.c_int, p, p, p]
    lib.receive.argtypes = [p, p, ct.c_int]
    lib.receive.restype = None
    station = ct.CDLL(str((folder / "pd90.dll").resolve()))
    station.bench.argtypes = [ct.c_int] * 3 + [p] * 6
    w = np.asarray(json.loads(Path("reports/pd92-v1/run.json").read_text())["weights"])
    old = json.loads(Path("reports/pd94-v1/run.json").read_text())["models"]
    models = {k: np.array(old[k]) for k in ("gate14", "gate20")}
    nets = {k.replace("gate", "g"): h for k, h in models.items()}
    # Compile once before collecting timings.
    loop(np.zeros(48), 0, rotation(37), np.eye(14, dtype=complex), 0.03, 0.01)
    valid, tv = evaluate(lib, station, w, nets, 9901 if alternate else 9701)
    linked, rank = choose(valid, True)
    serial, other = choose(valid, False)
    print(linked, serial, flush=True)
    test, tt = evaluate(lib, station, w, nets, 10001 if alternate else 9801, linked)
    if alternate:
        return dict(
            validation=valid,
            test=test,
            linked=linked,
            serial=serial,
            ranking=rank + other,
        ), dict(validation=tv, test=tt)
    controls, tc = net.evaluate(lib, models, 9801, 5, w)
    for k, v in controls.items():
        if k.endswith("/0") or k.endswith(("cpu", "race")):
            test[k] = v
            tt[k] = tc[k]
    firmware, tf = rc.study(folder / "pd90.dll", 9801)
    for k, v in firmware.items():
        test[k] = dict(firmware=k.split("/")[-1], **v)
        tt[k] = tf[k]
    return dict(
        validation=valid, test=test, linked=linked, serial=serial, ranking=rank + other
    ), dict(validation=tv, test=tt)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--alternate", action="store_true")
    parser.add_argument("folder", type=Path)
    g = parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = parser.parse_args()
    r, t = run(a.folder, a.alternate)
    if a.out:
        ft.save(a.out, r, t)
    else:
        assert r == json.loads((a.replay / "run.json").read_text())
