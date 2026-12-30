"""PD-11: two decaying voltages and two comparator bits."""

import argparse, json, subprocess
from pathlib import Path
import numpy as np
from .pulse import make


def detect(x, threshold):
    peaks = np.flatnonzero((x >= threshold) | (x < -6144))
    for p in np.split(peaks, np.flatnonzero(np.diff(peaks) > 15) + 1):
        if not len(p):
            continue
        l, r = int(p[0]), int(p[-1])
        ok = (
            len(p) == 2
            and r - l in (3, 4, 5, 11, 12, 13)
            and r + 15 < len(x)
            and np.max(np.abs(x[max(0, r - 23) : r + 1].astype(int))) <= 6144
        )
        yield l, r, bool(ok)


def compare(x, l, r, chip, noise):
    clock, hold, a, b, z1, z2 = chip
    gap = r - l
    time = np.exp(-gap / clock) - np.exp(-1) + z1 + noise[0]
    amp = (a * x[l] * np.exp(-gap / hold) - b * x[r]) / 4096 + z2 + noise[1]
    return np.where(
        (abs(time) <= 0.05) | (abs(amp) <= 0.08), -1, 2 * (time < 0) + (amp > 0)
    )


def trial(seed, threshold):
    rng = np.random.default_rng(seed + 7000)
    chip = [
        *(rng.uniform(0.95, 1.05, 4) * [8, 256, 1, 1]),
        *rng.uniform(-0.015, 0.015, 2),
    ]
    noise = rng.normal(0, 0.005, (2, 512))
    bg = np.rint(rng.normal(0, 0.07, 24576) * 4096).astype(np.int16)
    background = list(detect(bg, threshold))
    rows = []
    for damage in [False, True]:
        x, y, kind, _ = make(seed, damage)
        events = list(detect(x, threshold))
        starts, ends, ok = map(np.array, zip(*events))
        ids = starts // 48
        valid = ids[ok]
        l, r = starts[ok], ends[ok]
        classical = 2 * (r - l >= 8) + (x[l] > x[r])
        p = compare(x, l, r, chip, noise[:, valid])
        final = np.where(p < 0, classical, p)
        rows.append(
            dict(
                seed=seed,
                threshold=threshold,
                damage=damage,
                missing=int(512 - len(np.unique(ids))),
                extra=int(len(ids) - len(np.unique(ids))),
                cross=int((ids != ends // 48).sum()),
                false_review=int(((kind[ids] == 0) & ~ok).sum()),
                unsafe=int((kind[valid] != 0).sum()),
                review=int((~ok).sum()),
                direct_wrong=int((classical != y[valid]).sum()),
                wrong=int((final != y[valid]).sum()),
                cpu=int((p < 0).sum()),
                bg_accept=sum(int(v) for _, _, v in background),
                bg_review=sum(int(not v) for _, _, v in background),
                events=[list(event) for event in events],
                choices=p.tolist(),
            )
        )
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--replay", type=Path)
    args = parser.parse_args()
    rows = [
        row
        for s in [*range(1501, 1506), *range(1601, 1611)]
        for t in [1434, 1147]
        for row in trial(s, t)
    ]
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        (args.out / "run.json").write_text(json.dumps(rows) + "\n")
        (args.out / "manifest.json").write_text(
            json.dumps(
                dict(
                    source=subprocess.check_output(
                        ["git", "rev-parse", "HEAD"], text=True
                    ).strip(),
                    numpy=np.__version__,
                )
            )
            + "\n"
        )
    elif json.loads((args.replay / "run.json").read_text()) != rows:
        raise ValueError("replay")
    for new in [False, True]:
        for t in [1434, 1147]:
            for d in [False, True]:
                a = [
                    r
                    for r in rows
                    if (r["seed"] >= 1601) == new
                    and r["threshold"] == t
                    and r["damage"] == d
                ]
                print(
                    new,
                    t,
                    d,
                    [
                        sum(r[k] for r in a)
                        for k in "missing extra cross false_review unsafe review direct_wrong wrong cpu bg_accept bg_review".split()
                    ],
                    max(r["cpu"] for r in a),
                )
