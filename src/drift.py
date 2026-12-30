"""Mid-stream mounting transient and station-level calibration replay."""

from pathlib import Path
import argparse, json, tempfile
import numpy as np
from .calibration import reference, guard
from .reflection import sensor, samples, probes, score, save
from .lookup import filter_block
from .sweep import run
from .wide import make, check, labels, benchmark
from .station import open_db, ingest, results, train


def references(seed):
    return probes(seed).tobytes() + probes(seed + 100).tobytes()


def signal(seed, single, drift):
    raw, y = samples(seed, single)
    if drift:
        x, _ = make(seed, single)
        if single:
            x = x.reshape(-1, 48)[::4].ravel()
        altered = sensor(seed + 1, x / 4096, seed + 22000 + int(single))
        a = len(x) // 4
        raw[a : 3 * a] = altered[a : 3 * a]
    return raw, y


def reject(fn, reason):
    try:
        fn()
    except ValueError as e:
        check(str(e) == reason)
    else:
        raise ValueError("missed rejection")


def study(root):
    dbpath = root / "db"
    db = open_db(dbpath)
    report = []
    costs = {}
    sets = []
    for seed in [1701, 1702]:
        name = str(seed)
        path = root / (name + ".q12")
        ref = root / (name + ".cal")
        ref.write_bytes(references(seed))
        x, y = samples(seed, False)
        path.write_bytes(x.tobytes())
        ingest(db, name, path, None, True, ref)
        truth = labels(results(db, name), y)
        (root / (name + ".json")).write_text(json.dumps(truth))
        sets.append(truth)
    v = train(db, "1701", "1702", *sets)
    w = json.loads(
        db.execute("SELECT weights FROM models WHERE id=?", (v,)).fetchone()[0]
    )
    for seed in range(2201, 2206):
        ref = root / (str(seed) + ".cal")
        ref.write_bytes(references(seed))
        reject(
            lambda: reference(probes(seed).tobytes() + probes(seed + 1).tobytes()),
            "calibration changed",
        )
        token, c = reference(ref.read_bytes())
        for single in (False, True):
            for drift in (False, True):
                name = f"{seed}-{int(single)}-{int(drift)}"
                raw, y = signal(seed, single, drift)
                path = root / (name + ".q12")
                path.write_bytes(raw.tobytes())

                def execute():
                    ingest(db, name, path, None, True, ref)
                    return results(db, name)

                rows = benchmark(execute, costs, name, 1)
                if seed == 2201:
                    ingest(db, name + "-part", path, 20, True, ref)
                    db.close()
                    db = open_db(dbpath)
                    reject(
                        lambda: ingest(
                            db, name + "-part", path, 1, True, root / "1702.cal"
                        ),
                        "reference changed",
                    )
                    for step in [4, 1, 15, 7, 51, 256, None]:
                        ingest(db, name + "-part", path, step, True, ref)
                    check(
                        score(rows, y, single)
                        == score(results(db, name + "-part"), y, single)
                    )
                x, _ = filter_block(raw.tolist(), c)
                for m in ["11", "cpuA0"]:
                    base = run(x, w, m)
                    for protected in [False, True]:
                        if protected:
                            guard(base, x)
                        stats = score(base, y, single)
                        if protected and m == "11":
                            check(stats == score(rows, y, single))
                        report.append(
                            dict(
                                seed=seed,
                                single=single,
                                drift=drift,
                                mode=m,
                                guard=protected,
                                **stats,
                            )
                        )
    db.close()
    return report, costs


def show(report):
    for drift in [False, True]:
        for single in [False, True]:
            for m in ["11", "cpuA0"]:
                for g in [False, True]:
                    rows = [
                        r
                        for r in report
                        if (r["single"], r["drift"], r["mode"], r["guard"])
                        == (single, drift, m, g)
                    ]
                    print(
                        drift,
                        single,
                        m,
                        g,
                        [
                            sum(
                                len(r[k]) if isinstance(r[k], list) else r[k]
                                for r in rows
                            )
                            for k in "missing extra cross wrong review cpu".split()
                        ],
                    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    for name in ["demo", "out", "replay"]:
        g.add_argument("--" + name, type=Path)
    a = p.parse_args()
    if a.demo:
        a.demo.mkdir(parents=True, exist_ok=False)
        report, costs = study(a.demo)
    else:
        with tempfile.TemporaryDirectory(dir="..") as tmp:
            report, costs = study(Path(tmp))
    show(report)
    if a.out:
        save(a.out, report, costs)
    if a.replay:
        check(report == json.loads((a.replay / "run.json").read_text()))
