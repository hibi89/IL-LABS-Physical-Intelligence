"""PD103 fixed-policy verification under a slower external interface."""

import json, argparse
from pathlib import Path
import numpy as np
from .field_lock import (
    Reader,
    collect,
    prepare,
    evaluate,
    accuracy,
    PROFILES,
    PATTERNS,
    hashlib,
    ft,
)


from .field_input import generate


def run(path, paired=False, safe=False):
    reader = Reader(path)
    source = json.loads(Path("reports/pd101-v1/capture.json").read_text())
    if safe:
        reader = Reader(path, safe)
        counts = reader.profile(
            np.vstack(
                [generate(i, 240, "drift", False)[3] for i in range(10901, 10906)]
            )
        )
        reader = Reader(path, safe)
        source = dict(arm=reader.meta, counts=counts)
    assert reader.meta == source["arm"]
    steps = np.array([max(v) for v in source["counts"]])
    results = {}
    starts = (11601, 11701) if paired else (11401, 11501)
    for start in ((11801, 11901) if paired == 2 else starts):
        panel = {}
        for pattern in PATTERNS:
            raw = collect(reader, start, pattern, 30)
            rows = list(map(prepare, raw))
            grid = {}
            for profile in ("base", "slow"):
                for w, k in [
                    (0, 1),
                    (0, 0),
                    (520 if paired == 2 else 550, 4),
                    (600, 2),
                    (600, 6),
                    (700, 4),
                    (800, 6),
                ]:
                    policy = ("D" if k else "L", w, k or 1)
                    grid[f"{profile}/{w}/{k}"] = evaluate(
                        rows, PROFILES[profile], policy, steps, 24.2
                    )
                    if w in (520, 550):
                        grid[profile + "/long"] = evaluate(
                            rows, PROFILES[profile], policy, steps[[1, 1]], 24.2
                        )
            panel[str(pattern)] = dict(
                grid=grid,
                accuracy=accuracy(raw),
                digest=hashlib.sha256(
                    json.dumps(raw, sort_keys=True).encode()
                ).hexdigest(),
            )
        results[str(start)] = panel
        print(start, flush=True)
    if paired:
        return dict(panels=results, arm=reader.meta, counts=source["counts"])
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("elf", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    p.add_argument("--base", type=Path)
    p.add_argument("--final", action="store_true")
    a = p.parse_args()
    mode = 2 if a.final else 1
    if a.final and not a.base:
        p.error("--final needs --base")
    r = (
        dict(base=run(a.base, mode), safe=run(a.elf, mode, mode))
        if a.base
        else run(a.elf)
    )
    if a.out:
        ft.save(a.out, r, {})
    else:
        assert json.loads((a.replay / "run.json").read_text()) == r
