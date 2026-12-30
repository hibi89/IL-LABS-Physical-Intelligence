"""PD73. Bounded ARM output transaction engine. Python reference is checked only."""

import json, struct, tempfile
from pathlib import Path
from types import SimpleNamespace
from .queue_arm import Recorder, RAM, load, main, check
from .bundle import File, HDR, BEGIN, META, BARRIER, ROW, RAW, TICK, record, Replay
from .bundle_arm import Pending, OutputFull, SESSION, EMPTY, setup
from .session_arm import Capture, capture
from .session_clock import pack, PERIOD
from .early_arm import regenerate


class Engine(Recorder):
    def __init__(self, image):
        super().__init__(image, 0, 16064, ram=16384)
        self.costs = [[] for _ in range(7)]
        self.high = [0, 0, 0]

    def state(self):
        return struct.unpack("<16I", self.vm.mem_read(RAM + 60, 64))

    def invoke(self, op, s, a=0, t=0, v=b"", expected=0):
        check(len(v) <= 48)
        self.vm.mem_write(RAM, struct.pack("<III", s, a, t) + v)
        rc = self.call(op, expected)
        state = self.state()
        self.high = [max(x, state[i]) for x, i in zip(self.high, (2, 4, 7))]
        return rc

    def ring(self, offset, n, width, start, count):
        first = min(n - start, count)

        def read(i, k):
            return (
                bytes(self.vm.mem_read(RAM + offset + width * i, width * k))
                if k
                else b""
            )

        return read(start, first) + read(0, count - first)

    def payload(self, data):
        state = self.state()
        check(state[8] == 2)
        return (
            bytes(self.vm.mem_read(RAM + 124, 16))
            + data
            + self.ring(160, 200, 48, state[1], state[10])
            + self.ring(9760, 160, 24, state[3], state[11])
            + self.ring(15040, 128, 8, 0, state[7])
        )

    def stats(self):
        return dict(
            rom=len(self.code),
            static=self.size,
            stack=self.stack(),
            high=self.high,
            calls=list(map(len, self.costs)),
            cost=list(map(sum, self.costs)),
            maximum=[max(c, default=0) for c in self.costs],
        )


class DeviceFile(File):
    extra = 0

    def append(self, body):
        _, kind, s, n, a, b, pos = HDR.unpack_from(body)
        check(kind in (BEGIN, META))
        if kind == META:
            self.board.invoke(7, s)
        return super().append(b"PI69" + body[4:])

    def tick(self, s, i, t):
        self.board.invoke(3, s, i, t)
        if t != self.last[s] + PERIOD:
            self.expected.append(TICK.pack(i, t))
        self.last[s] = t
        self.count[s] += 1


class Output:
    engine = Engine

    def __init__(self, file, first, image):
        self.file = file
        self.board = file.board = self.engine(image)
        file.expected = []
        file.last = [0] * 4
        file.count = [0] * 4
        self.s = first
        self.maximum = 0
        self.board.invoke(7, first)
        self.board.vm.mem_write(RAM + 112, struct.pack("<I", 1559 if first else 0))
        self.reference = Pending(SimpleNamespace(append=lambda body: None), first)
        self.file.append(record(BEGIN, first, pos=self.position()))

    @property
    def rows(self):
        return range(self.board.state()[2])

    @property
    def used(self):
        state = self.board.state()
        return 48 * state[2] + 24 * state[4]

    @property
    def peak(self):
        return self.board.state()[14]

    def position(self):
        return self.board.state()[13]

    def put(self, op, s, v):
        stamp = self.device.now
        rc = self.board.invoke(op, s, t=stamp, v=v, expected=None)
        if rc == 1:
            raise OutputFull(self.used, len(v))
        check(rc == 0)
        self.reference.device = SimpleNamespace(now=stamp)
        self.reference.s = s
        ref = self.reference
        ref.put(s, ref.rows if op == 1 else ref.raw, v)

    def stage(self, s, row):
        self.put(1, s, ROW.pack(*row))

    def read(self, s, k, data):
        self.put(2, s, RAW.pack(k, data))
        return data

    def take(self, at):
        self.board.invoke(4, self.s, t=at)
        self.oracle = self.reference.take(at)
        return self.board.state()[9]

    def store(self, kind, data, batch, done, pos=0):
        q = self.board
        q.invoke(5, self.s, kind, pos)
        state = q.state()
        check(batch == state[9])
        body = q.payload(data)
        first, rows, raw = self.oracle
        f = self.file
        check(first == (state[12] if state[10] else None))
        check(
            body
            == HDR.pack(
                b"PI69",
                kind,
                self.s,
                16 if kind == 2 else 0,
                len(rows),
                len(raw),
                pack(pos, f.count[self.s], len(f.expected)),
            )
            + data
            + b"".join(rows + raw + f.expected)
        )
        offset = File.append(f, body)
        q.invoke(6, self.s, batch)
        f.extra += 8 * state[7]
        f.expected.clear()
        self.reference.used -= 48 * len(rows) + 24 * len(raw)
        check(self.used == self.reference.used and self.peak == self.reference.peak)
        if state[10]:
            self.maximum = max(self.maximum, done - state[12])
        return offset


