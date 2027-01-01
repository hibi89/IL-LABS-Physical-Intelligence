"""PD113 matched analog gate and CPU readout on the PD112 transducers."""

import argparse, json
from pathlib import Path
import numpy as np
from .mech_trial import capture, check, pm, ft
from .field_arm import RAM
from .wake_model import train

TAGS = (
    "original",
    "single",
    "wave-free",
    "wave-coupled",
    "common-static",
    "common-free",
)
GAPS = (120, 130, 150, 180, "dense")


def chunks(tag, start, gap):
    for seed in range(start, start + 5):
        for case in ft.CASES:
            for single in (False, True):
                t, y, at, x, n, warm, clip, s, dt, a, b = capture(
                    seed, gap, case, single, tag
                )
                lab = pm.targets(
                    t, dt, single, a, b, (3, 4, 5, 11, 13)[(seed - 1) % 5], at, n
                )
                lab[lab == 0] = 3
                code = np.full(len(at), 4)
                hi = 1 if tag == "original" or tag.endswith("static") else 2
                if len(at):
                    d = at[None, :] - t[:, None]
                    idx = np.abs(d).argmin(1)
                    near = d[np.arange(len(t)), idx]
                    valid = (near >= -1) & (near <= hi)
                    lab[idx[valid]] = 0
                    if not single:
                        code[idx[valid]] = y[valid]
                yield dict(
                    times=t,
                    y=y,
                    at=at,
                    n=n,
                    warm=warm,
                    clip=clip,
                    single=single,
                    diff=0,
                ), pm.features(s, at, "delay64"), lab, x, code


def calibrate(reader, tag):
    items = [v for g in GAPS for v in chunks(tag, 13901, g)]
    x, lab, raw, y = [np.concatenate(arr) for arr in list(zip(*items))[1:]]
    gate = pm.train(x, lab, 48)
    reader.weights = [
        train(raw / 4096.0, np.eye(5)[y], k).astype("<f4") for k in (12, 32)
    ]
    reader.vm.mem_write(RAM, b"".join(q.tobytes() for q in reader.weights))
    val = {str(k): [] for k in (0, 0.5, 1, 2, 3, 4)}
    for g in GAPS:
        grid = {k: [] for k in val}
        for r, features, _, xx, _ in chunks(tag, 14001, g):
            scores = pm.score(features, gate)
            ref = reader.reference(xx)
            for k in grid:
                take = scores >= float(k)
                grid[k].append(dict(r, at=r["at"][take], out=ref[take]))
        for k in val:
            val[k].append(pm.accuracy(grid[k]))

    def rank(k):
        return (
            sum(
                a["correct"] >= 3648 and a["wrong"] <= 38 and a["false"] <= 9
                for a in val[k]
            ),
            sum(a["correct"] for a in val[k]),
            -float(k),
        )

    cut = float(max(val, key=rank))
    return (gate, cut), dict(
        cpu=[v.tolist() for v in reader.weights],
        gate=[v.tolist() for v in gate],
        threshold=cut,
        validation=val,
    )


def run(elf):
    reader = pm.Reader(elf, 2)
    prior = json.loads(Path("reports/pd105-v1/run.json").read_text())["safe"]
    assert reader.meta == prior["arm"]
    steps = np.array([max(q) for q in prior["counts"]])
    original = json.loads(Path("reports/pd109-v1/run.json").read_text())["models"][
        "delay64"
    ]
    frozen = ([np.array(x) for x in original["weights"]], original["threshold"])
    panel = {}
    models = {}

    def trial(name, model, tag):
        panel[name] = {
            str(g): check(reader, steps, model, 14101, g, tag) for g in pm.GAPS
        }
        print(
            name,
            model[1],
            sum(b["a"]["correct"] for b in panel[name].values()),
            flush=True,
        )

    trial("frozen", frozen, "original")
    for tag in TAGS:
        model, models[tag] = calibrate(reader, tag)
        trial(tag, model, tag)
        if "-" in tag:
            stress = tag.replace("wave", "error").replace("common", "leak")
            trial(stress, model, stress)
    return dict(panels={"14101": panel}, models=models)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("elf", type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--replay", type=Path)
    args = parser.parse_args()
    result = run(args.elf)
    if args.out:
        ft.save(args.out, result, {})
    else:
        assert result == json.loads((args.replay / "run.json").read_text())
