import argparse, json, struct
from pathlib import Path
import numpy as np
from .verify_arm import load, machine, ar, RAM, STOP
from .trigger import estimate, track, BLOCK
from .lookup import table
from .on_demand import instrument
from .mount import source
from .reflection import score, save
from .profiles import quarantine
from .calibration import guard
from .sweep import model, run
from .wide import check


class Unit:
    def __init__(self, image, previous=b""):
        self.entry, code = image
        self.vm = machine(code, b"", previous)

    def snapshot(self):
        return bytes(self.vm.mem_read(RAM, 16426))

    def call(self, op, values):
        vm = self.vm
        data = np.array(values, dtype="<i2").tobytes()
        check(len(data) == 256 if not op else len(data) <= 128)
        vm.mem_write(RAM + 16426, struct.pack("<HH", op, len(data) // 2))
        vm.mem_write(RAM + (16430 if not op else 16686), data)
        vm.reg_write(ar.UC_ARM_REG_R0, RAM)
        vm.reg_write(ar.UC_ARM_REG_SP, RAM + 32768)
        vm.reg_write(ar.UC_ARM_REG_LR, STOP | 1)
        vm.emu_start(self.entry, STOP, count=12000000)
        check(vm.reg_read(ar.UC_ARM_REG_PC) == STOP)
        code = vm.reg_read(ar.UC_ARM_REG_R0)
        return (
            code,
            np.frombuffer(
                vm.mem_read(RAM + 16814, len(data)) if op else b"", dtype="<i2"
            ).tolist(),
        )

    def apply(self, p):
        coeff = estimate(p, 8)
        check(self.call(0, p)[0] == 0)
        state = self.snapshot()
        check(list(struct.unpack("<4H", state[:8])) == coeff)
        check(state[40:] == table(coeff).tobytes())
        return coeff


def replay(image, x, measure):
    unit = Unit(image)
    changes = [[0, unit.apply(measure(0, 8))]]
    out = []
    spans = []
    for i in range(0, len(x), BLOCK):
        if i == len(x) // 2:
            unit = Unit(image, unit.snapshot())
        block = x[i : i + BLOCK]
        old = unit.snapshot()
        code, vals = unit.call(1, block)
        if code == 1:
            check(unit.snapshot() == old)
            end = i + len(block)
            changes.append([end, unit.apply(measure(end, 8))])
            spans.append([max(0, i - BLOCK), min(len(x), end + BLOCK)])
            code, vals = unit.call(2, block)
        check(code == 0)
        out.extend(vals)
    return out, dict(changes=changes, review=spans)


def faults(image):
    u = Unit(image)
    check(u.call(1, [1])[0] == 3)
    p = instrument(2601, "fixed", 2048)(0, 8)
    u.apply(p)
    state = u.snapshot()
    bad = p.copy()
    bad[:, 7] = 1000
    for op, x, expected in [(0, bad, 2), (0, p * 0, 2), (1, [1, 9000], 4)]:
        check(u.call(op, x)[0] == expected and u.snapshot() == state)


def decide(x, info, w):
    rows = run(x, w, "11")
    guard(rows, x)
    quarantine(rows, info)
    return rows


def study(image):
    faults(image)
    report = []
    w = model()
    for seed in [2504, *range(2601, 2606)]:
        for kind in ["fixed", "known", "unknown"]:
            for single in (False, True):
                if seed == 2504 and (single or kind != "known"):
                    continue
                raw, y = source(seed, single, kind)
                x = raw.tolist()
                measure = instrument(seed, kind, len(x))
                ref, info = track(x, measure)
                values, actual = replay(image, x, measure)
                check(values == ref and all(info[k] == v for k, v in actual.items()))
                rows = decide(values, actual, w)
                check(rows == decide(ref, info, w))
                report.append(
                    dict(
                        seed=seed,
                        kind=kind,
                        single=single,
                        n=len(x),
                        changes=actual["changes"],
                        **score(rows, y, single)
                    )
                )
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("image", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = p.parse_args()
    image = load(a.image)
    report = study(image)
    print(
        len(report),
        len(image[1]),
        sum(r["n"] for r in report),
        sum(len(r["changes"]) for r in report),
    )
    if a.out:
        save(a.out, report, dict(text_bytes=len(image[1])))
    else:
        check(report == json.loads((a.replay / "run.json").read_text()))
