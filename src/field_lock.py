"""PD102. Trigger holdoff study on separate streams and forced long CPU paths."""

import json, argparse
from pathlib import Path
from .field_capture import Reader, generate, PATTERNS, ft, np, hashlib
from .field_queue import accuracy, prepare, evaluate, PROFILES


def collect(reader, base, pat, hold):
    items = []
    for seed in range(base, base + 5):
        for case in ft.CASES:
            for single in (False, True):
                t, y, at, x, n, warm, clip = generate(
                    seed, pat, case, single, hold=hold
                )
                out = reader.execute(x)
                items.append(
                    dict(
                        seed=seed,
                        case=case,
                        single=single,
                        times=t.tolist(),
                        y=y.tolist(),
                        at=at.tolist(),
                        out=out.tolist(),
                        n=n,
                        warm=warm,
                        clip=clip,
                        diff=int((out != reader.reference(x)).sum()),
                        sha=hashlib.sha256(x.tobytes()).hexdigest(),
                    )
                )
    return items


def rank(group):
    rows = [v for k, v in group.items() if k != "120"]
    return (
        sum(
            v["wrong"] > 0.01 * v["pair"] or v["false"] > 0.01 * v["single"]
            for v in rows
        ),
        -sum(v["correct"] for v in rows),
    )


def run(path):
    reader = Reader(path)
    pd = json.loads(Path("reports/pd101-v1/capture.json").read_text())
    assert pd["arm"] == reader.meta
    steps = np.array([max(q) for q in pd["counts"]])
    val = {}
    for hold in (21, 24, 26, 28, 30):
        val[str(hold)] = {
            str(p): accuracy(collect(reader, 11201, p, hold))
            for p in (120, 150, 180, 240, "burst")
        }
    selected = min(val, key=lambda i: (rank(val[i]), -int(i)))
    print("hold", selected, flush=True)
    test = {}
    for hold in sorted({selected, "30"}):
        test[hold] = {}
        for pat in PATTERNS:
            raw = collect(reader, 11301, pat, int(hold))
            rows = list(map(prepare, raw))
            records = {}
            for name, profile in PROFILES.items():
                for w, k in (
                    (0, 1),
                    (600, 2),
                    (700, 4),
                    (800, 6),
                    (600, 6),
                    (450, 2),
                    (700, 6),
                    (0, 0),
                ):
                    if k > profile[3]:
                        continue
                    policy = ("D" if k else "L", w, k or 1)
                    label = f"{name}/{w}/{k}"
                    records[label] = evaluate(rows, profile, policy, steps)
                    if name != "msi" and k in (1, 2, 4, 6):
                        records[label + "/long"] = evaluate(
                            rows, profile, policy, steps[[1, 1]]
                        )
            test[hold][str(pat)] = dict(
                accuracy=accuracy(raw),
                policies=records,
                digest=hashlib.sha256(
                    json.dumps(raw, sort_keys=True).encode()
                ).hexdigest(),
            )
        print(hold, flush=True)
    return dict(validation=val, selected=selected, test=test)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("elf", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = p.parse_args()
    r = run(a.elf)
    if a.out:
        ft.save(a.out, r, {})
    else:
        assert json.loads((a.replay / "run.json").read_text()) == r
