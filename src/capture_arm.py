"""PD-30. Compare a framed ARM acquisition path with the direct station."""

import argparse, json, struct, tempfile
from pathlib import Path
import unicorn as uc
from .pages_arm import Board, CTRL, RAM, check, load, save
from .persist import material, inputs, advance, DONE, SOLVE, PROMOTE
from .verify_arm import FLASH

JOB = 30001


class Trace:
    def __init__(self, d):
        self.n = 0
        self.cache = {}
        self.code = d.image[1]
        d.vm.hook_add(uc.UC_HOOK_BLOCK, self.visit)

    def visit(self, vm, addr, size, _):
        key = (addr, size)
        if key not in self.cache:
            i = addr - FLASH
            end = i + size
            n = 0
            check(0 <= i < end <= len(self.code))
            while i < end:
                i += 4 if self.code[i + 1] >= 232 else 2
                n += 1
            check(i == end)
            self.cache[key] = n
        self.n += self.cache[key]


def push(d, i, block):
    check(len(block) == 64)
    d.vm.mem_write(RAM + d.ctrl + 288, block.tobytes())
    return d.request(3, JOB, i)[0]


class Buffered(Board):
    def op(self, op, values=(), **kw):
        # No direct copy into the station input port.
        if op == 1:
            return super().op(1, n=64, **kw)
        return super().op(op, values, **kw)


def schedule(traces, period, producer, limit):
    capacity = period - producer
    check(capacity > 0)
    peak = 0
    first = None
    for stream, blocks in enumerate(traces):
        finish = 0
        for i, (read, post) in enumerate(blocks):
            finish = max(i * capacity, finish) + read
            arrived = min(len(blocks), 1 + finish // capacity)
            peak = max(peak, arrived - i)
            if arrived - i > limit and first is None:
                first = [stream, i + limit]
            finish += post
    return dict(peak=peak, first=first)


class Compact(Buffered):
    ctrl = 6920


def equivalent(d, ref):
    state = d.read(0, d.ctrl)
    base = ref.read(0, CTRL)
    if d.ctrl == CTRL:
        check(state == base)
        return
    check(state[:24] == base[:24] and state[28:4668] == base[28:4668])
    check(state[4674:] == base[4668 + 16386 :])
    check(state[4668:4674] == state[4630:4634] + bytes(2))
    check(struct.unpack_from("<I", state, 24)[0] == d.ctrl - 896 - 256)
    check(struct.unpack_from("<I", base, 24)[0] == CTRL - 896 - 256)


def medium(d, ref):
    import zlib

    got = d.media()
    expected = bytearray(ref.media())
    if d.ctrl != CTRL:
        for start in [232, 8192 + 232]:
            if expected[start : start + 4] == b"\xff" * 4:
                continue
            if struct.unpack_from("<I", expected, start + 40)[0]:
                struct.pack_into("<I", expected, start + 40, d.ctrl - 896 - 256)
                struct.pack_into(
                    "<I",
                    expected,
                    start + 6932,
                    zlib.crc32(expected[start : start + 6932]),
                )
    check(got == expected)


def faults(image, media, snapshot, streams, board):
    raw = streams[0][0]
    for kind in ["missing", "duplicate", "full"]:
        d = board(image, media)
        check(d.request(2, JOB)[1][2] == 128 and d.read(0, d.ctrl) == snapshot)
        start = d.state()[7] // 64
        d.op(1, valid=(30,))
        n = 32 if kind == "full" else 1
        for j in range(start, start + n):
            check(push(d, j, raw[j * 64 : j * 64 + 64]) == 0)
        d.op(3, valid=(32,))
        bad = start + dict(missing=2, duplicate=0, full=32)[kind]
        check(push(d, bad, raw[bad * 64 : bad * 64 + 64]) == 31)
        for op in (1, 5, 7, 0):
            d.op(op, valid=(31,))
        check(d.request(1, JOB, 129)[0] == 31 and d.media() == media)
        check(d.read(896, d.ctrl - 896) == snapshot[896:])
    new = board(image, media)
    check(new.request(2, JOB)[0] in (0, 1))
    check(new.read(0, new.ctrl) == snapshot)
    return new


def study(image, direct, streams, board=Buffered, detail=False):
    d = board(image)
    ref = Board(direct)
    d.vm.mem_write(RAM + 28000, b"Y" * 4768)
    meter = Trace(d)
    traces = [[] for _ in streams]
    peaks = {}
    totals = {}

    def cost(name):
        n = meter.n
        meter.n = 0
        totals[name] = totals.get(name, 0) + n
        peaks[name] = max(peaks.get(name, 0), n)
        return n

    for device in (ref, d):
        slot, info = device.request(1, JOB, 0)
        check(slot == 0)
    static = info[3]
    check(static <= 28000 and ref.media() == d.media())
    cost("save")
    pos = op = count = 0
    saves = 1
    other = None
    while op != DONE:
        prev = op
        stream = d.read(28, 1)[0]
        raw = streams[stream][0]
        at = d.state()[7]
        feed = op == 3 and at < len(raw)
        if feed:
            if at % 2048 == 0:
                for offset in range(at, min(len(raw), at + 2048), 64):
                    check(push(d, offset // 64, raw[offset : offset + 64]) == 0)
                    cost("push")
            if other is not None:
                check(push(other, at // 64, raw[at : at + 64]) == 0)
        output, _, op = advance(d, streams)
        code = struct.unpack("<I", d.read(0, 4))[0]
        n = cost(
            ["reset", "read", "probe", "flush", "begin", "label", "solve", "promote"][
                code
            ]
        )
        check(feed == (code == 1))
        blocks = traces[stream]
        if feed:
            blocks.append([n, 0])
        elif blocks:
            blocks[-1][1] += n
        count += len(output)
        pos += 1
        advance(ref, streams)
        equivalent(d, ref)
        if other is not None:
            advance(other, streams)
            equivalent(other, ref)
        if pos % 128 == 0 or op in (SOLVE, PROMOTE, DONE) or prev in (SOLVE, PROMOTE):
            check(d.request(1, JOB, pos)[0] == ref.request(1, JOB, pos)[0] in (0, 1))
            medium(d, ref)
            saves += 1
            n = cost("save")
            if blocks:
                blocks[-1][1] += n
            if pos == 128:
                other = faults(image, d.media(), d.read(0, d.ctrl), streams, board)
    check(count == 1664 and saves == 22)
    touched = next(i for i, b in enumerate(d.read(28000, 4768)) if b != 89)
    check(touched > 0)
    periods = [64000, 128000, 256000, 512000]
    timings = {
        str(p): {str(k): schedule(traces, p, peaks["push"], k) for k in [1, 32]}
        for p in periods
    }
    return dict(
        commands=pos,
        events=count,
        saves=saves,
        static=static,
        stack_mark=4768 - touched,
        peaks=peaks,
        timings=timings,
        blocks=[len(t) for t in traces],
        traces=traces,
        **(dict(totals=totals) if detail else {}),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("build", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    p.add_argument("--table", action="store_true")
    a = p.parse_args()
    image = load(a.build / ("pd31.elf" if a.table else "pd30.elf"))
    direct = load(a.build / "pd29.elf")
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        src = Path(tmp) / "src"
        material(src)
        result = study(image, direct, inputs(src, image)[0])
    print({k: v for k, v in result.items() if k != "traces"})
    if a.out:
        save(a.out, result, dict(text_bytes=len(image[1])))
    else:
        check(result == json.loads((a.replay / "run.json").read_text()))