def limits(image):
    q = Engine(image)
    q.invoke(7, 2)
    q.invoke(3, 2, 1, 1, expected=4)
    for i in range(128):
        q.invoke(3, 2, i, i + 1)
    q.invoke(3, 2, 128, 129, expected=1)
    for op, n, width in ((1, 200, 48), (2, 160, 24)):
        for i in range(n):
            q.invoke(op, 2, t=i, v=bytes([i]) * width)
        q.invoke(op, 2, t=n, expected=1)
    q.invoke(4, 2, t=99)
    q.invoke(4, 2, expected=4)
    q.invoke(6, 2, 1, expected=4)
    q.invoke(5, 2, 2)
    pinned = q.payload(b"")
    q.invoke(6, 2, 0, expected=4)
    q.invoke(1, 2, expected=4)
    check(pinned == q.payload(b"") and q.state()[10:12] == (100, 100))
    q.invoke(6, 2, 1)
    q.invoke(6, 2, 1, expected=4)
    for i in range(100):
        q.invoke(1, 2, t=200 + i, v=bytes([i]) * 48)
    q.invoke(4, 2, t=300)
    q.invoke(5, 2, 2)
    check(
        q.payload(b"")[16:]
        == b"".join(bytes([i]) * 48 for i in [*range(100, 200), *range(100)])
        + b"".join(bytes([i]) * 24 for i in range(100, 160))
    )
    q.invoke(6, 2, 1, expected=4)
    q.invoke(6, 2, 2)
    check(q.state()[2] == q.state()[4] == 0)
    return q.stats()


def study(build):
    timing = json.loads(Path("reports/pd57-v1/timing.json").read_text())
    baseline = json.loads(Path("reports/pd71-v1/run.json").read_text())
    image = load(build / "pd65-240.elf")
    controller = load(build / "pd73.elf")
    runs, times = dict(limits=limits(controller)), {}
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        folder = Path(tmp)
        _, sources, base, truth = setup(build, folder)
        for mode in ("cell", "direct", "cold"):
            original = []

            class Reader(Capture):
                def measure(self):
                    r = super().measure()
                    original.extend((self.learner(), self.store(), self.log.board))
                    return r

            path, fw, r, t = capture(
                build,
                folder,
                sources,
                base,
                truth,
                timing,
                image,
                mode,
                reader=Reader,
                journal=DeviceFile,
                physical="pd71.elf",
                pending=lambda f, s: Output(f, s, controller),
            )
            check(all(v == baseline[mode][k] for k, v in r.items()))
            with path.open("rb") as f:
                out = Replay(f, SESSION)
                r["timed"] = regenerate(
                    fw,
                    out,
                    EMPTY if mode == "cold" else base.checkpoint,
                    original,
                    True,
                )
                check(r["timed"] == baseline[mode]["timed"])
            r["engine"] = original[2].stats()
            r["all_cpu"] = r["cpu"] + sum(r["engine"]["cost"])
            print(mode, r["engine"], r["all_cpu"], flush=True)
            runs[mode], times[mode] = r, t
    return runs, times


if __name__ == "__main__":
    main(study)
