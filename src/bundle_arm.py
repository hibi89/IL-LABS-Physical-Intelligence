"""PD57. Attach already available outputs to the next sensor transaction."""

from collections import deque
import json, struct, tempfile
from pathlib import Path
from .bundle import (
    BEGIN,
    META,
    DATA,
    BARRIER,
    ROW,
    RAW,
    File,
    Replay,
    record,
    scan,
    split,
    fetch,
    require,
    Hold,
)
from .gap_arm import schedules
from .live_spool import Spool
from .spool_arm import Elastic, check, main, setup, grade, layout, EMPTY, BUS

SESSION = bytes.fromhex("57000000000000000000000000000001")


class OutputFull(Hold):
    def __init__(self, used, extra):
        self.used, self.extra = used, extra
        super().__init__("output full")


class Pending:
    def __init__(self, file, first):
        self.file = file
        self.s = first
        self.pos = 0 if first == 0 else 1559
        self.rows = deque()
        self.raw = deque()
        self.peak = self.used = self.maximum = 0
        self.file.append(record(BEGIN, first, pos=self.pos))

    def position(self):
        return self.pos

    def put(self, s, q, v):
        require(s == self.s)
        if self.used + len(v) > 16384:
            raise OutputFull(self.used, len(v))
        self.used += len(v)
        self.peak = max(self.peak, self.used)
        q.append((self.device.now, v))

    def stage(self, s, row):
        self.put(s, self.rows, ROW.pack(*row))

    def read(self, s, k, data):
        self.put(s, self.raw, RAW.pack(k, data))
        return data

    def take(self, at):
        first = None
        parts = []
        for q in (self.rows, self.raw):
            batch = []
            while q and q[0][0] <= at:
                t, v = q.popleft()
                if q is self.rows and first is None:
                    first = t
                batch.append(v)
            parts.append(batch)
        return first, *parts

    def store(self, kind, data, batch, done, pos=0):
        first, rows, raw = batch
        p = self.file.append(record(kind, self.s, data, rows, raw, pos))
        self.used -= len(rows) * ROW.size + len(raw) * RAW.size
        if first is not None:
            self.maximum = max(self.maximum, done - first)
        if kind == BARRIER:
            self.pos = pos
        return p


class Channel(Spool):
    def __init__(self, log, s, src, clock, capacity):
        self.log = log
        self.offsets = []
        self.batches = deque()
        super().__init__(log.file.f, s, src, clock, capacity)

    def reserve(self, now, duration):
        end = super().reserve(now, duration)
        self.batches.append((self.log.take(self.epoch + now), self.epoch + end))
        return end

    def write(self, data):
        if not self.arrived:
            self.metadata = data[16:]
            return
        batch, done = self.batches.popleft()
        self.offsets.append(self.log.store(DATA, data, batch, done))

    def fetch(self, i):
        return fetch(self.f, self.offsets, self.s, i)


class Joint(Elastic):
    lag_frames = 15

    def __init__(self, *args):
        super().__init__(*args)
        self.limit = 10000
        self.log.device = self

    def mail(self, vm, *args):
        kind, s = struct.unpack("<2I", vm.mem_read(BUS, 8))
        super().mail(vm, *args)
        if kind == 6:
            src = self.streams[s][0]
            check(not self.log.used)
            self.log.s = s
            self.log.file.append(record(META, s, src.metadata))
            src.epoch = self.epoch
            self.current = src

    def flush(self, pos=None):
        check(pos is not None)
        if hasattr(self, "current"):
            check(
                self.current.saved * 64 == len(self.current)
                and not self.current.batches
            )
        self.until = self.now + self.trace[len(self.group_sizes) % len(self.trace)]
        self.group_sizes.append(len(self.log.rows))
        self.log.store(BARRIER, b"", self.log.take(self.now), self.until, pos)
        check(not self.log.used)


