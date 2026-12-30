"""PD-23. Supply Q12 observations and post-event labels to one ARM image."""

import argparse, struct, json
from pathlib import Path
import numpy as np
from .learn_arm import Board, compare, ar, RAM, STOP, load
from .wide import check
from .reflection import save, score
from .live import feed, initial, learn, validate
from .change_test import trial, record
from .trigger import estimate
from .sweep import run
from .calibration import guard
from .transition import flag


class Device(Board):
    def state(self):
        return struct.unpack("<8I", self.read(864, 32))

    def active(self):
        return self.read(896 + self.state()[0] * 1708, 1708)

    def op(self, op, values=(), n=None, valid=(0,), offset=None):
        vm = self.vm
        count = len(values) if n is None else n
        if offset is None:
            offset = self.state()[7]
        vm.mem_write(RAM, struct.pack("<II", op, count))
        vm.mem_write(RAM + 12, struct.pack("<I", offset))
        if len(values):
            raw = np.asarray(values, dtype="<i2").tobytes()
            check(len(raw) <= 256)
            vm.mem_write(RAM + 32, raw)
        vm.reg_write(ar.UC_ARM_REG_R0, RAM)
        vm.reg_write(ar.UC_ARM_REG_SP, RAM + 32768)
        vm.reg_write(ar.UC_ARM_REG_LR, STOP | 1)
        vm.emu_start(self.pc, STOP, count=15000000)
        code = vm.reg_read(ar.UC_ARM_REG_R0)
        if vm.reg_read(ar.UC_ARM_REG_PC) != STOP or code not in valid:
            raise ValueError((op, offset, code, self.state()))
        return code

    def restart(self):
        old = self.read(0, 29000)
        self.__init__(self.image, old)

    def calibrate(self, measure):
        at = self.state()[7]
        p = measure(at, 8)
        self.op(2, p, n=128)
        c = list(struct.unpack("<4H", self.read(896 + 3448 + 284, 8)))
        check(c == estimate(p, 8))
        return [at, c]

    def stream_raw(self, raw, measure, labels=None, restart=False):
        self.op(0)
        changes = [self.calibrate(measure)]
        values = []
        rows = []
        splits = []

        def receive():
            count, _, cut, n = struct.unpack("<4I", self.read(8, 16))
            check(n <= 64 and count <= 4)
            if cut != 0xFFFFFFFF:
                splits.append(cut)
            values.extend(
                np.frombuffer(self.read(288, 128), dtype="<i2", count=n).tolist()
            )
            truth = []
            for j in range(count):
                r = struct.unpack("<3I9i16f", self.read(416 + 112 * j, 112))
                rows.append(
                    dict(
                        start=r[0],
                        end=r[1],
                        at=r[2],
                        reason=r[3],
                        pair=r[4],
                        race=r[5],
                        final=r[6],
                        cpu=bool(r[7]),
                        ticks=list(r[8:12]),
                    )
                )
                if labels is not None:
                    truth.append(labels[r[0] // 48] if not r[3] else -1)
            if truth:
                self.op(5, truth)

        for i in range(0, len(raw), 64):
            code = self.op(1, raw[i : i + 64], valid=(0, 1))
            if restart and (i == len(raw) // 2 or code):
                self.restart()
            if code:
                changes.append(self.calibrate(measure))
            receive()
        for _ in range(8):
            self.op(3)
            receive()
            if self.state()[6]:
                break
        check(self.state()[6] and self.state()[7] == len(raw))
        return rows, values, changes, splits


def execute(dev, seed, kind, single, training=False, w=None):
    raw, y, measure = trial(seed, single, kind)
    rows, values, changes, splits = dev.stream_raw(
        raw, measure, y if training else None, True
    )
    x, info, _ = record(raw, measure)
    check(changes == info["changes"] and splits == info["splits"])
    if values != x:
        raise ValueError(
            (
                seed,
                kind,
                single,
                "reconstruction",
                next(
                    (j for j, (a, b) in enumerate(zip(values, x)) if a != b),
                    len(values),
                ),
            )
        )
    if training:
        ref = feed(initial(), x, "capture", finish=True)
    else:
        ref = run(x, w, "11")
    guard(ref, x)
    flag(ref, info)
    if training:
        data = [
            (r, y[r["start"] // 48]) for r in ref if "memory" in r and not r["reason"]
        ]
        check(
            [r["start"] for r in rows if r["reason"] == 0]
            == [r["start"] for r, _ in data]
        )
        return data
    return dict(
        seed=seed,
        kind=kind,
        single=single,
        n=len(raw),
        changes=changes,
        splits=splits,
        diff=compare(rows, ref),
        **score(rows, y, single)
    )


def faults(device):
    device.op(0)
    device.op(1, [0], valid=(3,))
    device.op(2, [0] * 128, valid=(2,))
    _, _, measure = trial(1701, False, "known")
    device.calibrate(measure)
    device.op(2, [0] * 128, valid=(3,))
    device.op(1, [9001], valid=(4,))
    device.op(1, [0, 3072, 0])
    device.op(1, [0], offset=0, valid=(3,))
    device.op(3)
    device.op(3)
    check(
        struct.unpack("<I", device.read(8, 4))[0] == 1
        and struct.unpack("<i", device.read(428, 4))[0] == 3
    )
    device.op(3, valid=(3,))


def study(image):
    d = Device(image)
    faults(d)
    d.op(4)
    data = execute(d, 1701, "known", False, True)
    d.op(6)
    validation = execute(d, 1702, "known", False, True)
    d.op(7)
    w = learn(data)
    check(validate(w, validation))
    prior = d.active()
    validation_counts = d.state()[3:6]
    error = float(
        abs(
            np.frombuffer(prior, dtype="<f4", offset=1428, count=68).reshape(17, 4) - w
        ).max()
    )
    d.op(4, n=1)
    execute(d, 1703, "known", False, True)
    d.op(6)
    execute(d, 1702, "known", False, True)
    d.op(7)
    check(d.active() != prior)
    d.op(8)
    check(d.active() == prior)
    size = struct.unpack("<I", d.read(24, 4))[0]
    print(
        "state",
        size,
        "text",
        len(image[1]),
        "error",
        error,
        "validation",
        validation_counts,
    )
    results = []
    for seed in range(2901, 2906):
        for kind in ["known", "unknown"]:
            for single in (False, True):
                results.append(execute(d, seed, kind, single, w=w))
        print(seed, [r["diff"] for r in results[-4:] if any(r["diff"].values())])
    return dict(
        rows=results,
        validation=list(validation_counts),
        state=size,
        text=len(image[1]),
        error=error,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("image", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = p.parse_args()
    result = study(load(a.image))
    if a.out:
        save(a.out, result, dict(text_bytes=result["text"]))
    else:
        check(result == json.loads((a.replay / "run.json").read_text()))
