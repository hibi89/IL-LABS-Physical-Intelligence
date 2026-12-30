"""PD60: run the recorder in a separate 16 KiB Cortex-M4 address space."""

import struct, random, tempfile
from pathlib import Path
from .verify_arm import uc, ar, load, RAM, STOP, FLASH
from .group_arm import check, main, material, inputs
from .signal_tape import packet

CAP = 13312
SIZE = 15576
BASE = RAM + SIZE - CAP


def encoded(frame):
    x = struct.unpack("<64h", frame[:128])
    body = bytearray()
    widths = []
    for j in range(0, 64, 8):
        group = x[j : j + 8]
        w = 1 + max((v if v >= 0 else ~v).bit_length() for v in group)
        widths.append(w - 1)
        bits = sum((v % (1 << w)) << (i * w) for i, v in enumerate(group))
        body.extend(bits.to_bytes(w, "little"))
    if len(body) >= 124:
        return bytes([133]) + frame
    hdr = bytes(a + b * 16 for a, b in zip(widths[::2], widths[1::2]))
    return bytes([9 + len(body)]) + hdr + body + frame[128:]


class Recorder:
    def __init__(self, image, packed, size=SIZE, *, ram=None):
        self.size = size
        self.capacity = CAP + (4096 if size > SIZE + 4 else 0)
        self.ram = ram or 3072 + self.capacity
        self.pc, self.code = image
        vm = self.vm = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
        vm.ctl_set_cpu_model(ar.UC_CPU_ARM_CORTEX_M4)
        vm.mem_map(FLASH, 65536, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        vm.mem_write(FLASH, self.code)
        vm.mem_map(RAM, self.ram)
        vm.mem_write(RAM + 16, struct.pack("<I", int(packed)))
        vm.mem_write(RAM + self.size, b"\xa5" * (self.ram - self.size))
        self.cache = {}
        self.packed = packed
        vm.hook_add(uc.UC_HOOK_BLOCK, self.block)
        self.costs = [[], [], []]

    def block(self, vm, pc, size, ctx):
        key = pc, size
        if key not in self.cache:
            i = pc - FLASH
            stop = i + size
            n = 0
            while i < stop:
                n += 1
                i += 4 if self.code[i + 1] >= 232 else 2
            check(i == stop)
            self.cache[key] = n
        self.cost += self.cache[key]

    def status(self):
        return struct.unpack("<4I", self.vm.mem_read(RAM, 16))

    def call(self, op, expected=0):
        vm = self.vm
        self.cost = 0
        for reg, val in (
            (ar.UC_ARM_REG_R0, RAM),
            (ar.UC_ARM_REG_R1, op),
            (ar.UC_ARM_REG_SP, RAM + self.ram),
            (ar.UC_ARM_REG_LR, STOP | 1),
        ):
            vm.reg_write(reg, val)
        vm.emu_start(self.pc, STOP, count=200000)
        check(vm.reg_read(ar.UC_ARM_REG_PC) == STOP)
        rc = vm.reg_read(ar.UC_ARM_REG_R0)
        if expected is not None:
            check(rc == expected)
        self.costs[op - 1].append(self.cost)
        return rc

    def push(self, frame):
        check(len(frame) == 132)
        self.vm.mem_write(RAM + 20, frame)
        rc = self.call(1, None)
        check(rc in (0, 1))
        return rc == 0

    def prepare(self):
        self.call(2)
        return bytes(self.vm.mem_read(RAM + 152, 2112))

    def ack(self):
        self.call(3)

    def stack(self):
        a = self.vm.mem_read(RAM + self.size, self.ram - self.size)
        n = next(i for i, c in enumerate(a) if c != 165)
        check(n > 0)
        return len(a) - n

    def stored(self, offset, n):
        start = offset % self.capacity
        k = min(self.capacity - start, n)
        return bytes(self.vm.mem_read(BASE + start, k)) + bytes(
            self.vm.mem_read(BASE, n - k) if k < n else b""
        )


def cases():
    rng = random.Random(6001)
    for w in range(1, 17):
        yield struct.pack("<64h", *([-(2 ** (w - 1)), 2 ** (w - 1) - 1] * 32))
    for _ in range(48):
        yield rng.randbytes(128)


def audit(image, frames, packed):
    board = Recorder(image, packed)
    sizes = []
    for i, v in enumerate(frames):
        want = encoded(v) if packed else v
        used, head, _, _ = board.status()
        check(board.push(v))
        check(board.stored(used + head, len(want)) == want)
        sizes.append(len(want))
        if i % 16 == 15:
            check(board.prepare() == b"".join(frames[i - 15 : i + 1]))
            check(board.status()[0] == board.status()[3])
            board.ack()
            check(not board.status()[0])
    board.call(3, 4)
    board.costs[2].pop()
    return dict(
        stack=board.stack(),
        bytes=sum(sizes),
        max129=max(
            (sum(sizes[j : j + 129]) for j in range(len(sizes) - 128)), default=None
        ),
        peak=max(sizes),
        literal=sizes.count(133),
        totals=list(map(sum, board.costs)),
        maxima=list(map(max, board.costs)),
    )


def limits(image, packed, frame):
    q = Recorder(image, packed)
    while True:
        state = q.status()
        if not q.push(frame):
            break
    check(state == q.status())
    check(q.prepare() == frame * 16)
    q.call(2, 2)
    q.ack()
    q.call(3, 4)
    if packed:
        q.vm.mem_write(BASE + q.status()[1], b"\x00")
        q.call(2, 3)
        check(not q.status()[3])
    return state[2]


def study(build):
    image = load(build / "pd60.elf")
    rows = {}
    with tempfile.TemporaryDirectory(dir="..") as temp:
        p = Path(temp) / "input"
        material(p)
        streams = inputs(p, (1, b"queue"))[0]
        for s, (raw, _, _) in enumerate(streams):
            frames = [
                packet(s, i // 64, bytes(raw[i : i + 64]))
                for i in range(0, len(raw), 64)
            ]
            rows[str(s)] = [audit(image, frames, b) for b in (False, True)]
            print(s, rows[str(s)], flush=True)
    edge = [packet(0, i, v) for i, v in enumerate(cases())]
    return (
        dict(
            rom=len(image[1]),
            ram=SIZE,
            streams=rows,
            edge=[audit(image, edge, b) for b in (False, True)],
            limits=[limits(image, b, edge[-1]) for b in (False, True)],
        ),
        {},
    )


if __name__ == "__main__":
    main(study)
