"""PD-12 matched stream benchmark and persistent integration checks."""

import argparse, json, subprocess, tempfile, statistics
from pathlib import Path
from time import perf_counter_ns
import numpy as np
from .live import feed, initial, learn, validate
from .station import open_db, results, ingest, restore, version, train


def make(seed, damage=False, n=512):
    rng = np.random.default_rng(seed)
    y = rng.permutation(np.arange(n) % 4)
    gaps = 4 + 8 * (y // 2) + rng.integers(-1, 2, n)
    a = np.where(y % 2, 1.0, 0.55)
    t = np.arange(48)
    x = rng.normal(0, 0.025, (n, 48))
    for i, (pos, amp) in enumerate([(23 - gaps, a), (23, 1.55 - a)]):
        centers = pos + rng.uniform(-0.45, 0.45, n)
        sigma = rng.uniform(0.65, 1.15, n)
        if damage and i:
            amp[::4] = 0
        x += amp[:, None] * np.exp(
            -0.5 * ((t - centers[:, None]) / sigma[:, None]) ** 2
        )
    return np.rint(x.ravel() * 4096).astype("<i2"), y.tolist()


def labels(rows, y):
    return {str(r["start"]): y[r["start"] // 48] for r in rows if "memory" in r}


def check(condition):
    if not condition:
        raise ValueError("verification failed")


def benchmark(f, stats, key, n=3):
    t = []
    for _ in range(n):
        start = perf_counter_ns()
        result = f()
        t.append(perf_counter_ns() - start)
    stats[key] = t
    return result


def grade(rows, y, damage):
    ids = [r["start"] // 48 for r in rows]

    def broken(i):
        return damage and i % 4 == 0

    wrong = []
    reviewed = []
    bad = []
    cpu = []
    race_bad = []
    race_hold = []
    answers = []
    for i, r in zip(ids, rows):
        if broken(i):
            if r["final"] != -1:
                bad.append(i)
        elif r["final"] < 0:
            reviewed.append(i)
        else:
            if r["final"] != y[i]:
                wrong.append(i)
            if r["cpu"]:
                cpu.append(i)
            if "race" in r:
                if r["race"] < 0:
                    race_hold.append(i)
                elif r["race"] != y[i]:
                    race_bad.append(i)
        answers.append(
            [
                r["start"],
                r["end"],
                r["at"],
                r["final"],
                r["reason"],
                r.get("race"),
                r.get("pair"),
            ]
        )
    return dict(
        missing=sorted(set(range(len(y))) - set(ids)),
        extra=len(ids) - len(set(ids)),
        cross=sum(i != r["end"] // 48 for i, r in zip(ids, rows)),
        wrong=wrong,
        review=reviewed,
        unsafe=bad,
        cpu=cpu,
        race_wrong=race_bad,
        race_hold=race_hold,
        answers=answers,
    )


def study():
    costs = {}
    data = []
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        root = Path(tmp)
        db = open_db(root / "local.db")
        for seed in [1701, 1702]:
            x, y = make(seed)
            path = root / str(seed)
            path.write_bytes(x.tobytes())
            benchmark(
                lambda: ingest(db, str(seed), path),
                costs,
                str(seed) + "_capture_sql",
                1,
            )
            rows = results(db, str(seed))
            data.append(labels(rows, y))
        args = ["1701", "1702", *data]
        try:
            train(db, *args[:2], {k: (v + 1) % 4 for k, v in data[0].items()}, data[1])
        except ValueError as e:
            check(str(e) == "validation failed" and version(db) == 0)
        else:
            raise ValueError("poison accepted")
        try:
            v = benchmark(lambda: train(db, *args), costs, "train_sql", 1)
        except ValueError as e:
            if str(e) != "validation failed":
                raise
            v = 0
        if v:
            w = json.loads(
                db.execute("SELECT weights FROM models WHERE id=?", (v,)).fetchone()[0]
            )
        else:
            rows = results(db, "1701")
            w = learn([(r, data[0][str(r["start"])]) for r in rows if "memory" in r])
        x, _ = make(1711)
        path = root / "stream"
        path.write_bytes(x.tobytes())
        benchmark(lambda: ingest(db, "whole", path), costs, "whole_sql", 1)
        ingest(db, "part", path, 25)
        restore(db, 0)
        db.close()
        db = open_db(root / "local.db")
        ingest(db, "part", path)
        ingest(db, "part", path)
        check(results(db, "part") == results(db, "whole") and version(db) == 0)
        restore(db, v)
        check(version(db) == v)
        db.close()
    out = []
    for seed in range(1711, 1716):
        for damage in (False, True):
            x, y = make(seed, damage)
            values = x.tolist()
            for method, peak, mode in [
                ("00", False, "pair"),
                ("10", True, "pair"),
                ("01", False, "hybrid"),
                ("11", True, "hybrid"),
                ("cpu", True, "direct"),
            ]:
                key = f"{seed}-{int(damage)}-{method}"
                rows = benchmark(
                    lambda: feed(initial(), values, mode, w, peak, True), costs, key
                )
                out.append(
                    dict(
                        seed=seed,
                        damage=damage,
                        method=method,
                        **grade(rows, y, damage),
                    )
                )
    return dict(activated=bool(v), rows=out), costs


def summary(report, costs):
    print("activated", report["activated"])
    for damage in (False, True):
        for m in ("00", "10", "01", "11", "cpu"):
            rows = [
                r for r in report["rows"] if r["method"] == m and r["damage"] == damage
            ]
            print(
                damage,
                m,
                [
                    sum(len(r[k]) if isinstance(r[k], list) else r[k] for r in rows)
                    for k in "missing extra cross review wrong unsafe cpu race_wrong race_hold".split()
                ],
                round(
                    statistics.median(
                        statistics.median(costs[f'{r["seed"]}-{int(damage)}-{m}'])
                        for r in rows
                    )
                    / 1e6,
                    3,
                ),
            )
    print({k: v for k, v in costs.items() if "_" in k})


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--replay", type=Path)
    a = p.parse_args()
    report, costs = study()
    summary(report, costs)
    if a.out:
        a.out.mkdir(parents=True, exist_ok=False)
        for key, obj in [
            ("run", report),
            ("timing", costs),
            (
                "manifest",
                dict(
                    source=subprocess.check_output(
                        ["git", "rev-parse", "HEAD"], text=True
                    ).strip(),
                    numpy=np.__version__,
                ),
            ),
        ]:
            (a.out / (key + ".json")).write_text(json.dumps(obj) + "\n")
    else:
        check(report == json.loads((a.replay / "run.json").read_text()))
