import argparse, json, struct
from pathlib import Path
import numpy as np
from .verify_arm import load, machine, ar, RAM, STOP
from .wide import make, check
from .change_test import trial, record
from .transition import flag
from .calibration import guard
from .sweep import model, run
from .reflection import save, score


class Board:
    def __init__(self, image, old=b""):
        self.image = image
        self.pc, code = image
        self.vm = machine(code, b"", old)
        self.vm.reg_write(ar.UC_ARM_REG_C1_C0_2, 0xF00000)
        self.vm.reg_write(ar.UC_ARM_REG_FPEXC, 0x40000000)

    def read(self, offset, n):
        return bytes(self.vm.mem_read(RAM + offset, n))

    def status(self):
        return struct.unpack("<8I", self.read(3416, 32))

    def active(self):
        return self.read(self.status()[0] * 1708, 1708)

    def cmd(self, op, n=0, data=None, expected=0):
        vm = self.vm
        vm.mem_write(RAM + 3732, struct.pack("<II", op, n))
        if data is not None:
            vm.mem_write(RAM + 3876, np.array(data, dtype="<i2").tobytes())
        vm.reg_write(ar.UC_ARM_REG_R0, RAM)
        vm.reg_write(ar.UC_ARM_REG_SP, RAM + 32768)
        vm.reg_write(ar.UC_ARM_REG_LR, STOP | 1)
        vm.emu_start(self.pc, STOP, count=15000000)
        rc = vm.reg_read(ar.UC_ARM_REG_R0)
        if vm.reg_read(ar.UC_ARM_REG_PC) != STOP or rc != expected:
            raise ValueError((op, n, rc, expected, self.status()))

    def stream(self, x, spans=(), labels=None, chunk=127):
        self.cmd(0)
        check(len(spans) <= 16)
        self.vm.mem_write(
            RAM + 3744,
            struct.pack("<I", len(spans)) + np.asarray(spans, dtype="<u4").tobytes(),
        )
        rows = []
        for i in range(0, len(x), chunk):
            part = x[i : i + chunk]
            self.cmd(1, len(part), part)
            count = struct.unpack("<I", self.read(3740, 4))[0]
            answers = []
            for j in range(count):
                r = struct.unpack("<3I9i16f", self.read(4132 + j * 112, 112))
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
                    answers.append(labels[r[0] // 48] if not r[3] else -1)
            if answers:
                self.cmd(3, count, answers)
        return rows


def train(board, seed=1701, poison=False, extend=False):
    board.cmd(2, int(extend))
    board.cmd(5, expected=1)
    x, y = make(seed)
    board.stream(x, labels=[(v + int(poison)) % 4 for v in y])
    board.cmd(4)
    x, y = make(1702)
    board.stream(x, labels=y)
    board.cmd(5, expected=2 if poison else 0)
    return board.status()


def compare(rows, ref):
    check(len(rows) == len(ref))
    diff = dict(marks=0, final=0, pair=0, race=0, ticks=0, max_tick=0, cpu=0)
    for a, b in zip(rows, ref):
        diff["marks"] += any(a[k] != b[k] for k in ("start", "end", "at"))
        for k in ("final", "pair", "race", "cpu"):
            diff[k] += a[k] != b.get(k, -1)
        if b.get("times") is not None:
            for x, y in zip(a["ticks"], b["times"]):
                delta = abs(x - round(4 * y))
                diff["ticks"] += delta > 0
                diff["max_tick"] = max(diff["max_tick"], delta)
    return diff


def study(image):
    board = Board(image)
    rejected = train(board, poison=True)
    check(rejected[1] == 0)
    accepted = train(board)
    prior = board.active()
    w = model()
    weights = np.frombuffer(prior, dtype="<f4", offset=1428, count=68).reshape(17, 4)
    error = float(abs(weights - w).max())
    check(accepted[1] == 1)
    updated = train(board, 1703, extend=True)
    check(updated[1] == 2 and board.active() != prior)
    board = Board(image, board.read(0, 3448))
    board.cmd(6)
    check(board.active() == prior and board.status()[1] == 1)
    print(rejected, accepted, updated, error)
    results = []
    for seed in range(2801, 2806):
        for kind in ["known", "unknown"]:
            for single in (False, True):
                x, y, measure = trial(seed, single, kind)
                v, info, _ = record(x, measure)
                rows = board.stream(v, info["review"])
                ref = run(v, w, "11")
                guard(ref, v)
                flag(ref, info)
                diff = compare(rows, ref)
                results.append(
                    dict(
                        seed=seed,
                        kind=kind,
                        single=single,
                        diff=diff,
                        **score(rows, y, single)
                    )
                )
    for k in results[0]["diff"]:
        print(k, (max if k == "max_tick" else sum)(r["diff"][k] for r in results))
    return dict(
        text=len(image[1]),
        weight_error=error,
        rejected=list(rejected),
        accepted=list(accepted),
        updated=list(updated),
        rows=results,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("image", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = p.parse_args()
    report = study(load(a.image))
    if a.out:
        save(a.out, report, dict(text_bytes=report["text"]))
    else:
        check(report == json.loads((a.replay / "run.json").read_text()))
