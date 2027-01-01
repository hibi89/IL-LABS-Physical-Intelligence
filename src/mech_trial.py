"""PD112 direct replacement with the original ADC, CPU and frozen gate."""

import argparse, json
from pathlib import Path
from functools import lru_cache, partial
import numpy as np
from . import phase_memory as pm
from .mech_sensor import motion, ports
from .ring_tables import valid
from .field_queue import WAKE
from .ringdown import front
from .field_input import generate, ft

ROOT = Path("reports/pd112-v1")
TAGS = (
    "original",
    "single",
    "wave-static",
    "wave-free",
    "wave-coupled",
    "same-free",
    "same-coupled",
    "error-free",
    "error-coupled",
    "common-static",
    "common-free",
    "common-coupled",
    "parallel-free",
    "parallel-coupled",
)


@lru_cache
def selected():
    return json.loads((ROOT / "sensors.json").read_text())


def pickup(seed, d, a, b, noise, tag):
    k = (seed - 1) % 5
    lag = (3, 4, 5, 11, 13)[k]
    e = np.zeros_like(d)
    e[lag:] = (0.4 + 0.05 * k) * d[:-lag]
    e[a:b] = 0.5 * d[a - 8 : b - 8]
    if tag == "identity":
        u = d + e
    elif tag.startswith("mode_"):
        from .parity import respond

        u = respond(tag, seed, d, e)
    elif tag == "single":
        u = motion((1.0, 1.0, 100.0, 1.0, 0.65, 0.0, 0.0), d, e, "same")
    else:
        base, _, force = tag.partition("@")
        path, mode = base.split("-")
        if mode == "static":
            f, g = ports(d, e, path)
            u = f - g
        else:
            design = (
                ("common" if path in ("common", "parallel", "leak") else "wave")
                + "-"
                + mode
            )
            q = tuple(selected()[design]["q"])
            off = (
                tuple(np.random.default_rng(seed + 99500).uniform(0.95, 1.05, 7))
                if path in ("error", "leak")
                else (1.0,) * 7
            )
            u = motion(q, d, e, path, off)
            if force:
                from .mech_thermal import thermal

                u += thermal(q, seed, len(d)) / float(force)
    v = (1.09 - 0.045 * k) * u / (1 + (0.12 + 0.03 * k) * abs(u))
    v += np.random.default_rng(seed + 33000).normal(0, 0.003, len(d))
    v[a:b] = u[a:b] / (1 + 0.18 * abs(u[a:b])) + noise
    return np.rint(4096 * v).astype(np.int32)


def capture(seed, gap, case, single, tag):
    physical = None if tag == "original" else partial(pickup, tag=tag)
    return generate(
        seed,
        gap,
        case,
        single,
        hold=1,
        frontend=(front, "ring", True),
        details=True,
        physical=physical,
    )


def price(tag, v, n, power=0.05):
    return pm.extra("delay64", v, n) + (
        0
        if tag.startswith("mode_") or tag in ("original", "single", "frozen")
        else power * v["ms"]
    )


def check(reader, steps, model, start, gap, tag):
    w, c = model
    raw = []
    candidates = 0
    for seed in range(start, start + 5):
        for case in ft.CASES:
            for single in (False, True):
                t, y, at, x, n, warm, clip, s, *_ = capture(
                    seed, gap, case, single, tag
                )
                if not single:
                    candidates += len(at)
                keep = pm.score(pm.features(s, at, "delay64"), w) >= c
                x = x[keep]
                out = (
                    np.concatenate(
                        [reader.execute(x[j : j + 256]) for j in range(0, len(x), 256)]
                    )
                    if len(x)
                    else np.array([], np.uint8)
                )
                diff = int((out != reader.reference(x)).sum())
                raw.append(
                    dict(
                        times=t,
                        y=y,
                        n=n,
                        warm=warm,
                        clip=clip,
                        single=single,
                        at=at[keep],
                        out=out,
                        diff=diff,
                    )
                )
    rows = list(map(pm.prepare, raw))
    for row in rows:
        row[1][:] += 60 + (0 if tag == "original" or tag.endswith("static") else 5)
    grid = {}
    for speed in ("base", "slow"):
        for wait, k in ((520, 4), (300, 3), (0, 1)):
            v = pm.evaluate(rows, pm.PROFILES[speed], ("D", wait, k), steps, 24.2)
            v["extra"] = round(price(tag, v, candidates), 6)
            grid[f"{speed}/{wait}"] = v
    return dict(a=pm.accuracy(raw), candidates=candidates, grid=grid)


def run(path):
    reader = pm.Reader(path, 2)
    prior = json.loads(Path("reports/pd105-v1/run.json").read_text())["safe"]
    assert reader.meta == prior["arm"]
    steps = np.array([max(q) for q in prior["counts"]])
    gate = json.loads(Path("reports/pd109-v1/run.json").read_text())["models"][
        "delay64"
    ]
    model = ([np.array(a) for a in gate["weights"]], gate["threshold"])
    panels = {}
    for seed in (13701, 13801):
        panel = {}
        for tag in TAGS:
            panel[tag] = {
                str(g): check(reader, steps, model, seed, g, tag) for g in pm.GAPS
            }
            print(
                seed,
                tag,
                sum(b["a"]["correct"] for b in panel[tag].values()),
                flush=True,
            )
        panels[str(seed)] = panel
    return dict(panels=panels, sensors=selected())


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("elf", type=Path)
    p.add_argument("--replay", nargs="?", const=ROOT, type=Path)
    a = p.parse_args()
    data = run(a.elf)
    if a.replay:
        assert data == json.loads((a.replay / "run.json").read_text())
    else:
        import subprocess

        with (ROOT / "run.json").open("x") as f:
            json.dump(data, f)
        (ROOT / "source.txt").write_text(
            subprocess.check_output(["git", "rev-parse", "HEAD"], text=True)
        )
