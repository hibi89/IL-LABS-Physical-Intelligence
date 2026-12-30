"""Independent offline oracle and host conformance check for PD-05."""

from .adapt import K, program, stats, weights
from .device import signals, decide, arrivals
import numpy as np
import argparse, json, platform, subprocess
from pathlib import Path

Q = (0, 1, 4, 16)


def make(seed, damage):
    x, y = signals(seed, 512)
    x += np.random.default_rng(seed + 4000).normal(0, 0.025, x.shape)
    rng = np.random.default_rng(seed + 5000)
    kind = rng.permutation(np.arange(512) % 4) if damage else np.zeros(512, int)
    records = np.pad(x, ((0, 0), (0, 24)))
    first = x[:, :23].argmax(1)
    left = first + 48 * np.arange(len(y))
    records[(kind == 1) | (kind == 3), 23] = 0
    records[kind == 2, 21] = 0.72
    mask = kind == 3
    records[mask, first[mask] + 7] = 0.72
    return np.rint(records.flatten() * 4096).astype(np.int16), y, kind, left


def hardware(seed):
    gain = np.random.default_rng(seed + 1000).uniform(0.95, 1.05, (2, 16, 4))
    readings = gain + np.random.default_rng(seed + 2000).normal(0, 0.005, gain.shape)
    w = program(weights(stats(501, 1024)), readings)
    return w, gain


def greedy(x):
    pending = None
    result = []
    for i in np.flatnonzero(x >= 1434):
        if pending is None or i - pending > 15:
            pending = i
        elif i - pending >= 2:
            result.append((int(pending), int(i)))
            pending = None
    return result


def groups(x):
    peaks = np.flatnonzero((x >= 1434) | (x < -6144))
    padded = np.pad(x.astype(int), (23, 0))
    rows = []
    for g in np.split(peaks, np.flatnonzero(np.diff(peaks) > 15) + 1):
        if not len(g):
            continue
        start, end = int(g[0]), int(g[-1])
        clipped = np.any(np.abs(x[g].astype(int)) > 6144)
        if len(g) > 1:
            clipped |= np.any(abs(padded[g[1] : g[1] + 24]) > 6144)
        reason = 0
        if end + 15 >= len(x):
            reason = 3
        elif clipped:
            reason = 4
        elif len(g) != 2:
            reason = 1
        elif end - start not in (3, 4, 5, 11, 12, 13):
            reason = 2
        rows.append([start, end, min(end + 15, len(x)), reason])
    return rows


def oracle(x, model, q):
    w, gain = model
    rows = groups(x)
    valid = [i for i, r in enumerate(rows) if not r[3]]
    output = [r + [-1] * 6 for r in rows]
    if not valid:
        return output
    ends = np.array([rows[i][1] for i in valid])
    windows = np.pad(x, (23, 0))[ends[:, None] + np.arange(24)] / 4096
    times = arrivals(windows @ K, w, gain)
    if q:
        times = np.rint(times * 4 / q) * q / 4
    choices = decide(times, 2)
    for i, t, a in zip(valid, times, choices):
        l, r, _, _ = rows[i]
        if not np.isfinite(t).all() or np.max(t) >= 4e8:
            output[i][3] = 5
            continue
        b = int(a) if a >= 0 else 2 * int(r - l >= 8) + int(x[l] > x[r])
        ticks = (t * 4 / q).astype(int).tolist() if q else t.round(9).tolist()
        output[i][4:] = [int(a), b, *ticks]
    return output


def host(exe, x, model, q):
    w, g = model
    net = np.maximum(w[:-1], 0) * g[0] - np.maximum(-w[:-1], 0) * g[1]
    params = np.r_[K[-2], net.ravel(), 4 + w[-1]]
    inp = (
        str(q)
        + " "
        + " ".join(map(str, params.tolist()))
        + " "
        + " ".join(map(str, x.tolist()))
    )
    result = subprocess.run(
        [str(exe.resolve())],
        input=inp,
        text=True,
        capture_output=True,
        check=True,
        timeout=30,
    )
    return [
        list(map(int, r.split())) for r in result.stdout.splitlines()
    ], result.stderr.strip()


