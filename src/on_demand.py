import argparse, json, statistics
from pathlib import Path
import numpy as np
from .trigger import track
from .mount import source, library
from .profiles import parse, select, quarantine
from .reflection import sensor, score, save
from .calibration import guard
from .sweep import model, run
from .wide import check, benchmark


def instrument(seed, kind, length):
    def measure(at, n):
        x = np.zeros((n, 16))
        x[:, 0] = np.tile([0.5, 1.0], n // 2)
        changed = length * 21 // 100 <= max(0, at - 1) < length * 73 // 100
        noise = seed * 100000 + at
        if changed and kind == "unknown":
            u = x.copy()
            u[:, 8:] += 0.5 * x[:, :-8]
            return np.rint(
                (
                    u / (1 + 0.18 * np.abs(u))
                    + np.random.default_rng(noise).normal(0, 0.003, x.shape)
                )
                * 4096
            ).astype("<i2")
        return sensor(seed + int(changed and kind == "known"), x, noise)

    return measure


def study():
    w = model()
    bank = library()
    report = []
    costs = {}
    for seed in range(2501, 2506):
        for single in [False, True]:
            for kind in ["fixed", "known", "unknown"]:
                raw, y = source(seed, single, kind)
                raw = raw.tolist()
                measure = instrument(seed, kind, len(raw))
                methods = ["bank", "start", "full", "short"]
                k = seed % 4
                for path in methods[k:] + methods[:k]:
                    for mode in ["11", "cpuA0"]:

                        def process():
                            if path == "bank":
                                x, info = select(raw, parse(bank)[1])
                                info.update(work=5 * len(raw), probes=0)
                            else:
                                x, info = track(
                                    raw,
                                    measure,
                                    8 if path == "short" else 32,
                                    path != "start",
                                )
                            rows = run(x, w, mode)
                            guard(rows, x)
                            quarantine(rows, info)
                            return rows, info

                        key = f"{seed}-{int(single)}-{kind}-{path}-{mode}"
                        rows, info = benchmark(process, costs, key, 3)
                        report.append(
                            dict(
                                seed=seed,
                                single=single,
                                kind=kind,
                                path=path,
                                mode=mode,
                                key=key,
                                info=info,
                                **score(rows, y, single),
                            )
                        )
    return report, costs


def show(report, costs):
    for kind in ["fixed", "known", "unknown"]:
        for path in ["bank", "start", "full", "short"]:
            for mode in ["11", "cpuA0"]:
                rows = [
                    r
                    for r in report
                    if (r["kind"], r["path"], r["mode"]) == (kind, path, mode)
                ]
                pairs = [r for r in rows if not r["single"]]
                print(
                    kind,
                    path,
                    mode,
                    [sum(r[k] for r in rows) for k in ["missing", "extra", "cross"]],
                    sum(len(r["wrong"]) for r in pairs),
                    sum(len(r["wrong"]) for r in rows if r["single"]),
                    sum(len(r["review"]) for r in pairs),
                    max(len(r["review"]) for r in pairs),
                    sum(r["info"]["probes"] for r in pairs),
                    round(
                        statistics.median(
                            statistics.median(costs[r["key"]]) for r in pairs
                        )
                        / 1e6,
                        2,
                    ),
                )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = p.parse_args()
    report, costs = study()
    show(report, costs)
    if a.out:
        save(a.out, report, costs)
    else:
        check(report == json.loads((a.replay / "run.json").read_text()))
