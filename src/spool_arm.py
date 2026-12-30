"""PD51. Stream durable chunks into the same ARM interrupt path."""

from contextlib import ExitStack
import hashlib, json, struct, tempfile
from pathlib import Path
from .frame_arm import Verified
from .group_arm import BUS, EMPTY
from .pipeline_arm import Groups, check, setup, layout, grade, identity, main
from .live_spool import Spool, Hold, PERIOD


class Live(Verified):
    def mail(self, vm, *args):
        kind, s = struct.unpack("<2I", vm.mem_read(BUS, 8))
        super().mail(vm, *args)
        if kind == 6:
            self.epoch = self.now + self.streams[s][0].header
            self.due = self.epoch + PERIOD * (1 + self.lag_frames)

    def inject(self, pc):
        src = self.streams[self.s][0]
        try:
            src.advance(self.now - self.epoch)
            if src.saved <= self.i:
                raise Hold("late")
            super().inject(pc)
        except Hold as exc:
            self.stop = ["hold", str(exc), self.s, self.i, src.arrived, src.saved]


class Elastic(Live):
    minimum = PERIOD

    def __init__(self, *args):
        super().__init__(*args)
        self.postponed = 0
        self.initial = []
        self.max_age = 0

    def inject(self, pc):
        src = self.streams[self.s][0]
        at = self.now - self.epoch
        try:
            src.advance(at)
        except Hold as exc:
            self.stop = ["hold", str(exc), self.s, self.i, src.arrived, src.saved]
            return
        if src.saved <= self.i:
            ready = src.ends[0] if src.ends else ((src.arrived // 16) + 1) * 16 * PERIOD
            check(ready > at)
            self.due = self.epoch + ready
            self.postponed += 1
            return
        if self.i == 0:
            self.initial.append(at)
        self.max_age = max(self.max_age, at - (self.i + 1) * PERIOD)
        planned = self.due
        super().inject(pc)
        if self.due is not None:
            baseline = self.epoch + (self.i + 1 + self.lag_frames) * PERIOD
            self.due = max(planned + self.minimum, baseline)

    def measure(self):
        r = super().measure()
        r.update(postponed=self.postponed, initial=self.initial, max_age=self.max_age)
        return r


class Catchup(Elastic):
    minimum = PERIOD // 2


def study(build, adaptive=False):
    trace = [
        (n + 9) // 10
        for n in json.loads(Path("reports/pd45-v1/timing.json").read_text())["ns"][3]
    ]
    sample = json.loads(Path("reports/pd49-v1/timing.json").read_text())["16"]
    keys = json.loads(Path("reports/pd49-v1/run.json").read_text())["keys"]
    runs = {}
    times = {}
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        folder = Path(tmp)
        _, sources, base, truth = setup(build, folder)
        fixed = (
            ("small", 32, 48),
            ("early", 48, 16),
            ("cell", 48, 48),
            ("direct", 48, 48),
            ("cold", 48, 48),
        )
        cases = (
            [
                (k, 48, 15)
                for k in ("cell", "direct", "catch_cell", "catch_direct", "cold")
            ]
            if adaptive
            else fixed
        )
        for name, cap, delay in cases:
            cls = (
                (Catchup if name.startswith("catch_") else Elastic)
                if adaptive
                else Live
            )
            fw = layout(
                build / ("pd50-direct.elf" if name.endswith("direct") else "pd50.elf")
            )
            cold = name == "cold"
            with ExitStack() as files:
                log = Groups(folder / (name + ".db"), identity(fw, sources), True)
                files.callback(log.close)
                if not cold:
                    for (s, k), row in base.rows.items():
                        if s < 2:
                            log.stage(s, row)
                    log.commit(1559)
                    log.times.clear()
                streams = []
                for i, src in enumerate(sources):
                    if not cold and i < 2:
                        streams.append((None, b"", b""))
                        continue
                    f = files.enter_context(
                        (folder / f"{name}{i}.rec").open("x+b", buffering=0)
                    )
                    streams.append((Spool(f, i, src, sample[i], cap), *src[1:]))
                d = cls(fw, streams, EMPTY if cold else base.checkpoint, log, trace, 4)
                d.lag_frames = delay
                r = d.measure()
                pub = log.published()
                active = [raw for raw, _, _ in streams if raw is not None]
                stats = grade(pub, base, truth)
                if name.endswith("direct"):
                    stats = {k: stats[k] for k in ("held", "mismatch")}
                r.update(
                    grade=stats,
                    depth=[v.peak for v in active],
                    saved=[v.saved for v in active],
                    published=len(pub),
                    position=log.position(),
                    elapsed=d.now,
                    wait=d.waiting,
                    confirmed=d.maximum,
                    header=sum(v.header for v in active),
                    capacity=cap,
                    lag_frames=delay,
                )
                print(
                    name,
                    r["end"],
                    r["depth"],
                    r["published"],
                    r["total"],
                    d.now,
                    stats,
                    flush=True,
                )
                if not adaptive:
                    check(not stats["mismatch"])
                if r["end"][0] == "hold":
                    check(
                        (adaptive or name in ("small", "early"))
                        and (adaptive or log.position() == 1559)
                        and (adaptive or d.store() == base.checkpoint)
                    )
                elif r["error"]:
                    check(r["error"][2] == 32)
                else:
                    check(
                        r["end"] == [4, 3, 2059, 1]
                        and d.learner() == base.learner()
                        and not d.queue
                        and pub.keys() == base.rows.keys()
                        and log.position() == 2059
                        and all(pub[k] == v for k, v in d.rows.items())
                    )
                    for v in active:
                        v.f.seek(0)

                        check(
                            not v.q
                            and keys[v.s]
                            == v.digest.hexdigest()
                            == hashlib.file_digest(v.f, "sha256").hexdigest()
                        )
                runs[name] = r
                times[name] = dict(sql=log.times, spool=[v.elapsed for v in active])
    return runs, dict(ns=times)


if __name__ == "__main__":
    main(study)
