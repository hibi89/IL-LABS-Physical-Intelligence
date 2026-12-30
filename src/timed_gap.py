"""PD67. Persist the interrupt deadlines of a gracefully halted stream."""

import hashlib, json, os, struct, tempfile, time, zlib
from pathlib import Path
from .bundle import Replay, Hold, require
from .bundle_arm import SESSION, run, setup, layout, BUS
from .bundle_cut import restart, WinnerChanged
from .drain_ring import Drain, Bounded
from .gap_arm import Gap
from .guard_ring import delays, load, main, check
from .live_spool import PERIOD

HEADER = struct.Struct("<4s32sII")
EVENT = struct.Struct("<II")


def encode(digest, due):
    events = []
    last = 0
    for i, t in enumerate(due):
        require(t > last)
        if t - last != PERIOD:
            events.append(EVENT.pack(i, t))
        last = t
    data = HEADER.pack(b"PD67", digest, len(due), len(events)) + b"".join(events)
    return data + struct.pack("<I", zlib.crc32(data))


def decode(digest, blob, saved):
    require(len(blob) >= HEADER.size + 4)
    magic, identity, n, count = HEADER.unpack_from(blob)
    require(
        magic == b"PD67" and digest == identity and 0 < n <= saved <= 384 and count <= n
    )
    require(
        len(blob) == HEADER.size + count * EVENT.size + 4
        and zlib.crc32(blob[:-4]) == int.from_bytes(blob[-4:], "little")
    )
    changes = dict(EVENT.iter_unpack(blob[HEADER.size : -4]))
    result = []
    for i in range(n):
        result.append(changes.get(i, (result[-1] if result else 0) + PERIOD))
    require(encode(digest, result) == blob)
    return result


def replay_class(deadlines):
    class Timed(Gap):
        def mail(self, vm, *args):
            kind = struct.unpack("<I", vm.mem_read(BUS, 4))[0]
            super().mail(vm, *args)
            if kind == 6:
                self.start_time = self.now
                self.due = self.start_time + deadlines[0]

        def inject(self, pc):
            super().inject(pc)
            if self.i < len(deadlines) and self.due is not None:
                self.due = self.start_time + deadlines[self.i]

    return Timed


def experiment(build, dest, mode, src, base, truth, timing, image):
    deadlines = []

    class TimedSource(Bounded):
        def mail(self, vm, *args):
            kind = struct.unpack("<I", vm.mem_read(BUS, 4))[0]
            super().mail(vm, *args)
            if kind == 6:
                self.start_time = self.now

        def inject(self, pc):
            before = self.i
            planned = self.due - self.start_time
            super().inject(pc)
            if self.i != before:
                check(before == len(deadlines))
                deadlines.append(planned)

    fw = "pd67-direct.elf" if mode == "direct" else "pd67.elf"
    profiles, trace, _ = delays(timing, False, 3, 3)

    def factory(*args):
        return Drain(*args, image=image, kind="240")

    r, t = run(
        dest,
        build,
        src,
        base,
        truth,
        mode,
        profiles,
        trace,
        capacity=240,
        channel_cls=factory,
        reader_cls=TimedSource,
        firmware=fw,
    )
    check(r["end"][:2] == ["hold", "full"] and r["end"][-2:] == [320, 320])
    path = dest / (mode + ".pi")
    side = path.with_suffix(".irq")
    digest = hashlib.sha256(path.read_bytes()).digest()
    blob = encode(digest, deadlines)
    then = time.perf_counter_ns()
    with side.open("xb", buffering=0) as f:
        check(f.write(blob) == len(blob))
        os.fsync(f.fileno())
    t["irq_ns"] = time.perf_counter_ns() - then
    with path.open("rb") as f:
        out = Replay(f, SESSION)
        check(not out.tail and not out.complete and out.saved[2] == 320)
        key = hashlib.sha256(path.read_bytes()).digest()
        persisted = side.read_bytes()
        due = decode(key, persisted, out.saved[2])
        check(due == deadlines)
        for wrong, broken in (
            (bytes(32), persisted),
            (key, persisted[:-1]),
            (key, persisted[:-1] + bytes([persisted[-1] ^ 1])),
        ):
            try:
                decode(wrong, broken, out.saved[2])
            except Hold:
                continue
            raise AssertionError("invalid timeline accepted")
        result = dict(
            end=r["end"],
            saved=out.saved,
            bytes=len(blob),
            events=(len(blob) - HEADER.size - 4) // EVENT.size,
            delivered=len(due),
            published=len(out.rows),
        )
        for name, cls in (("fixed", None), ("recorded", replay_class(due))):
            try:
                result[name] = restart(
                    out,
                    layout(build / fw),
                    base.checkpoint,
                    base.learner(),
                    diagnose=True,
                    device_cls=cls,
                )
            except WinnerChanged as exc:
                result[name] = dict(hold="winner_changed", detail=exc.detail)
        print(mode, result, flush=True)
        return result, t


def study(build):
    timing = json.loads(Path("reports/pd57-v1/timing.json").read_text())
    image = load(build / "pd65-240.elf")
    results, times = {}, {}
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        dest = Path(tmp)
        _, src, base, truth = setup(build, dest)
        for mode in ("cell", "direct"):
            results[mode], times[mode] = experiment(
                build, dest, mode, src, base, truth, timing, image
            )
    return results, times


if __name__ == "__main__":
    main(study)
