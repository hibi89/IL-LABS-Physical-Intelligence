"""PD44. Compare FULL commits using the same captured measurement input."""

import argparse, json, os, subprocess, sys, tempfile, time, hashlib, struct, sqlite3
from pathlib import Path
from .measurement_log import Observations
from .observe_arm import experiment, Probe, layout, inputs, material, EMPTY, check, save


class Replay(Observations):
    def __init__(self, path, mode):
        super().__init__(path, "pd44", True)
        check(mode in ("wal", "delete"))
        check(self.db.execute("PRAGMA journal_mode=" + mode).fetchone() == (mode,))
        check(self.db.execute("PRAGMA synchronous").fetchone() == (2,))


def worker(path, mode, trace):
    log = Replay(path, mode)
    for s, k, v in trace[:16]:
        log.read(s, k, bytes.fromhex(v))
    s, k, v = trace[16]
    log.db.execute("BEGIN IMMEDIATE")
    log.db.execute("INSERT INTO raw VALUES(?,?,?,?)", (s, k, bytes.fromhex(v), 0))
    os._exit(44)


def load_trace(path):
    db = sqlite3.connect(path)
    try:
        # The acquisition order is the initial prefix, then the remeasured
        # prefix of the resumed stream, then all newly acquired observations.
        first = db.execute(
            "SELECT stream,sample,value FROM raw ORDER BY rowid"
        ).fetchall()
        again = db.execute(
            "SELECT stream,sample,value FROM repeat ORDER BY rowid"
        ).fetchall()
        check(len(again) > 0)
        split = 1 + max(i for i, r in enumerate(first) if r[:2] == again[-1][:2])
        check(
            [r[:2] for r in first[split - len(again) : split]] == [r[:2] for r in again]
        )
        trace = first[:split] + again + first[split:]
        return [(s, k, v.hex()) for s, k, v in trace], {(s, k): v for s, k, v in first}
    finally:
        db.close()


def bench(folder, mode, trace, expected):
    folder.mkdir()
    path = folder / "meter.db"
    log = Replay(path, mode)
    latencies = []
    start = time.perf_counter_ns()
    for s, k, v in trace:
        data = bytes.fromhex(v)
        t = time.perf_counter_ns()
        actual = log.read(s, k, data)
        latencies.append(time.perf_counter_ns() - t)
        check(actual == expected[s, k])
    size = sum(f.stat().st_size for f in folder.iterdir())
    log.close()
    elapsed = time.perf_counter_ns() - start
    latencies.sort()
    return dict(
        mode=mode,
        elapsed=elapsed,
        median=latencies[len(trace) // 2],
        p95=latencies[(95 * len(trace) + 99) // 100 - 1],
        worst=max(latencies),
        open_bytes=size,
        closed_bytes=path.stat().st_size,
    )


def study(build):
    fw = layout(build / "pd42.elf")
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        folder = Path(tmp)
        p = folder / "data"
        material(p)
        streams = inputs(p, (1, b"pd42"))[0]
        cold = Probe(fw, streams, {}, EMPTY)
        check(cold.measure()["end"] == [4, 3, 2059, 1])
        log = folder / "original.db"
        r, _ = experiment(fw, streams, cold.checkpoint, 4207, 1e8, cold.learner(), log)
        trace, expected = load_trace(log)
        check(len(trace) == r["total"] + r["reused"])
        runs = []
        for i, mode in enumerate(["delete", "wal", "wal", "delete"]):
            t = bench(folder / str(i), mode, trace, expected)
            print(t, flush=True)
            runs.append(t)
        payload = json.dumps(trace)
        for mode in ["delete", "wal"]:
            path = folder / (mode + ".db")
            proc = subprocess.run(
                [sys.executable, "-m", "src.log_cost", str(path), "--worker", mode],
                text=True,
                input=payload,
            )
            check(proc.returncode == 44)
            d = Observations(path, "pd44")
            try:
                actual = d.db.execute(
                    "SELECT stream,sample,value FROM raw ORDER BY rowid"
                ).fetchall()
                check(actual == [(s, k, bytes.fromhex(v)) for s, k, v in trace[:16]])
            finally:
                d.close()
        return dict(
            case=r,
            trace=hashlib.sha256(payload.encode()).hexdigest(),
            operations=len(trace),
            recovered=[16, 16],
        ), dict(ns=runs)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("path", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    g.add_argument("--worker", choices=["delete", "wal"])
    a = p.parse_args()
    if a.worker:
        worker(a.path, a.worker, json.load(sys.stdin))
    r, t = study(a.path)
    if a.out:
        save(a.out, r, t)
    else:
        check(r == json.loads((a.replay / "run.json").read_text()))
