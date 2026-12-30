"""PD68. Store the reader schedule inside each stream-2 raw transaction."""

import io, json, tempfile
from pathlib import Path
from .bundle import File, HDR, DATA, TIMED, TICK, TAG, scan, Replay, Hold
from .bundle_arm import SESSION, run, setup, layout, BUS
from .bundle_cut import restart, WinnerChanged, same
from .drain_ring import Drain, Bounded
from .guard_ring import delays, load, main, check
from .timed_gap import replay_class, PERIOD


class TimedFile(File):
    def __init__(self, *args):
        super().__init__(*args)
        self.count = self.extra = self.last = 0
        self.changes = []

    def tick(self, i, t):
        check(i == self.count and t > self.last)
        if t != self.last + PERIOD:
            self.changes.append(TICK.pack(i, t))
        self.count += 1
        self.last = t

    def append(self, body):
        magic, kind, s, n, a, b, pos = HDR.unpack_from(body)
        if kind != DATA or s != 2:
            return super().append(body)
        meta = self.count + (len(self.changes) << 16)
        tail = b"".join(self.changes)
        timed = HDR.pack(magic, TIMED, s, n, a, b, meta) + body[HDR.size :] + tail
        offset = super().append(timed)
        self.extra += len(tail)
        self.changes.clear()
        return offset


class Reader(Bounded):
    def mail(self, vm, *args):
        kind = int.from_bytes(vm.mem_read(BUS, 4), "little")
        super().mail(vm, *args)
        if kind == 6:
            self.origin_clock = self.now

    def inject(self, pc):
        before = self.i
        planned = self.due - self.origin_clock
        super().inject(pc)
        if self.s == 2 and self.i != before:
            self.log.file.tick(before, planned)

    def measure(self):
        r = super().measure()
        r["timeline_bytes"] = self.log.file.extra
        return r


def audit(data, fw, base):
    entries = list(scan(io.BytesIO(data), SESSION))
    start, last = entries[-1]
    check(HDR.unpack_from(last)[1] == TIMED)
    before = Replay(io.BytesIO(data[:start]), SESSION)
    full = Replay(io.BytesIO(data), SESSION)
    check(full.saved[2] == before.saved[2] + 16 and not full.complete)
    for n in range(len(last) + TAG):
        test = Replay(io.BytesIO(data[: start + n]), SESSION)
        same(test, before)
        check(test.deadlines == before.deadlines and test.tail == n)
    target, body = next(
        (at, b)
        for at, b in entries
        if HDR.unpack_from(b)[1] == TIMED and HDR.unpack_from(b)[-1] >> 16
    )
    bad = bytearray(data)
    bad[target + len(body) - 1] ^= 1
    try:
        Replay(io.BytesIO(bad), SESSION)
    except Hold:
        pass
    else:
        raise AssertionError("damaged schedule accepted")
    result = dict(cuts=len(last) + TAG)
    for name, out in (("partial", test), ("full", full)):
        check(out.deadlines)
        try:
            stats = restart(
                out,
                fw,
                base.checkpoint,
                base.learner(),
                diagnose=True,
                device_cls=replay_class(out.deadlines),
            )
        except WinnerChanged as exc:
            stats = dict(hold="winner_changed", detail=exc.detail)
        result[name] = dict(saved=out.saved[2], delivered=len(out.deadlines), **stats)
    return result


def study(build):
    timing = json.loads(Path("reports/pd57-v1/timing.json").read_text())
    image = load(build / "pd65-240.elf")

    def factory(*args):
        return Drain(*args, image=image, kind="240")

    runs, times = {}, {}
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        folder = Path(tmp)
        _, sources, base, truth = setup(build, folder)
        for pos, length in ((3, 2), (3, 3), (0, 3)):
            for mode in (
                ("cell", "direct", "cold") if length == 2 else ("cell", "direct")
            ):
                key = f"{mode}_{pos}_{length}"
                dest = folder / key
                dest.mkdir()
                samples, trace, opening = delays(timing, mode == "cold", pos, length)
                fw = "pd67-direct.elf" if mode == "direct" else "pd67.elf"
                r, t = run(
                    dest,
                    build,
                    sources,
                    base,
                    truth,
                    mode,
                    samples,
                    trace,
                    capacity=240,
                    channel_cls=factory,
                    reader_cls=Reader,
                    firmware=fw,
                    factory=TimedFile,
                )
                if length == 3:
                    r["restart"] = audit(
                        (dest / (mode + ".pi")).read_bytes(), layout(build / fw), base
                    )
                print(key, r["timeline_bytes"], r.get("restart"), flush=True)
                runs[key], times[key] = r, t
    return runs, times


if __name__ == "__main__":
    main(study)