def run(seed, damage, exe):
    x, y, kind, left = make(seed, damage)
    model = hardware(seed)
    expected = {(int(l), 48 * i + 23) for i, l in enumerate(left) if not kind[i]}
    prev = greedy(x)
    rows = groups(x)
    fresh = [(a, b) for a, b, _, reason in rows if not reason]

    def score(pairs):
        return dict(
            kept=len(expected.intersection(pairs)), bad=len(set(pairs) - expected)
        )

    record = dict(
        seed=seed,
        damage=damage,
        kind=kind.tolist(),
        truth=y.tolist(),
        old=score(prev),
        new=score(fresh),
        review=len(rows) - len(fresh),
        outputs={},
        metrics={},
    )
    for q in Q:
        events = oracle(x, model, q)
        if exe and q:
            c, sz = host(exe, x, model, q)
            if c != events:
                raise ValueError(
                    (
                        seed,
                        damage,
                        q,
                        "C mismatch",
                        next(
                            ((a, b) for a, b in zip(c, events) if a != b),
                            [len(c), len(events)],
                        ),
                    )
                )
        record["outputs"][str(q)] = events
        if not damage:
            if set(fresh) != expected:
                raise ValueError("clean detection")
            first, final = np.array([r[4:6] for r in events]).T
            record["metrics"][str(q)] = dict(
                wrong=int(((first >= 0) & (first != y)).sum()),
                held=int((first < 0).sum()),
                final=int((final != y).sum()),
                direct=int(
                    sum(
                        (2 * int(r - l >= 8) + int(x[l] > x[r])) != y[i]
                        for i, (l, r) in enumerate(fresh)
                    )
                ),
            )
    return record


def result(records):
    clean = [r for r in records if not r["damage"]]
    damaged = [r for r in records if r["damage"]]
    allowed = []
    for q in ("1", "4", "16"):
        if all(
            r["metrics"][q]["wrong"] <= r["metrics"]["0"]["wrong"]
            and r["metrics"][q]["held"] <= 0.15 * 512
            for r in clean
        ):
            allowed.append(int(q) / 4)
    return dict(
        detection=all(
            r["new"]["kept"] == 128 and r["new"]["bad"] < r["old"]["bad"]
            for r in damaged
        ),
        old_bad=sum(r["old"]["bad"] for r in damaged),
        new_bad=sum(r["new"]["bad"] for r in damaged),
        held_groups=sum(r["review"] for r in damaged),
        coarsest=max(allowed, default=None),
        total={
            str(q): {
                k: sum(r["metrics"][str(q)][k] for r in clean)
                for k in ("wrong", "held", "final", "direct")
            }
            for q in Q
        },
    )


def main():
    p = argparse.ArgumentParser()
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--replay", type=Path)
    p.add_argument("--host", type=Path)
    a = p.parse_args()
    if a.out and not a.host:
        p.error("native host required to record")
    records = [run(s, d, a.host) for s in range(1101, 1106) for d in (False, True)]
    summary = result(records)
    print(summary)
    if a.out:
        a.out.mkdir(parents=True, exist_ok=False)
        meta = dict(
            source=subprocess.check_output(
                ["git", "rev-parse", "HEAD"], text=True
            ).strip(),
            python=platform.python_version(),
            numpy=np.__version__,
            native=host(a.host, np.zeros(4, dtype=np.int16), hardware(1101), 4)[1],
        )
        for name, data in [("rows", records), ("summary", summary), ("manifest", meta)]:
            (a.out / (name + ".json")).write_text(
                json.dumps(data, allow_nan=False) + "\n"
            )
    else:
        for name, data in [("rows", records), ("summary", summary)]:
            if json.loads((a.replay / (name + ".json")).read_text()) != data:
                raise ValueError(name)
    print("PASS", "Python+C" if a.host else "Python only")


if __name__ == "__main__":
    main()
