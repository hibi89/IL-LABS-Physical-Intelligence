import argparse, json, struct
from pathlib import Path
import numpy as np
from .mount import source
from .on_demand import instrument
from .transition import restore_signal, flag, replay
from .sweep import model, run
from .calibration import guard
from .wide import benchmark, check, make
from .reflection import sensor, score, save


def trial(seed, single, kind):
    if seed == 2504:
        raw, y = source(seed, single, kind)
        return raw.tolist(), y, instrument(seed, kind, len(raw))
    x, y = make(seed, single)
    if single:
        x = x.reshape(-1, 48)[::4].ravel()
        y = y[::4]
    x = x / 4096
    rng = np.random.default_rng(seed + 41000)
    a, b = int(len(x) * rng.uniform(0.17, 0.29)), int(len(x) * rng.uniform(0.67, 0.83))

    def channel(x, changed, noise):
        if changed and kind == "unknown":
            u = x.copy()
            u[..., 8:] += 0.5 * x[..., :-8]
            return np.rint(
                (
                    u / (1 + 0.18 * np.abs(u))
                    + np.random.default_rng(noise).normal(0, 0.003, x.shape)
                )
                * 4096
            ).astype("<i2")
        return sensor(seed + int(changed), x, noise)

    raw = channel(x, False, seed + 33000)
    raw[a:b] = channel(x, True, seed + 33000)[a:b]

    def measure(at, n):
        z = np.zeros((n, 16))
        z[:, 0] = np.tile([0.5, 1.0], n // 2)
        return channel(z, a <= at - 1 < b, seed * 100000 + at)

    return raw.tolist(), y, measure


def record(raw, measure, method="11"):
    buf = bytearray()

    def capture(at, n):
        p = measure(at, n)
        buf.extend(struct.pack("<Q", at) + p.tobytes())
        return p

    vals, info = restore_signal(raw, capture, method)
    return vals, info, bytes(buf)


def study():
    w = model()
    rows = []
    costs = {}
    for seed in [2504, *range(2701, 2706)]:
        for single in [False, True]:
            for kind in ["known", "unknown"]:
                if seed == 2504 and (single or kind != "known"):
                    continue
                raw, y, measure = trial(seed, single, kind)
                for method in ["00", "10", "01", "11"]:
                    for mode in ["11", "cpuA0"]:
                        key = f"{seed}-{int(single)}-{kind}-{method}-{mode}"

                        def process():
                            x, info, buf = record(raw, measure, method)
                            events = run(x, w, mode)
                            guard(events, x)
                            flag(events, info, method[-1] == "1")
                            return events, info, buf, x

                        events, info, buf, x = benchmark(process, costs, key, 1)
                        if mode == "11" and method == "11":
                            check(replay(raw, buf) == (x, info))
                        rows.append(
                            dict(
                                seed=seed,
                                single=single,
                                kind=kind,
                                method=method,
                                mode=mode,
                                key=key,
                                info=info,
                                **score(events, y, single),
                            )
                        )
    return rows, costs


def show(rows):
    for kind in ["known", "unknown"]:
        for method in ["00", "10", "01", "11"]:
            for mode in ["11", "cpuA0"]:
                rs = [
                    r
                    for r in rows
                    if r["seed"] != 2504
                    and (r["kind"], r["method"], r["mode"]) == (kind, method, mode)
                ]
                pairs = [r for r in rs if not r["single"]]
                print(
                    kind,
                    method,
                    mode,
                    [sum(r[k] for r in rs) for k in ["missing", "extra", "cross"]],
                    sum(len(r["wrong"]) for r in pairs),
                    sum(len(r["wrong"]) for r in rs if r["single"]),
                    sum(len(r["review"]) for r in pairs),
                    max(len(r["review"]) for r in pairs),
                )
    print(
        "2504",
        [
            (r["method"], r["cross"], len(r["review"]))
            for r in rows
            if r["seed"] == 2504 and r["mode"] == "11"
        ],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = p.parse_args()
    report, costs = study()
    show(report)
    if a.out:
        save(a.out, report, costs)
    else:
        check(report == json.loads((a.replay / "run.json").read_text()))
