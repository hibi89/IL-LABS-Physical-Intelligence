"""PD101 discrete event model; deadlines measured from the actual first pulse."""

import json, argparse
from pathlib import Path
from itertools import product
import numpy as np
from numba import njit

# MHz, cycles/insn, Stop wake us, FIFO, run and clock-on Sleep mW
PROFILES = {
    "base": (80, 1.5, 25, 8, 30, 8.88),
    "msi": (48, 1.5, 10, 8, 22.92, 5.64),
    "slow": (80, 2.5, 60, 8, 30, 8.88),
    "tiny": (80, 2.5, 60, 3, 30, 8.88),
}
WAKE = (0.05, 0.1, 0.5, 1.0, 2.0, 5.0, 10.0)


@njit
def service(ready, duration, timeout, limit, depth, wake):
    # A separate in-service register frees a FIFO slot at transfer start.
    end = np.full(len(ready), -1.0)
    q = np.empty(depth, np.int32)
    head = size = idx = calls = peak = 0
    now = active = 0.0
    while idx < len(ready) or size:
        if not size:
            threshold = ready[idx] + timeout
            if idx + limit <= len(ready):
                threshold = min(threshold, ready[idx + limit - 1])
            now = threshold + wake
            calls += 1
        while idx < len(ready) and ready[idx] <= now:
            if size < depth:
                q[(head + size) % depth] = idx
                size += 1
                peak = max(peak, size)
            idx += 1
        j = q[head]
        head = (head + 1) % depth
        size -= 1
        now += duration[j]
        active += duration[j]
        end[j] = now
        while idx < len(ready) and ready[idx] <= now:
            if size < depth:
                q[(head + size) % depth] = idx
                size += 1
                peak = max(peak, size)
            idx += 1
    return end, calls, active, now, peak


def prepare(d):
    t = np.array(d["times"], int)
    at = np.array(d["at"], int)
    z = np.array(d["out"], int)
    y = np.array(d["y"], int)
    idx = np.searchsorted(t, at + 3, side="right") - 1
    valid = (idx >= 0) & (at <= t[idx] + 16)
    multiplicity = np.bincount(idx[valid], minlength=len(t))
    single = d["single"]
    good = valid & (multiplicity[idx] == 1) & (z % 8 == y[idx]) & (z % 8 < 4)
    wrong = (z % 8 < 4) & (single | (~valid) | (z % 8 != y[idx]))
    origin = np.where(valid, t[idx], at) * 5
    start = (at * 5 + 95).astype(float)
    return (
        single,
        start,
        origin,
        z >= 8,
        good,
        wrong,
        (d["n"] + d["warm"]) * 5,
        d["warm"] * 5,
    )


def accuracy(rows):
    d = dict(
        pair=0,
        correct=0,
        wrong=0,
        missing=0,
        extra=0,
        held=0,
        single=0,
        false=0,
        clip=0,
        diff=0,
        second=0,
        detected=0,
    )
    for row in rows:
        single, start, origin, again, good, bad, *_ = prepare(row)
        d["diff"] += row["diff"]
        d["clip"] += row["clip"]
        if single:
            d["single"] += len(row["y"])
            d["false"] += int(bad.sum())
        else:
            t = np.array(row["times"])
            at = np.array(row["at"], int)
            i = np.searchsorted(t, at + 3, side="right") - 1
            valid = (i >= 0) & (at <= t[i] + 16)
            counts = np.bincount(i[valid], minlength=len(t))
            d["pair"] += len(t)
            d["detected"] += len(at)
            d["missing"] += int((counts == 0).sum())
            d["extra"] += int(np.maximum(counts - 1, 0).sum() + (~valid).sum())
            d["held"] += int((np.asarray(row["out"]) % 8 == 4).sum())
            d["second"] += int(again.sum())
            d["correct"] += int(good.sum())
            d["wrong"] += int(bad.sum())
    return d


