"""Independent ledger reconciliation, including locked candidates and paired differences."""

import csv
import json
import math
import sys
import hashlib
from pathlib import Path
from collections import Counter, defaultdict

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports/touch01"


def read(file):
    with file.open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def key(row):
    return (
        int(row["fp"]) + int(row["fn"]) + int(row["late"]) + int(row["held"]),
        -int(row["exact"]),
        int(row["fn"]) + int(row["late"]),
        float(row["energy"]),
        float(row["threshold"]),
        int(row["debounce"]),
        ["edge", "smooth", "cascade"].index(row["method"]),
    )


def reconcile(folder, ledger):
    cfg = json.loads((ROOT / "configs/touch01.json").read_text(encoding="utf-8-sig"))
    lock = json.loads((folder / "selection.json").read_text())
    status = json.loads((folder / "final.json").read_text())
    assert status["digest"] == lock["digest"]
    for mode in ["impact", "slip"]:
        grid = [
            r
            for r in read(folder / "selection.csv")
            if r["mode"] == mode and r["id"].startswith("opt")
        ]
        assert len(grid) == len(cfg["methods"]) * len(cfg[mode]["threshold"]) * len(
            cfg[mode]["debounce"]
        )
        assert min(grid, key=key)["method"] == lock["selected"][mode]["preferred"]
        for method in cfg["methods"]:
            chosen = min([r for r in grid if r["method"] == method], key=key)
            for x, v in lock["selected"][mode][method].items():
                assert (
                    float(chosen[x]) == v
                    if isinstance(v, (float, int))
                    else chosen[x] == v
                )
    totals = defaultdict(Counter)
    jobs = set()
    pair = {}
    rows = 0
    for r in read(ledger):
        mode = r["mode"]
        seed = r["master"]
        label = r["set"]
        reader = r["reader"]
        assert int(seed) in cfg["final"] and reader in [
            "defaultA",
            "defaultB",
            *cfg["methods"],
        ]
        j = (mode, label, r["seed"], r["params"], r["trace"])
        if reader == "defaultA":
            assert not pair
            assert j not in jobs
            jobs.add(j)
            first = j
        assert j == first and reader not in pair
        good = r["status"] == "ok"
        assert not good or all(int(r[k]) == 0 for k in ["late", "held", "fp", "fn"])
        pair[reader] = good
        condition = json.loads(r["params"])
        tags = [label, label + "/type=" + r["trace"].split("-")[0]]
        if "stress" not in label:
            tags += [label + "/" + k + "=" + str(v) for k, v in condition.items()]
            if mode == "impact":
                tags.append(f"{label}/gap={condition['gap']}/leak={condition['leak']}")
        d = {
            "n": 1,
            "exact": int(good),
            "energy": float(r["energy_uJ"]),
            "onlyReader": int(good and not pair["defaultA"]),
            "onlyA": int(pair["defaultA"] and not good),
        }
        for k in ["fp", "fn", "held", "late", "tp", "wakes"]:
            d[k] = int(r[k])
        for tag in tags:
            totals[(mode, tag, reader)].update(d)
        if len(pair) == 5:
            pair = {}
        rows += 1
    assert not pair and rows == 5 * len(jobs)
    assert len(jobs) == sum(i["n"] for i in status["inputs"].values()) == 47520
    count = len(totals)
    for r in read(folder / "final.csv"):
        t = totals.pop((r["mode"], r["key"], r["id"]))
        for n, v in t.items():
            assert math.isclose(float(r[n]), v, rel_tol=1e-10, abs_tol=1e-10), (n, v, r)
        assert int(r["miss"]) == t["fn"] + t["late"]
        assert int(r["loss"]) == t["fn"] + t["late"] + t["fp"] + t["held"]
        assert math.isclose(float(r["rate"]), t["exact"] / t["n"])
        assert math.isclose(float(r["mean"]), t["energy"] / t["n"])
        for wake in cfg["wakeEnergySensitivity"]:
            avg = (t["energy"] + (wake - cfg["cost"]["wake"]) * t["wakes"]) / t["n"]
            assert math.isclose(avg, float(r["mean_at_" + str(wake)]), abs_tol=1e-9)
    assert not totals
    print(
        json.dumps(
            {
                "records": len(jobs),
                "evaluations": rows,
                "reconciled_groups": count,
                "ledger_sha256": hashlib.sha256(ledger.read_bytes()).hexdigest(),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    reconcile(Path(sys.argv[2]) if len(sys.argv) > 2 else REPORT, Path(sys.argv[1]))