def replay_cost(path, source, reference, apart):
    with path.open("x+b", buffering=0) as f:
        file = File(f, SESSION)
        durations = []
        for _, body in scan(source, SESSION):
            i = len(file.times)
            for piece in split(body) if apart else (body,):
                file.append(piece)
            durations.append(sum(file.times[i:]))
        size = f.tell()
        out = Replay(f, SESSION)
        check(
            out.complete
            and out.rows == reference.rows
            and out.raw == reference.raw
            and out.meta == reference.meta
        )
        for s in out.meta:
            check(
                all(
                    out.fetch(s, i) == reference.fetch(s, i)
                    for i in range(out.saved[s])
                )
            )
        return dict(size=size, writes=len(file.times)), durations


def run(
    folder,
    build,
    sources,
    base,
    truth,
    name,
    sample,
    trace,
    capacity=48,
    benchmark=False,
    factory=File,
    channel_cls=Channel,
    reader_cls=Joint,
    firmware=None,
    pending_cls=Pending,
):
    cold = name == "cold"
    first = 0 if cold else 2
    fw = layout(
        build / (firmware or ("pd50-direct.elf" if name == "direct" else "pd50.elf"))
    )
    path = folder / (name + ".pi")
    with path.open("x+b", buffering=0) as f:
        file = factory(f, SESSION)
        log = pending_cls(file, first)
        streams = [(None, b"", b"")] * first
        for s in range(first, 4):
            src = sources[s]
            streams.append((channel_cls(log, s, src, sample[s], capacity), *src[1:]))
        d = reader_cls(fw, streams, EMPTY if cold else base.checkpoint, log, trace, 4)
        r = d.measure()
        active = [a for a, b, c in streams[first:]]
        r.update(
            depth=[a.peak for a in active],
            elapsed=d.now,
            confirmed=log.maximum,
            wait=d.waiting,
            output_bytes=log.peak,
            capacity=capacity,
            barriers=d.group_sizes,
        )
        times = dict(initial=file.times)
    with path.open("rb", buffering=0) as f:
        out = Replay(f, SESSION)
        stats = grade(out.rows, base, truth)
        if name == "direct":
            stats = {k: stats[k] for k in ("held", "mismatch")}
        r.update(
            grade=stats,
            saved=out.saved,
            published=len(out.rows),
            observations=len(out.raw),
            writes=out.count,
            mixed=out.mixed,
            size=out.end,
        )
        print(
            name,
            r["end"],
            r["depth"],
            r["published"],
            r["writes"],
            r["mixed"],
            stats,
            flush=True,
        )
        check(not out.tail and all(d.rows[k] == v for k, v in out.rows.items()))
        if r["end"][0] == 4:
            check(
                out.complete
                and r["end"] == [4, 3, 2059, 1]
                and d.learner() == base.learner()
                and out.rows == d.rows
                and len(out.rows) == (1664 if cold else 640)
                and not stats["mismatch"]
            )
            for s in out.meta:
                check(out.meta[s] == sources[s][1:])
                check(
                    b"".join(out.fetch(s, i)[:128] for i in range(out.saved[s]))
                    == bytes(sources[s][0])
                )
        else:
            check(r["end"][:2] in (["hold", "full"], ["hold", "overrun"]) or r["error"])
        if benchmark:
            check(out.complete)
            for i, apart in enumerate((False, True, True, False)):
                key = "split" if apart else "joint"
                info, durations = replay_cost(folder / f"{name}{i}.pi", f, out, apart)
                r[key] = info
                times.setdefault(key, []).append(durations)
    return r, times


def study(build):
    runs = {}
    clocks = {}
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        folder = Path(tmp)
        _, sources, base, truth = setup(build, folder)
        sample, trace = schedules()
        for name in ("cell", "direct", "cold"):
            runs[name], clocks[name] = run(
                folder, build, sources, base, truth, name, sample, trace, benchmark=True
            )
    return runs, clocks


if __name__ == "__main__":
    main(study)
