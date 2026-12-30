"""One-command station acceptance run, no sensor or server needed."""

import argparse, json, tempfile, subprocess
from pathlib import Path
from time import perf_counter_ns
from .station import ingest, open_db, restore, version, train, results
from .wide import make, grade, check, labels
from .sweep import run


def execute(root):
    report = []
    times = {}
    database = root / "field.db"
    db = open_db(database)
    keys = {}

    def source(seed, damage=False):
        x, y = make(seed, damage)
        path = root / f"{seed}-{int(damage)}.q12"
        path.write_bytes(x.tobytes())
        return path, x, y

    def weights(v):
        return json.loads(
            db.execute("SELECT weights FROM models WHERE id=?", (v,)).fetchone()[0]
        )

    def fit(name):
        start = perf_counter_ns()
        v = train(db, name, "1702", keys[name], keys["1702"])
        times["train-" + str(v)] = perf_counter_ns() - start
        return v

    for seed in (1701, 1702, 1703):
        path, x, y = source(seed)
        name = str(seed)
        ingest(db, name, path, adaptive=True)
        keys[name] = labels(results(db, name), y)
        (root / (name + ".json")).write_text(json.dumps(keys[name]))
    v = fit("1701")
    w = weights(v)
    path, x, y = source(1901)
    ingest(db, "resume", path, 25, True)
    try:
        ingest(db, "resume", path, 1, False)
    except ValueError as e:
        check(str(e) == "engine changed")
    else:
        raise ValueError("engine switch")
    v2 = fit("1703")
    check(weights(v2) != w)
    restore(db, 0)
    db.close()
    db = open_db(database)
    check(version(db) == 0)
    for block in [1, 2, 15, 63, 127, 511, None]:
        ingest(db, "resume", path, block, True)
    v3 = fit("1701")
    check(weights(v3) == w)
    restore(db, v)
    for seed in range(1901, 1906):
        for damage in (False, True):
            path, x, y = source(seed, damage)
            name = path.stem
            start = perf_counter_ns()
            ingest(db, name, path, adaptive=True)
            rows = results(db, name)
            times[name] = perf_counter_ns() - start
            baseline = run(x.tolist(), w, "11")

            def decisions(rows):
                return [{k: v for k, v in r.items() if k != "memory"} for r in rows]

            check(decisions(rows) == decisions(baseline))
            if seed == 1901 and not damage:
                check(decisions(results(db, "resume")) == decisions(rows))
                check(
                    db.execute(
                        "SELECT version FROM runs WHERE name='resume'"
                    ).fetchone()[0]
                    == v
                )
            report.append(dict(seed=seed, damage=damage, **grade(rows, y, damage)))
    db.close()
    return dict(models=[v, v2, v3], rows=report), times


def show(r, t):
    for d in [False, True]:
        rows = [a for a in r["rows"] if a["damage"] == d]
        print(
            "damage",
            d,
            {
                k: sum(len(a[k]) if isinstance(a[k], list) else a[k] for a in rows)
                for k in "missing extra cross review wrong unsafe cpu".split()
            },
        )
    print("ms", {k: round(v / 1e6, 2) for k, v in t.items()})


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    for flag in ("--out", "--replay", "--demo"):
        g.add_argument(flag, type=Path)
    a = p.parse_args()
    if a.demo:
        a.demo.mkdir(parents=True, exist_ok=False)
        report, times = execute(a.demo)
    else:
        with tempfile.TemporaryDirectory(dir="..") as tmp:
            report, times = execute(Path(tmp))
    show(report, times)
    if a.out:
        a.out.mkdir(parents=True, exist_ok=False)
        for key, value in [
            ("run", report),
            ("timing", times),
            (
                "manifest",
                dict(
                    source=subprocess.check_output(
                        ["git", "rev-parse", "HEAD"], text=True
                    ).strip()
                ),
            ),
        ]:
            (a.out / (key + ".json")).write_text(json.dumps(value) + "\n")
    elif a.replay:
        check(report == json.loads((a.replay / "run.json").read_text()))
