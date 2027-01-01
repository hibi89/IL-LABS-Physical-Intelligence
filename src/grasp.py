"""PD116, point-mass pinch grasp. SI units."""

import hashlib
import json
import sys
import time
from pathlib import Path
import numpy as np
from numba import njit

ROOT = Path("reports/pd116-v1")


@njit
def grasp(n, seed, mass, mu, delay):
    np.random.seed(seed)
    x = np.zeros(n)
    decisions = np.zeros(1000, np.bool_)
    speed = distance = 0.0
    target = force = 6.0
    edges = 0
    fallen = False
    for i in range(1000):
        common = np.random.normal(0.0, 0.001)
        total = 0.0
        for j in range(n):
            x[j] += (1.0 - np.exp(-0.5)) * (speed - x[j])
            total += x[j] + common + np.random.normal(0.0, 0.008)
        decisions[i] = total / n > 0.005
        if decisions[i] != (i > 0 and decisions[i - 1]):
            edges += 1
        if delay >= 0 and i >= delay and decisions[i - delay]:
            target = min(16.0, target + 0.4)
        force += (1.0 - np.exp(-1.0 / 12)) * (target - force)
        if not fallen:
            friction = (0.6 if i < 200 else mu) * force
            speed = max(0.0, speed + 0.001 * (9.81 - friction / mass))
            distance += speed * 0.001
            fallen = distance >= 0.02
    return not fallen and speed < 0.001, fallen, distance, force, edges


def run():
    rows = []
    for seed in range(11601, 11801):
        rng = np.random.default_rng(seed)
        m, mu = rng.uniform(0.1, 0.35), rng.uniform(0.15, 0.6)
        row = dict(seed=seed, mass=m, mu=mu)
        for name, d in [("fixed", -1), ("central", 0), ("delayed", 10), ("local", 0)]:
            row[name] = grasp(64, seed, m, mu, d)
        assert row["local"] == row["central"]
        rows.append(row)
    times = {}
    for n in (64, 1024, 4096, 16384):
        times[n] = []
        for seed in range(11901, 11906):
            start = time.perf_counter()
            grasp(n, seed, 0.25, 0.3, 0)
            times[n].append(time.perf_counter() - start)
        print(n, np.median(times[n]), max(times[n]), flush=True)
    for name in ("fixed", "central", "delayed", "local"):
        a = np.array([r[name] for r in rows])
        print(
            name,
            a[:, :2].sum(0),
            a[:, 3:].mean(0),
            sum(r[name][0] and r["mass"] * 9.81 > 6 * r["mu"] for r in rows),
        )
    print(
        "slip",
        sum(r["mass"] * 9.81 > 6 * r["mu"] for r in rows),
        "over",
        sum(r["mass"] * 9.81 > 16 * r["mu"] for r in rows),
    )
    data = json.dumps(
        dict(
            source=hashlib.sha256(Path(__file__).read_text().encode()).hexdigest(),
            rows=rows,
        ),
        indent=2,
    )
    if sys.argv[1] == "--replay":
        assert data == (ROOT / "run.json").read_text()
        print("replay matched")
    elif sys.argv[1] == "--out":
        ROOT.mkdir()
        (ROOT / "run.json").write_text(data)
        (ROOT / "seconds.json").write_text(json.dumps(times, indent=2))


if __name__ == "__main__":
    run()
