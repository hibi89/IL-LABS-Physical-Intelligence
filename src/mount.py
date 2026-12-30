"""Unseen mounting change and reference bank comparison."""

from pathlib import Path
import numpy as np
import argparse, json, statistics
from .profiles import select, quarantine, parse
from .calibration import guard
from .drift import references
from .reflection import samples, sensor, score, save
from .wide import make, benchmark, check
from .lookup import filter_block
from .sweep import run, model


def library():
    return b"".join(references(s) for s in range(2401, 2406))


def source(seed, single, kind):
    raw, y = samples(seed, single)
    if kind == "fixed":
        return raw, y
    x, _ = make(seed, single)
    if single:
        x = x.reshape(-1, 48)[::4].ravel()
    x = x / 4096
    noise = seed + 22000 + int(single)
    if kind == "known":
        other = sensor(seed + 1, x, noise)
    else:
        u = x.copy()
        u[8:] += 0.5 * x[:-8]
        other = np.rint(
            4096
            * (
                u / (1 + 0.18 * abs(u))
                + np.random.default_rng(noise).normal(0, 0.003, x.shape)
            )
        ).astype("<i2")
    a, b = len(x) * 21 // 100, len(x) * 73 // 100
    raw[a:b] = other[a:b]
    return raw, y


def study():
    w = model()
    report = []
    costs = {}
    bank = library()
    for seed in range(2301, 2306):
        for single in (False, True):
            for kind in ("fixed", "known", "unknown"):
                x, y = source(seed, single, kind)
                raw = x.tolist()
                for mode in ("11", "cpuA0"):
                    for path in ("one", "bank", "bounded"):

                        def process():
                            if path == "one":
                                from .calibration import reference

                                corrected = filter_block(raw, reference(probe)[1])[0]
                                info = {}
                            else:
                                corrected, info = select(raw, parse(bank)[1])
                            rows = run(corrected, w, mode)
                            guard(rows, corrected)
                            if path == "bounded":
                                quarantine(rows, info)
                            return rows, info

                        probe = references(seed + 100)
                        key = f"{seed}-{int(single)}-{kind}-{mode}-{path}"
                        rows, info = benchmark(process, costs, key, 1)
                        report.append(
                            dict(
                                seed=seed,
                                single=single,
                                kind=kind,
                                mode=mode,
                                path=path,
                                key=key,
                                profile=info,
                                **score(rows, y, single),
                            )
                        )
    return report, costs


def show(report, costs):
    for k in ["fixed", "known", "unknown"]:
        for m in ("11", "cpuA0"):
            for p in ("one", "bank", "bounded"):
                out = []
                for s in (False, True):
                    rs = [
                        r
                        for r in report
                        if (r["kind"], r["mode"], r["path"], r["single"])
                        == (k, m, p, s)
                    ]
                    out.extend(
                        [
                            sum(
                                len(r[j]) if isinstance(r[j], list) else r[j]
                                for r in rs
                            )
                            for j in "missing extra cross wrong review".split()
                        ]
                    )
                    if not s:
                        ms = statistics.median(costs[r["key"]][0] for r in rs) / 1e6
                print(k, m, p, out, round(ms, 2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    g.add_argument("--demo", type=Path)
    a = p.parse_args()
    if a.demo:
        from .drift import study as station_study

        a.demo.mkdir(parents=True, exist_ok=False)
        station_study(a.demo)
        (a.demo / "profiles.cal").write_bytes(library())
        for kind in ("fixed", "known", "unknown"):
            x, _ = source(2304, False, kind)
            (a.demo / (kind + ".q12")).write_bytes(x.tobytes())
        print("Prepared", a.demo)
        raise SystemExit(0)
    report, costs = study()
    show(report, costs)
    if a.out:
        save(a.out, report, costs)
    else:
        check(report == json.loads((a.replay / "run.json").read_text()))
