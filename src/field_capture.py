"""Freeze ARM outputs separately from queue sweeps."""

from pathlib import Path
import argparse, json, hashlib, subprocess
import numpy as np
from .field_arm import Reader
from .field_input import PATTERNS, generate, ft


def capture(path):
    reader = Reader(path)
    x = np.vstack([generate(i, 240, "drift", False)[3] for i in range(10901, 10906)])
    counts = reader.profile(x)
    print([(len(a), min(a), max(a)) for a in counts], flush=True)
    # Remove profiling callbacks before full-stream execution.
    reader = Reader(path)
    result = dict(arm=reader.meta, counts=counts)
    for base in (11001, 11101):
        traces = {}
        for pat in PATTERNS:
            items = []
            for seed in range(base, base + 5):
                for case in ft.CASES:
                    for single in (False, True):
                        times, y, at, x, n, warm, clip = generate(
                            seed, pat, case, single
                        )
                        out = reader.execute(x)
                        ref = reader.reference(x)
                        items.append(
                            dict(
                                seed=seed,
                                case=case,
                                single=single,
                                times=times.tolist(),
                                y=y.tolist(),
                                at=at.tolist(),
                                out=out.tolist(),
                                n=n,
                                warm=warm,
                                clip=clip,
                                diff=int((out != ref).sum()),
                                sha=hashlib.sha256(x.tobytes()).hexdigest(),
                            )
                        )
            traces[str(pat)] = items
            print(base, pat, sum(a["diff"] for a in items), flush=True)
        result[str(base)] = traces
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("elf", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = p.parse_args()
    data = capture(a.elf)
    if a.out:
        a.out.mkdir()
        (a.out / "capture.json").write_text(json.dumps(data) + "\n")
        (a.out / "source.txt").write_text(
            subprocess.check_output(["git", "rev-parse", "HEAD"], text=True)
        )
    else:
        assert data == json.loads((a.replay / "capture.json").read_text())
