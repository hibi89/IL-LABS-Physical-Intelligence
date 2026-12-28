import os

for key in (
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "OMP_NUM_THREADS",
    "BLIS_NUM_THREADS",
):
    os.environ[key] = "1"

import argparse, csv, json, platform, subprocess, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
import numpy as np
import psutil
from . import data, evaluate as ev
from .replay import report, checksum, digest


def run(preset, out):
    if subprocess.check_output(
        ["git", "status", "--porcelain", "--", "src", "tests", "configs", "docs"]
    ):
        raise ValueError("commit sources first")
    out.mkdir(parents=True, exist_ok=False)
    cfg = ev.CFG[preset]
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    meta = dict(
        run_id=out.name,
        sha=sha,
        kst=datetime.now(timezone(timedelta(hours=9))).isoformat(),
        command="python -m src.qia.run " + " ".join(sys.argv[1:]),
        preset=preset,
        config=ev.CFG,
        python=platform.python_version(),
        numpy=np.__version__,
        os=platform.platform(),
        cpu=platform.processor(),
        threads=1,
        psutil=psutil.__version__,
        inputs={},
        files={},
    )
    episodes = {}
    for seed in cfg["seeds"]:
        ids, x = data.sample(seed, cfg["sizes"])
        meta["inputs"][str(seed)] = digest(x.tobytes())
        episodes[seed] = (ids, data.labels(x))
        ev.once(seed, cfg["sizes"], "fifo", None)
        for name, s in ev.jobs():
            if "-" in name and s is None:
                ev.circuit(x, name, True)
    print("FIFO and state checks PASS", flush=True)
    with (out / "predictions.csv").open("w", newline="") as a, (out / "costs.csv").open(
        "w", newline=""
    ) as b:
        pred, cost = csv.writer(a), csv.writer(b)
        pred.writerow("seed split row_id task method shots truth pred".split())
        cost.writerow(
            ["seed", "method", "shots"]
            + [k + "_ns" for k in ev.STAGES]
            + [
                "array_bytes",
                "method_peak_bytes",
                "preparations",
                "inputs",
                "ridge",
                "raw_ns",
            ]
        )
        for name, s in ev.jobs():
            print(name, s, flush=True)
            peak, rows = json.loads(
                subprocess.check_output(
                    [
                        sys.executable,
                        "-B",
                        "-m",
                        "src.qia.evaluate",
                        json.dumps([preset, name, s]),
                    ]
                )
            )
            for seed, yhat, t, size, pen, raw in rows:
                ids, y = episodes[seed]
                key = json.dumps(s)
                cost.writerow(
                    [
                        seed,
                        name,
                        key,
                        *t,
                        size,
                        peak,
                        s or 0,
                        16 * (s or 0),
                        json.dumps(pen),
                        json.dumps(raw),
                    ]
                )
                for i, yp in enumerate(yhat, -len(yhat)):
                    for j, task in enumerate(data.TASKS):
                        pred.writerow(
                            [seed, "test", ids[i], task, name, key, y[i, j], yp[j]]
                        )
    meta["files"] = {f: checksum(out / f) for f in ("predictions.csv", "costs.csv")}
    (out / "manifest.json").write_text(
        json.dumps(meta, indent=2) + "\n", encoding="utf8"
    )
    (out / "summary.md").write_text(report(out), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--preset", choices=["smoke", "qia01"], required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    run(args.preset, args.out)
