import argparse
import json
import subprocess
from pathlib import Path
from .run import inputs, digest
from .model import compute, dataset, CFG
from .replay import reference, require
import numpy as np
from time import perf_counter_ns
from statistics import median
import psutil
import platform
from datetime import datetime, timezone, timedelta

SEEDS = [101, 103, 107, 109, 113]
METHODS = ["cdf", "race", "scaled", "fast_race"]


def trial(x, w, seed, m):
    if m in ("cdf", "race"):
        y, _, t, _ = compute(x, w, seed, m, 1)
        return y, t[-1]
    start = perf_counter_ns()
    rates = np.exp(x @ w.T / 8)
    rng = np.random.Generator(np.random.PCG64([seed, 2]))
    if m == "scaled":
        a, b, c, d = rates.T
        ab = a + b
        abc = ab + c
        u = rng.random(len(x)) * (abc + d)
        y = (u >= a).astype(np.uint8) + (u >= ab) + (u >= abc)
    elif m == "fast_race":
        y = (rng.standard_exponential(rates.shape) / rates).argmin(1).astype(np.uint8)
    else:
        raise ValueError(m)
    return y, perf_counter_ns() - start


def order(seed):
    rng = np.random.Generator(np.random.PCG64([seed, 3]))
    return [rng.permutation(METHODS).tolist() for _ in range(20)]


def generate(path):
    require(
        not subprocess.check_output(
            ["git", "status", "--porcelain", "--", "src", "tests", "docs", "configs"]
        ),
        "dirty",
    )
    path.mkdir(parents=True, exist_ok=False)
    records = {}
    outputs = {}
    for seed in SEEDS:
        x, w = dataset("evidence", seed)
        for m in METHODS:
            outputs[f"{seed}-{m}"] = trial(x, w, seed, m)[0]
        times = []
        for sequence in order(seed):
            row = {}
            for m in sequence:
                y, t = trial(x, w, seed, m)
                require(np.array_equal(y, outputs[f"{seed}-{m}"]), "unstable")
                row[m] = t
            times.append(row)
        records[str(seed)] = dict(input=inputs("evidence", seed), ns=times)
    file = path / "outputs.npz"
    np.savez_compressed(file, **outputs)
    meta = dict(
        source=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        kst=datetime.now(timezone(timedelta(hours=9))).isoformat(),
        cpu=platform.processor(),
        system=platform.platform(),
        threads=1,
        python=platform.python_version(),
        numpy=np.__version__,
        psutil=psutil.__version__,
        sha256=digest(file.read_bytes()),
        records=records,
    )
    (path / "manifest.json").write_text(
        json.dumps(meta, indent=2) + "\n", encoding="utf8"
    )
    (path / "summary.md").write_text(summary(path), encoding="utf8")


def summary(path):
    meta = json.loads((path / "manifest.json").read_text())
    file = path / "outputs.npz"
    require(digest(file.read_bytes()) == meta["sha256"], "checksum")
    lines = [
        "# QIA-02-R · 새 입력에서 한 번 뽑기",
        "",
        "시드별 20회 중앙값, 4,096행 전체 ms. TV는 정규화 생략 경로 순서다.",
        "",
        "|시드|cdf|race|scaled|fast_race|scaled TV|fast_race TV|",
        "|---|---|---|---|---|---|---|",
    ]
    times = []
    errs = []
    with np.load(file, allow_pickle=False) as outputs:
        require(
            set(outputs.files) == {f"{k}-{m}" for k in SEEDS for m in METHODS}, "keys"
        )
        require(list(meta["records"]) == list(map(str, SEEDS)), "seeds")
        for seed in SEEDS:
            rec = meta["records"][str(seed)]
            require([list(r) for r in rec["ns"]] == order(seed), "order")
            require(rec["input"] == inputs("evidence", seed), "input")
            x, w, _, p = reference("evidence", seed)
            ts = []
            tv = []
            for m in METHODS:
                y = outputs[f"{seed}-{m}"]
                require(np.array_equal(y, trial(x, w, seed, m)[0]), m)
                raw = [r[m] for r in rec["ns"]]
                require(min(raw) > 0, "time")
                ts.append(median(raw) / 1e6)
                n = CFG["repeats"]
                freq = np.eye(4)[y].reshape(-1, n, 4).mean(1)
                tv.append(float(abs(freq - p[::n]).sum(1).mean() / 2))
            for a, b in (("cdf", "scaled"), ("race", "fast_race")):
                require(
                    np.array_equal(outputs[f"{seed}-{a}"], outputs[f"{seed}-{b}"]),
                    "pair",
                )
            times.append(ts)
            errs.extend(tv)
            lines.append(f"|{seed}|" + "|".join(f"{i:.6f}" for i in ts + tv[2:]) + "|")
    lines.append(
        "|중앙값|" + "|".join(f"{median(i):.6f}" for i in zip(*times)) + "|—|—|"
    )
    winner = "일관된 우위 없음"
    for i, j in ((2, 3), (3, 2)):
        if max(errs) <= 0.1 and all(row[i] < row[j] for row in times):
            winner = METHODS[i] + " 속도 우위"
    lines += [
        "",
        winner
        + ". 동일 난수 경로별 번호 일치. 메모리 분리 측정은 하지 않아 도입 보류.",
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--run", type=Path)
    args = parser.parse_args()
    if args.out:
        generate(args.out)
    else:
        require(
            summary(args.run) == (args.run / "summary.md").read_text(encoding="utf8"),
            "summary",
        )
        print("PASS", args.run)
