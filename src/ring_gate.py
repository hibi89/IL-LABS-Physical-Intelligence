"""PD107. Time-limited high threshold following a detected peak."""

from .ringdown import (
    Reader,
    Path,
    json,
    np,
    accuracy,
    collect,
    prepare,
    PROFILES,
    evaluate,
    ft,
    argparse,
)


def run(path):
    reader = Reader(path, 2)
    prior = json.loads(Path("reports/pd105-v1/run.json").read_text())["safe"]
    assert reader.meta == prior["arm"]
    steps = np.array([max(v) for v in prior["counts"]])
    val = {}
    ranks = []
    for h in (21, 22, 23):
        for e in (0.30, 0.36, 0.40, 0.44, 0.48):
            scores = [
                accuracy(collect(reader, 12301, g, "ring", True, h, True, e))
                for g in range(120, 181, 10)
            ]
            val[f"{h}/{e}"] = scores
            ranks.append(
                (
                    sum(
                        a["correct"] >= 3648 and a["wrong"] <= 38 and a["false"] <= 9
                        for a in scores
                    ),
                    sum(a["correct"] for a in scores),
                    -e,
                    h,
                )
            )
    _, _, neg, h = max(ranks)
    e = -neg
    print(ranks, h, e, flush=True)
    result = dict(val=val, hold=h, early=e, panels={})
    for seed in (12401, 12501):
        panel = {}
        for kind in ("ring", "plain", "shift"):
            controls = (
                [
                    ("old", False, 30, 0.30),
                    ("only", True, 30, 0.30),
                    ("both", True, 23, 0.30),
                ]
                if kind == "ring"
                else []
            )
            for tag, cancel, dead, level in controls + [
                ("gate", False, h, e),
                ("full", True, h, e),
            ]:
                label = kind + "-" + tag
                panel[label] = {}
                for gap in [*range(120, 181, 5), "dense"]:
                    raw = collect(reader, seed, gap, kind, cancel, dead, early=level)
                    a = accuracy(raw)
                    rows = list(map(prepare, raw))
                    grid = {}
                    for speed in ("base", "slow"):
                        for w, l in [(520, 4), (300, 3), (150, 2), (0, 1)]:
                            v = evaluate(
                                rows, PROFILES[speed], ("D", w, l), steps, 24.2
                            )
                            v["replica"] = (
                                round(0.1 * v["ms"] + 0.003 * 30, 6) if cancel else 0.0
                            )
                            v["gate"] = (
                                round(0.01 * v["ms"], 6) if level > 0.30 else 0.0
                            )
                            grid[f"{speed}/{w}"] = v
                    panel[label][str(gap)] = dict(a=a, grid=grid)
                print(
                    seed,
                    label,
                    sum(b["a"]["correct"] for b in panel[label].values()),
                    flush=True,
                )
        result["panels"][str(seed)] = panel
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("elf", type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--replay", type=Path)
    opt = parser.parse_args()
    result = run(opt.elf)
    if opt.out:
        ft.save(opt.out, result, {})
    else:
        assert result == json.loads((opt.replay / "run.json").read_text())
