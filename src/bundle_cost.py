"""PD59. Feed the measured storage envelope back through the firmware."""

import json, tempfile
from pathlib import Path
from .bundle_arm import File, run, setup, main, check, split
from .signal_tape import COUNTS


class Separate(File):
    def append(self, body):
        first = None
        for piece in split(body):
            offset = super().append(piece)
            if first is None:
                first = offset
        return first


def clock(timing, cold, stress):
    delays = iter(max(a, b) for a, b in zip(*timing, strict=True))
    opening = next(delays)
    barriers = []
    sample = [None] * 4
    if cold:
        barriers.append(next(delays))
    for s in range(0 if cold else 2, 4):
        header = next(delays)
        groups = [[16, next(delays)] for _ in range(COUNTS[s] // 16)]
        if stress and s == 2:
            groups[3][1] = 36414500
        sample[s] = dict(header=header, groups=groups)
        barriers.extend(next(delays) for _ in range(2 if s < 2 else 1))
    check(next(delays, None) is None)
    return sample, [(n + 9) // 10 for n in barriers], (opening + 9) // 10


def study(build):
    timing = json.loads(Path("reports/pd57-v1/timing.json").read_text())
    runs = {}
    measured = {}
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        folder = Path(tmp)
        _, sources, base, truth = setup(build, folder)
        for policy in ("joint", "split", "stress"):
            for name, cap in (
                [("cell", 48), ("cell", 160)]
                if policy == "stress"
                else [("cell", 48), ("direct", 48), ("cold", 48)]
            ):
                key = f"{policy}_{name}_{cap}"
                dest = folder / key
                dest.mkdir()
                cold = name == "cold"
                sample, trace, opening = clock(
                    timing["cold" if cold else "cell"][
                        "split" if policy == "split" else "joint"
                    ],
                    cold,
                    policy == "stress",
                )
                r, t = run(
                    dest,
                    build,
                    sources,
                    base,
                    truth,
                    name,
                    sample,
                    trace,
                    capacity=cap,
                    factory=Separate if policy == "split" else File,
                )
                r.update(opening=opening, finish=r["elapsed"] + opening)
                check(r["writes"] == len(t["initial"]))
                if r["end"][0] == 4:
                    check(len(trace) == len(r["barriers"]))
                runs[key], measured[key] = r, t
    return runs, measured


if __name__ == "__main__":
    main(study)
