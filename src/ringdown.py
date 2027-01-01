"""PD106 causal replica resonator and dead-time controls."""

import argparse, json
from pathlib import Path
import numpy as np
from numba import njit
from .field_input import generate, ft
from .field_arm import Reader
from .field_queue import accuracy, prepare, evaluate, PROFILES


def pole(scale=1):
    return np.exp(
        -5 / (90 * scale) + 2j * np.pi * 12500 * 5e-6 * (1 if scale == 1 else 1.05)
    )


@njit
def ring(x, p, gain):
    out = np.empty(len(x))
    z = 0j
    for i, u in enumerate(x):
        out[i] = u + z.real
        z = p * z + gain * u
    return out


@njit
def detect(v, warm, r, hold, p, gain, early=0.30):
    mem = np.zeros(3, np.complex128)
    tail = 0j
    n = len(v) - warm
    clean = np.empty(n)
    peaks = np.empty(n // hold + 2, np.int32)
    count = 0
    last = -40
    for i, u in enumerate(v):
        j = i - warm
        err = u - (mem[0].real + mem[1].real + mem[2].real)
        if j >= 0:
            err -= tail.real
            tail = p * tail + gain * err
            clean[j] = err
            # Compare when the next sample arrives. A peak above 0.30
            # cannot update the adaptive modes on the preceding step.
            if (
                j >= 3
                and j < n - 18
                and j - 1 - last >= hold
                and clean[j - 1] >= (early if j - 1 - last <= 27 else 0.30)
                and clean[j - 1] > clean[j - 2]
                and clean[j - 1] >= err
            ):
                last = j - 1
                peaks[count] = last
                count += 1
        rate = (
            0.035
            if j < 0
            else (0.03 if (hold == 1 or j - last >= 20) and abs(err) < 0.115 else 0.0)
        )
        for k in range(3):
            mem[k] = (mem[k] + rate * err) * r[k]
    return peaks[:count], clean


def front(raw, bg, noise, r, hold, kind, cancel, early=0.30):
    scale = 1.2 if kind == "shift" else 1.0
    response = ring(raw / 4096.0, pole(scale), 0.12 * scale if kind != "plain" else 0.0)
    v = np.r_[bg.ravel() / 4096.0, response + noise / 4096.0]
    return detect(v, bg.size, r, hold, pole(), 0.12 if cancel else 0.0, early)


def collect(reader, start, gap, kind, cancel, hold, validate=False, early=0.30):
    rows = []
    for seed in range(start, start + 5):
        for case in ft.CASES:
            for single in (False, True):
                t, y, at, x, n, warm, clip = generate(
                    seed,
                    gap,
                    case,
                    single,
                    hold=hold,
                    frontend=(front, kind, cancel, early),
                )
                ref = reader.reference(x)
                out = ref if validate else reader.execute(x)
                rows.append(
                    dict(
                        times=t,
                        y=y,
                        at=at,
                        out=out,
                        n=n,
                        warm=warm,
                        clip=clip,
                        single=single,
                        diff=int((out != ref).sum()),
                    )
                )
    return rows


def run(path):
    reader = Reader(path, 2)
    prior = json.loads(Path("reports/pd105-v1/run.json").read_text())["safe"]
    assert reader.meta == prior["arm"]
    steps = np.array([max(v) for v in prior["counts"]])
    val = {}
    for h in (21, 22, 23):
        val[str(h)] = [
            accuracy(collect(reader, 12001, g, k, k == "ring", h, True))["correct"]
            for g in range(120, 181, 15)
            for k in ("plain", "ring")
        ]
    h = int(max(val, key=lambda k: (sum(val[k]), k)))
    print(val, h, flush=True)
    result = dict(val=val, hold=h, panels={})
    for seed in (12101, 12201):
        panel = {}
        for kind in ("plain", "ring", "shift"):
            for tag, cancel, dead in [
                ("old", False, 30),
                ("short", False, h),
                ("only", True, 30),
                ("both", True, h),
            ]:
                if kind == "shift" and dead == 30:
                    continue
                label = kind + "-" + tag
                panel[label] = {}
                for gap in range(120, 181, 5):
                    raw = collect(reader, seed, gap, kind, cancel, dead)
                    a = accuracy(raw)
                    rows = list(map(prepare, raw))
                    grid = {}
                    for speed in ("base", "slow"):
                        for w, l in [(520, 4), (300, 3), (0, 1)]:
                            v = evaluate(
                                rows, PROFILES[speed], ("D", w, l), steps, 24.2
                            )
                            v["replica"] = (
                                round(0.1 * v["ms"] + 0.003 * 30, 6) if cancel else 0.0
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
