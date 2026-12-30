import argparse, json, subprocess, statistics
from pathlib import Path
from .live import initial, feed, learn, validate
from .wide import make, benchmark, grade, check
from .overlap import fast, recover


def model():
    datasets = []
    for seed in [1701, 1702]:
        x, y = make(seed)
        rows = feed(initial(), x.tolist(), "capture", finish=True)
        datasets.append([(r, y[r["start"] // 48]) for r in rows if "memory" in r])
    w = learn(datasets[0])
    check(validate(w, datasets[1]))
    return w


def run(x, w, m):
    if m[-1] == "1":
        rows = fast(initial(), x, w, True)
    else:
        rows = feed(
            initial(), x, "direct" if m.startswith("cpu") else "hybrid", w, finish=True
        )
    if m.startswith("1") or m == "cpuA0":
        recover(rows, x)
    return rows


def study():
    w = model()
    report = []
    costs = {}
    for seed in [*range(1711, 1716), *range(1801, 1806)]:
        for damage in (False, True):
            x, y = make(seed, damage)
            x = x.tolist()
            outputs = {}
            for m in ("00", "10", "01", "11", "cpu0", "cpuA0"):
                key = f"{seed}-{int(damage)}-{m}"
                rows = benchmark(lambda: run(x, w, m), costs, key)
                summary = grade(rows, y, damage)
                summary["ticks"] = [r.get("times") for r in rows]
                summary["recovered"] = [r["start"] for r in rows if r.get("recovered")]
                outputs[m] = summary
                report.append(dict(seed=seed, damage=damage, method=m, **summary))
            for a in "01":
                check(outputs[a + "0"] == outputs[a + "1"])
    solo = []
    for seed in range(1801, 1806):
        x, y = make(seed, True)
        x = x.reshape(-1, 48)[::4].ravel().tolist()
        rows = run(x, w, "11")
        solo.append(
            dict(
                seed=seed,
                total=len(rows),
                accepted=[r["start"] for r in rows if r["final"] >= 0],
            )
        )
    print(solo)
    return dict(rows=report, solo=solo), costs


def show(report, costs):
    for new in [False, True]:
        for damage in (False, True):
            for m in ("00", "10", "01", "11", "cpu0", "cpuA0"):
                rs = [
                    r
                    for r in report
                    if (r["seed"] >= 1801) == new
                    and r["damage"] == damage
                    and r["method"] == m
                ]
                stats = [
                    sum(len(r[k]) if isinstance(r[k], list) else r[k] for r in rs)
                    for k in "missing extra cross review wrong unsafe cpu recovered".split()
                ]
                print(
                    new,
                    damage,
                    m,
                    stats,
                    round(
                        statistics.median(
                            statistics.median(costs[f'{r["seed"]}-{int(damage)}-{m}'])
                            for r in rs
                        )
                        / 1e6,
                        3,
                    ),
                )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--replay", type=Path)
    a = p.parse_args()
    report, costs = study()
    show(report["rows"], costs)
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
                    ).strip()
                ),
            ),
        ]:
            (a.out / (key + ".json")).write_text(json.dumps(obj) + "\n")
    else:
        check(report == json.loads((a.replay / "run.json").read_text()))
