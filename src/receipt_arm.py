"""PD75. Capture the preceding write delay, not a forecast of the next one."""

from concurrent.futures import ProcessPoolExecutor
import io, json, tempfile, struct
from pathlib import Path
from .bundle import (
    BEGIN,
    META,
    DATA,
    OUTPUT,
    BARRIER,
    File,
    HDR,
    WAIT,
    TAG,
    Replay,
    Hold,
    require,
    record,
)
from .signal_tape import COUNTS
from .group_arm import WORST, grade
from .bundle_arm import SESSION, EMPTY, setup, check, layout, main
from .output_arm import Output, OutputFull, RAM
from .serial_output import Charged, SerialEngine, sources_from
from .drain_ring import Drain
from .guard_ring import delays, load


def restore(out):
    require(out.complete and out.version == b"PI75" and out.receipts[-1][0] == BARRIER)
    samples = [None] * 4
    trace = []
    times = [v[2] for v in out.receipts[1:]] + [0]
    for (kind, s, _), slots in zip(out.receipts, times, strict=True):
        if kind == META:
            samples[s] = dict(header=slots * 10, groups=[])
        elif kind == DATA:
            samples[s]["groups"].append([16, slots * 10])
        elif kind == BARRIER:
            trace.append(slots)
        elif kind == OUTPUT:
            require(slots == (WORST + 9) // 10)
    require(len(trace) == (7 if out.first == 0 else 2))
    for s in range(out.first, 4):
        require(len(samples[s]["groups"]) * 16 == COUNTS[s])
    return samples, trace, times[0]


class Receipt(File):
    extra = previous = 0

    def __init__(self, f, plan):
        super().__init__(f, SESSION)
        samples, trace, self.opening = plan
        self.trace = iter(trace)
        self.samples = samples
        self.groups = [iter(p["groups"]) if p else None for p in samples]

    def tick(self, s, i, t):
        self.board.invoke(3, s, i, t)

    def append(self, body):
        _, kind, s, *_ = HDR.unpack_from(body)
        if kind == META:
            self.board.invoke(7, s)
        offset = super().append(b"PI75" + body[4:] + WAIT.pack(self.previous))
        if kind == BEGIN:
            self.previous = self.opening
        elif kind == META:
            self.previous = (self.samples[s]["header"] + 9) // 10
        elif kind == DATA:
            self.previous = (next(self.groups[s])[1] + 9) // 10
        elif kind == OUTPUT:
            self.previous = (WORST + 9) // 10
        elif kind == BARRIER:
            self.previous = next(self.trace)
        return offset


class DeviceOutput(Output):
    def __init__(self, file, first, image):
        self.file = file
        self.board = file.board = SerialEngine(image)
        self.s = first
        self.maximum = 0
        self.board.invoke(7, first)
        self.board.vm.mem_write(RAM + 112, struct.pack("<I", 1559 if first else 0))
        file.append(record(BEGIN, first, pos=self.position()))

    def put(self, op, s, v):
        rc = self.board.invoke(op, s, t=self.device.now, v=v, expected=None)
        if rc == 1:
            raise OutputFull(self.used, len(v))
        check(rc == 0)

    def take(self, at):
        self.board.invoke(4, self.s, t=at)
        return self.board.state()[9]

    def store(self, kind, data, batch, done, pos=0):
        q = self.board
        q.invoke(5, self.s, kind, pos)
        state = q.state()
        check(batch == state[9])
        offset = self.file.append(q.payload(data))
        q.invoke(6, self.s, batch)
        self.file.extra += 8 * state[7]
        if state[10]:
            self.maximum = max(self.maximum, done - state[12])
        return offset


class Board(Charged):
    def pressure(self):
        return bool(self.log.board.state()[15])


def run_device(path, fw, images, media, sources, plan, first):
    samples, trace, opening = plan
    with path.open("x+b", buffering=0) as f:
        journal = Receipt(f, plan)
        log = DeviceOutput(journal, first, images[1])
        streams = [(None, b"", b"")] * first
        for s in range(first, 4):
            device = Drain(
                log, s, sources[s], samples[s], 240, image=images[0], kind="240"
            )
            streams.append((device, *sources[s][1:]))
        d = Board(fw, streams, media, log, trace, 4)
        r = d.measure()
        check(r["end"] == [4, 3, 2059, 1] and not log.used)
        check(next(journal.trace, None) is None)
        r["engine"] = log.board.stats()
        r["recorder"] = sum(sum(x[0].stats()["cost"]) for x in streams[first:])
        r["all_cpu"] = r["arm"] + r["recorder"] + sum(r["engine"]["cost"])
        r["finish"] = d.now + opening
        r["writes"] = len(journal.times)
        r["bytes"] = f.seek(0, 2)
        return r, journal.times, (d.learner(), d.store())


def repeat(path, dest, fw, images, media):
    with path.open("rb") as f:
        out = Replay(f, SESSION)
        plan = restore(out)
        return run_device(dest, fw, images, media, sources_from(out), plan, out.first)


def exercise(build, mode):
    timing = json.loads(Path("reports/pd57-v1/timing.json").read_text())
    images = (load(build / "pd65-240.elf"), load(build / "pd74.elf"))
    cold = mode == "cold"
    plan = delays(timing, cold, 3, 2)
    fw = layout(build / ("pd67-direct.elf" if mode == "direct" else "pd71.elf"))
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        dest = Path(tmp)
        _, sources, base, truth = setup(build, dest)
        path = dest / "original.pi"
        target = dest / "replayed.pi"
        media = EMPTY if cold else base.checkpoint
        r, t, original = run_device(
            path, fw, images, media, sources, plan, 0 if cold else 2
        )
        check(original[0] == base.learner())
        with path.open("rb") as f:
            out = Replay(f, SESSION)
            r["grade"] = grade(out.rows, base, truth)
            r["published"] = len(out.rows)
            r["observations"] = len(out.raw)
            check(not r["grade"]["mismatch"])
        data = path.read_bytes()
        bad = bytearray(data)
        bad[-TAG - 1] ^= 1
        for invalid in (bad, data[:-1]):
            try:
                restore(Replay(io.BytesIO(invalid), SESSION))
            except Hold:
                continue
            raise AssertionError("invalid archive accepted")
        again, ta, new = repeat(path, target, fw, images, media)
        with target.open("rb") as g:
            second = Replay(g, SESSION)
            r["match"] = dict(
                file=target.read_bytes() == data,
                model=new[0] == original[0],
                media=new[1] == original[1],
                rows=out.rows == second.rows,
                raw=out.raw == second.raw,
                net_finish=r["finish"] - plan[1][-1] == again["finish"],
            )
        r["last_wait"] = plan[1][-1]
        r["repeat_finish"] = again["finish"]
        print(mode, r["match"], r["all_cpu"], r["finish"], r["bytes"], flush=True)
        return r, dict(capture=t, repeat=ta)


def study(build):
    runs, times = {}, {}
    with ProcessPoolExecutor(3) as pool:
        jobs = {
            mode: pool.submit(exercise, build, mode)
            for mode in ("cell", "direct", "cold")
        }
        for mode, job in jobs.items():
            runs[mode], times[mode] = job.result()
    return runs, times


if __name__ == "__main__":
    main(study)
