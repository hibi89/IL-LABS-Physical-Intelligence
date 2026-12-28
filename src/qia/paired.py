"""Descriptive matched comparisons against each circuit's 128-shot baseline."""

import argparse
import csv
from pathlib import Path
from statistics import median

from . import replay


def rows(out):
    cfg, hits, _, _ = replay.metrics(out, False)
    for kind in ("base", "super"):
        baseline = kind + "-0.2-full"
        alternatives = [(kind + "-0.2-" + v, 128) for v in ("reset", "noCX", "noRZ")]
        alternatives += [(kind + "-" + g + "-full", 128) for g in ("0", "0.5")]
        alternatives += [(baseline, s) for s in (None, 32, 512)]
        for name, s in alternatives:
            diffs = []
            details = []
            for seed in cfg["seeds"]:
                a = hits[baseline, 128, seed][:, 2]
                b = hits[name, s, seed][:, 2]
                delta = 100 * (a.mean() - b.mean())
                diffs.append(delta)
                details.append(
                    [
                        kind,
                        name,
                        s or "null",
                        seed,
                        a.sum(),
                        b.sum(),
                        (a & ~b).sum(),
                        (b & ~a).sum(),
                        delta,
                    ]
                )
            for detail in details:
                yield detail + [median(diffs), min(diffs), max(diffs)]


def write(out, target):
    writer = csv.writer(target, lineterminator="\n")
    writer.writerow(
        "baseline_kind alternative shots seed base_correct alt_correct base_only alt_only delta_pp median_pp min_pp max_pp".split()
    )
    writer.writerows(rows(out))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    with args.out.open("x", newline="") as target:
        write(args.run, target)
