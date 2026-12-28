import os

for k in (
    "OPENBLAS_NUM_THREADS",
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "BLIS_NUM_THREADS",
):
    os.environ[k] = "1"
import argparse, hashlib, json, platform, subprocess, sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
import numpy as np
import psutil
from .model import CFG, compute, dataset, jobs, STAGES


def key(case, m, s):
    return f"{case}-{m}-{s}"


def digest(b):
    return hashlib.sha256(b).hexdigest()


def inputs(case, seed):
    x, w = dataset(case, seed)
    return digest(x.tobytes() + (b"" if w is None else w.tobytes()))


def worker(out, case, m, s):
    records = []
    arrays = {}
    for seed in CFG["seeds"]:
        x, w = dataset(case, seed)
        a, b, _, _ = compute(x, w, seed, m, s)
        times = []
        for _ in range(CFG["timings"]):
            y, v, t, size = compute(x, w, seed, m, s)
            if not np.array_equal(a, y) or not np.array_equal(b, v):
                raise ValueError("nondeterminism")
            times.append(t)
        arrays[str(seed)] = np.column_stack((y, v))
        records.append(dict(seed=seed, times=times, bytes=size))
    peak = getattr(psutil.Process().memory_info(), "peak_wset", None)
    file = out / (key(case, m, s) + ".npz")
    np.savez_compressed(file, **arrays)
    print(
        json.dumps(dict(peak=peak, records=records, sha256=digest(file.read_bytes())))
    )


def run(out):
    if subprocess.check_output(
        ["git", "status", "--porcelain", "--", "src", "tests", "configs", "docs"]
    ):
        raise ValueError("commit source first")
    out.mkdir(parents=True, exist_ok=False)
    meta = dict(
        source=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        kst=datetime.now(timezone(timedelta(hours=9))).isoformat(),
        command="python -m src.qia02.run" + " --out " + out.as_posix(),
        config=CFG,
        python=platform.python_version(),
        numpy=np.__version__,
        psutil=psutil.__version__,
        system=platform.platform(),
        cpu=platform.processor(),
        threads=1,
        stages_ns=STAGES,
        inputs={
            f"{case}-{seed}": inputs(case, seed)
            for case in ("known", "evidence")
            for seed in CFG["seeds"]
        },
        jobs={},
    )
    for case, m, s in jobs():
        name = key(case, m, s)
        print(name, flush=True)
        meta["jobs"][name] = json.loads(
            subprocess.check_output(
                [
                    sys.executable,
                    "-m",
                    "src.qia02.run",
                    "--out",
                    str(out),
                    "--job",
                    case,
                    m,
                    str(s),
                ]
            )
        )
    (out / "manifest.json").write_text(
        json.dumps(meta, indent=2) + "\n", encoding="utf8"
    )
    from .replay import build

    for file, body in build(out, False).items():
        (out / file).write_text(body, encoding="utf8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--job", nargs=3)
    args = parser.parse_args()
    if args.job:
        case, m, s = args.job
        if (case, m, int(s)) not in jobs() or (
            args.out / (key(case, m, int(s)) + ".npz")
        ).exists():
            raise ValueError("invalid or existing job")
        worker(args.out, case, m, int(s))
    else:
        run(args.out)
