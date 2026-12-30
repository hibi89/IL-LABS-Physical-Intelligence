"""PD69. Recompute the whole run from a complete sealed acquisition."""

import hashlib, io, json, tempfile
from pathlib import Path
from .bundle import File, HDR, TICK, Replay, require, Hold
from .bundle_arm import Pending, BUS, SESSION, run, setup, layout, EMPTY
from .session_clock import PERIOD, pack
from .drain_ring import Drain, Bounded
from .frame_arm import Verified
from .guard_ring import load, main, check, delays


def digest(value):
    return hashlib.sha256(value).hexdigest()


class Journal(File):
    version = b"PI69"

    def suffix(self, kind):
        return b""

    def __init__(self, *args):
        super().__init__(*args)
        self.count = [0] * 4
        self.last = [0] * 4
        self.changes = [[] for _ in self.count]
        self.extra = 0

    def tick(self, s, i, t):
        check(i == self.count[s] and t > self.last[s])
        if t != self.last[s] + PERIOD:
            self.changes[s].append(TICK.pack(i, t))
        self.count[s] += 1
        self.last[s] = t

    def append(self, body):
        _, kind, s, n, a, b, pos = HDR.unpack_from(body)
        tail = b"".join(self.changes[s]) + self.suffix(kind)
        meta = pack(pos, self.count[s], len(self.changes[s]))
        offset = super().append(
            HDR.pack(self.version, kind, s, n, a, b, meta) + body[HDR.size :] + tail
        )
        self.changes[s].clear()
        self.extra += len(tail)
        return offset


class Capture(Bounded):
    def mail(self, vm, *args):
        kind = int.from_bytes(vm.mem_read(BUS, 4), "little")
        super().mail(vm, *args)
        if kind == 6:
            self.origin_clock = self.now

    def inject(self, pc):
        before = self.i
        planned = self.due - self.origin_clock
        super().inject(pc)
        if self.i != before:
            self.log.file.tick(self.s, before, planned)

    def measure(self):
        r = super().measure()
        r.update(
            timeline_bytes=self.log.file.extra,
            model=digest(self.learner()),
            media=digest(self.store()),
        )
        return r


class Source:
    def __init__(self, out, s):
        self.n = out.saved[s]
        self.fetch = lambda i: out.fetch(s, i)

    def __len__(self):
        return self.n * 64


class Observer:
    def __init__(self, first):
        self.pos = 0 if first == 0 else 1559
        self.rows = []
        self.raw = {}

    def position(self):
        return self.pos

    def read(self, s, k, data):
        check((s, k) not in self.raw)
        self.raw[s, k] = data
        return data

    def stage(self, s, row):
        self.rows.append((s, row[0]))


class Rebuild(Verified):
    def __init__(self, fw, out, media, timed):
        require(out.complete and out.version in (b"PI69", b"PI70"))
        self.clock = out.clock if timed else None
        inputs = [(None, b"", b"")] * out.first
        for s in range(out.first, 4):
            inputs.append((Source(out, s), *out.meta[s]))
        super().__init__(fw, inputs, media, Observer(out.first), [0], 4)
        self.limit = 10000

    def flush(self, pos=None):
        check(pos is not None)
        self.log.pos = pos
        self.log.rows.clear()

    def mail(self, vm, *args):
        kind = int.from_bytes(vm.mem_read(BUS, 4), "little")
        super().mail(vm, *args)
        if kind == 6 and self.clock:
            self.origin_clock = self.now
            self.due = self.now + self.clock.times[self.s][0]
            self.pauses = set(self.clock.pauses[self.s])

    def inject(self, pc):
        if self.clock and self.i in self.pauses:
            self.pauses.remove(self.i)
            self.until = self.due = self.origin_clock + self.clock.times[self.s][self.i]
            check(self.until > self.now)
            return
        super().inject(pc)
        if self.clock and self.due is not None and self.i not in self.pauses:
            self.due = self.origin_clock + self.clock.times[self.s][self.i]


def compare(a, b):
    keys = set(a) | set(b)
    return sum(a.get(k) != b.get(k) for k in keys)


def replay(fw, out, media, timed):
    d = Rebuild(fw, out, media, timed)
    r = d.measure()
    return dict(
        end=r["end"],
        model=digest(d.learner()),
        media=digest(d.store()),
        rows=len(d.rows),
        raw=len(d.log.raw),
        row_errors=compare(d.rows, out.rows),
        raw_errors=compare(d.log.raw, out.raw),
        winners=compare(
            {k: v[:4] for k, v in d.log.raw.items()},
            {k: v[:4] for k, v in out.raw.items()},
        ),
        arm=r["arm"],
    )


def capture(
    build,
    folder,
    sources,
    base,
    truth,
    timing,
    image,
    mode,
    reader=Capture,
    journal=Journal,
    physical="pd67.elf",
    pending=Pending,
):
    cold = mode == "cold"
    samples, trace, opening = delays(timing, cold, 3, 2)
    fw = "pd67-direct.elf" if mode == "direct" else physical
    devices = []

    def factory(*args):
        obj = Drain(*args, image=image, kind="240")
        devices.append(obj)
        return obj

    r, t = run(
        folder,
        build,
        sources,
        base,
        truth,
        mode,
        samples,
        trace,
        capacity=240,
        channel_cls=factory,
        reader_cls=reader,
        firmware=fw,
        factory=journal,
        pending_cls=pending,
    )
    r["recorder"] = sum(sum(d.stats()["cost"]) for d in devices)
    r["finish"] = r["elapsed"] + opening
    r["cpu"] = r["arm"] + r["recorder"]
    return folder / (mode + ".pi"), layout(build / fw), r, t


def study(build):
    timing = json.loads(Path("reports/pd57-v1/timing.json").read_text())
    image = load(build / "pd65-240.elf")
    runs, times = {}, {}
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        folder = Path(tmp)
        _, sources, base, truth = setup(build, folder)
        for mode in ("cell", "direct", "cold"):
            path, fw, r, t = capture(
                build, folder, sources, base, truth, timing, image, mode
            )
            media = EMPTY if mode == "cold" else base.checkpoint
            broken = Replay(io.BytesIO(path.read_bytes()[:-1]), SESSION)
            try:
                Rebuild(fw, broken, media, True)
            except Hold:
                pass
            else:
                raise AssertionError("partial session accepted")
            with path.open("rb") as f:
                out = Replay(f, SESSION)
                r["delivered"] = [len(v) for v in out.clock.times]
                r["pauses"] = [sorted(v) for v in out.clock.pauses]
                for name, timed in (("timed", True), ("fixed", False)):
                    v = replay(fw, out, media, timed)
                    v.update(
                        same_model=v["model"] == r["model"],
                        same_media=v["media"] == r["media"],
                    )
                    r[name] = v
                    print(mode, name, v, flush=True)
            runs[mode], times[mode] = r, t
    return runs, times


if __name__ == "__main__":
    main(study)