def evaluate(rows, config, policy, steps, transfer=16):
    freq, cpi, wake, depth, run, sleep = config
    mode, wait, limit = policy
    light = mode == "L"
    wake = 1 if light else wake
    idle = sleep if light else 0.00492
    calls = lost = late = ok = peak = 0
    active = base = total = idle_cost = 0.0
    delays = []
    for single, ready, origin, again, good, bad, span, warm in rows:
        duration = transfer + (steps[again.astype(int)] * cpi + 160) / freq
        done, count, busy, last, occ = service(
            ready, duration, wait, limit, depth, wake
        )
        latency = done - origin
        present = done >= 0
        peak = max(peak, occ)
        lost += int((~present).sum())
        late += int(((latency > 1000) & present).sum())
        delays.append(latency[present])
        if single:
            continue
        ok += int((good & present & (latency <= 1000)).sum())
        elapsed = max(span, last + warm)
        stay = elapsed - busy - count * wake
        assert stay >= -1e-5
        # nJ at model supply, not battery input
        front = (
            elapsed * (0.3 + 0.012 + 0.020 + depth * 48 * 0.000005)
            + 3
            + len(ready) * 32.7
        )
        idle_cost += stay * idle
        base += front
        active += run * busy
        calls += count
        total += elapsed
    lat = np.concatenate(delays)
    return dict(
        calls=calls,
        peak=int(peak),
        lost=lost,
        late=late,
        ok=ok,
        p99=round(float(np.percentile(lat, 99)), 3) if lat.size else None,
        max=round(float(lat.max()), 3) if lat.size else None,
        active=round(active / 1000, 6),
        front=round(base / 1000, 6),
        idle=round(idle_cost / 1000, 6),
        ms=round(total / 1000, 5),
    )


def cost(v, label, w):
    return (
        v["active"]
        + v["front"]
        + v["idle"]
        + v["calls"] * (0.03 if label == "L" else w)
    ) / 3840


def best(tables, w):
    choices = set.intersection(*[set(t) for t in tables])
    return min(
        choices,
        key=lambda k: (
            sum(t[k]["lost"] + t[k]["late"] for t in tables),
            sum(cost(t[k], k, w) for t in tables),
            max(t[k]["max"] for t in tables),
            k,
        ),
    )


def sweep(data):
    result = {}
    steps = np.array([max(q) for q in data["counts"]])
    for seed in ("11001", "11101"):
        run = {}
        for pat, raw in data[seed].items():
            rows = list(map(prepare, raw))
            acc = accuracy(raw)
            d = {}
            for name, profile in PROFILES.items():
                table = {}
                for wait, limit in product(
                    (0, 150, 300, 450, 600, 700, 800), (1, 2, 3, 4, 6, 8)
                ):
                    if (
                        limit > profile[3]
                        or (not wait and limit != 1)
                        or (wait and limit == 1)
                    ):
                        continue
                    table[f"{wait}/{limit}"] = evaluate(
                        rows, profile, ("D", wait, limit), steps
                    )
                table["L"] = evaluate(rows, profile, ("L", 0, 1), steps)
                d[name] = table
            run[pat] = dict(accuracy=acc, grid=d)
        result[seed] = run
        if seed == "11001":
            result["choice"] = {
                str(w): {p: best([r["grid"]["base"]], w) for p, r in run.items()}
                for w in WAKE
            }
            result["all"] = {
                str(w): best([r["grid"]["base"] for r in run.values()], w) for w in WAKE
            }
            result["robust"] = {
                str(w): best([t for r in run.values() for t in r["grid"].values()], w)
                for w in WAKE
            }
        print(seed, flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    a = parser.parse_args()
    folder = Path("reports/pd101-v1")
    out = folder / "queue.json"
    result = sweep(json.loads((folder / "capture.json").read_text()))
    if a.check:
        assert json.loads(out.read_text()) == result
    else:
        with out.open("x") as f:
            json.dump(result, f)
            f.write("\n")
