"""PD55. One ordered timeline for durable sensor and result writes."""

from contextlib import ExitStack
import struct, tempfile
from pathlib import Path
from .gap_arm import schedules, prime, SESSION, SealedSpool, Prefix
from .spool_arm import (
    Elastic,
    Groups,
    grade,
    layout,
    setup,
    main,
    check,
    EMPTY,
    BUS,
    Hold,
)


class Timeline:
    def __init__(self, shared):
        self.shared = shared
        self.last = -1
        self.done = {}
        self.ops = []

    def submit(self, kind, at, duration):
        check(at >= self.last and duration > 0)
        lane = "disk" if self.shared else kind
        start = max(self.done.get(lane, 0), at)
        self.ops.append([kind, at, start, start + duration])
        self.last = at
        self.done[lane] = start + duration
        return self.done[lane]


class Channel(SealedSpool):
    def reserve(self, now, duration):
        return self.bus.submit("input", self.origin + now, duration) - self.origin


class Shared(Elastic):
    lag_frames = 15

    def mail(self, vm, *args):
        kind, s = struct.unpack("<2I", vm.mem_read(BUS, 8))
        super().mail(vm, *args)
        if kind == 6:
            src = self.streams[s][0]
            check(
                not self.queue
                and self.bus.submit("input", self.now, src.header) == self.epoch
            )
            src.origin = self.epoch
            src.bus = self.bus
            self.current = src

    def flush(self, pos=None):
        if hasattr(self, "current"):
            try:
                self.current.advance(self.now - self.epoch)
            except Hold as exc:
                self.stop = [
                    "hold",
                    str(exc),
                    self.s,
                    self.i,
                    self.current.arrived,
                    self.current.saved,
                ]
                self.vm.emu_stop()
                return
        super().flush(pos)

    def reserve_output(self, duration):
        return self.bus.submit("output", self.now, duration)


def run(
    folder,
    build,
    sources,
    base,
    truth,
    name,
    cold,
    direct,
    shared,
    stress,
    cap=48,
    device=Shared,
):
    sample, trace = schedules()
    if stress:
        i = trace.index(max(trace))
        trace = trace[i:] + trace[:i]
    fw = layout(build / ("pd50-direct.elf" if direct else "pd50.elf"))
    with ExitStack() as files:
        log = Groups(folder / (name + ".db"), SESSION.hex() + name, True)
        files.callback(log.close)
        if not cold:
            prime(log, base)
        streams = []
        active = []
        for i, src in enumerate(sources):
            if i < 2 and not cold:
                streams.append((None, b"", b""))
                continue
            f = files.enter_context(
                (folder / f"{name}{i}.rec").open("x+b", buffering=0)
            )
            channel = Channel(f, i, src, sample[i], cap, SESSION)
            active.append(channel)
            streams.append((channel, *src[1:]))
        d = device(fw, streams, EMPTY if cold else base.checkpoint, log, trace, 4)
        d.bus = Timeline(shared)
        r = d.measure()
        pub = log.published()
        stats = grade(pub, base, truth)
        if direct:
            stats = {k: stats[k] for k in ("held", "mismatch")}
        r.update(
            grade=stats,
            elapsed=d.now,
            confirmed=d.maximum,
            wait=d.waiting,
            high=d.high,
            depth=[v.peak for v in active],
            saved=[v.saved for v in active],
            published=len(pub),
            position=log.position(),
            ops=d.bus.ops,
        )
        print(name, r["end"], r["depth"], r["published"], d.now, stats, flush=True)
        for src in active:
            recovered = Prefix(src.f, SESSION, src.s)
            check(recovered.saved == src.saved)
        check(all(pub[k] == v for k, v in d.rows.items() if k in pub))
        if r["end"][0] == 4:
            check(
                r["end"] == [4, 3, 2059, 1]
                and d.learner() == base.learner()
                and not d.queue
                and pub.keys() == base.rows.keys()
                and log.position() == 2059
                and all(not v.q and v.saved * 64 == len(v) for v in active)
            )
        else:
            check(
                r["end"][:2] == ["hold", "full"] or (r["error"] and r["error"][2] == 32)
            )
        return r, dict(ns=log.times, input_ns=[v.elapsed for v in active])


def study(build):
    runs = {}
    times = {}
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        folder = Path(tmp)
        _, sources, base, truth = setup(build, folder)
        for shared, stress in ((False, False), (True, False), (True, True)):
            for mode in (("cell", "direct") if stress else ("cell", "direct", "cold")):
                name = ("stress" if stress else "one" if shared else "two") + "_" + mode
                runs[name], times[name] = run(
                    folder,
                    build,
                    sources,
                    base,
                    truth,
                    name,
                    mode == "cold",
                    mode == "direct",
                    shared,
                    stress,
                )
    return runs, times


if __name__ == "__main__":
    main(study)
