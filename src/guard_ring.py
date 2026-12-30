"""PD65: pinned raw frames, CRC in recorder firmware, consecutive stalls."""

import json
import struct
import tempfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from .change_test import trial
from .bundle_arm import OutputFull, Joint
from .paired_queue import (
    Channel,
    Sliced,
    Recorder,
    RAM,
    load,
    check,
    clock,
    packet,
    run,
    setup,
    main,
)


class Ring(Recorder):
    def __init__(self, image, kind, stream):
        self.slots = 150 if kind == "150" else 240
        self.host = kind == "host"
        super().__init__(
            image, 0, 156 + 132 * self.slots, ram=20480 if self.slots == 150 else 32768
        )
        self.vm.mem_write(RAM + 16, struct.pack("<I", stream))

    def push(self, frame):
        check(len(frame) == (132 if self.host else 128))
        self.vm.mem_write(RAM + 20, frame)
        rc = self.call(1, None)
        check(rc in (0, 1))
        return rc == 0

    def pinned(self, n):
        _, head, count, _ = self.status()
        check(n <= count)
        first = min(n, self.slots - head)
        start = RAM + 156
        data = self.vm.mem_read(start + head * 132, first * 132) if first else b""
        if n > first:
            data += self.vm.mem_read(start, (n - first) * 132)
        return bytes(data)


class Guard(Sliced):
    def __init__(self, *args, image, kind):
        Channel.__init__(self, *args)
        self.board = Ring(image, kind, self.s)
        self.reset_schedule()

    def incoming(self):
        return super().incoming() if self.board.host else bytes(next(self.source))

    def batch_bytes(self):
        check(self.board.status()[3] == 16)
        return self.board.pinned(16)

    def stats(self):
        result = super().stats()
        result.update(
            ram=self.board.ram, static=self.board.size, rom=len(self.board.code)
        )
        check(result["static"] + result["stack"] <= result["ram"])
        return result


def faults(image, kind, frames):
    q = Ring(image, kind, 2)
    for f in frames[:16]:
        check(q.push(f[:128]))
    check(q.pinned(16) == b"".join(frames[:16]))
    detected = []
    for offset, rc in ((156, 3), (156 + 128, 3), (16, 3), (152, 4)):
        addr = RAM + offset
        original = bytes(q.vm.mem_read(addr, 1))
        q.vm.mem_write(addr, bytes([original[0] ^ 1]))
        q.call(2, rc)
        q.call(3, 4)
        check(q.status() == (2112, 0, 16, 0))
        q.vm.mem_write(addr, original)
        detected.append(rc)
    for _ in range(16):
        q.call(3, 4)
        q.call(2)
    q.call(2, 2)
    q.ack()
    q.call(3, 4)
    return detected


def delays(timing, cold, pos, length):
    samples, trace, opening = clock(
        timing["cold" if cold else "cell"]["joint"], cold, False
    )
    for idx in range(pos, pos + length):
        samples[2]["groups"][idx][1] = 36414500
    return samples, trace, opening


def sweep(images, timing):
    rows = []
    audits = {}
    for seed in (3201, 6301):
        raw = (
            np.random.default_rng(seed).integers(-32768, 32768, 24576, dtype="<i2")
            if seed == 6301
            else np.asarray(trial(seed, False, "unknown")[0], dtype="<i2").ravel()
        )
        frames = [packet(2, i, v.tobytes()) for i, v in enumerate(raw.reshape(384, 64))]
        for kind, image in images.items():
            if kind != "host" and seed == 3201:
                audits[kind] = faults(image, kind, frames)
            for pos, length in [(i, 2) for i in range(23)] + [(3, 1), (3, 3)]:
                profile = delays(timing, False, pos, length)[0][2]
                log = SimpleNamespace(file=SimpleNamespace(f=None))
                s = Guard(
                    log,
                    2,
                    (raw, b"", b""),
                    profile,
                    150 if kind == "150" else 240,
                    image=image,
                    kind=kind,
                )
                status = "ok"
                for _, op in s.jobs:
                    if op == "issue":
                        continue
                    if op != "done":
                        status = op
                        break
                    check(
                        s.buffer
                        == s.batch_bytes()
                        == b"".join(frames[s.saved : s.saved + 16])
                    )
                    s.saved += 16
                    s.buffer = None
                pending = s.arrived - s.saved
                check(s.board.status()[2] == pending)
                check(s.board.pinned(pending) == b"".join(frames[s.saved : s.arrived]))
                if status == "ok":
                    check(s.saved == s.arrived == 384)
                rows.append(
                    dict(
                        seed=seed,
                        kind=kind,
                        pos=pos,
                        length=length,
                        status=status,
                        saved=s.saved,
                        pending=pending,
                        **s.stats(),
                    )
                )
            print(seed, kind, len(rows), flush=True)
    return dict(faults=audits, rows=rows)


def connected(build, images, timing, channel=Guard, reader=Joint, recover=None):
    runs = {}
    times = {}
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        folder = Path(tmp)
        _, sources, base, truth = setup(build, folder)
        for mode, kind, length in (
            ("cell", "240", 2),
            ("cell", "host", 2),
            ("direct", "240", 2),
            ("cold", "240", 2),
            ("cell", "240", 3),
            *([("direct", "240", 3)] if recover else []),
        ):
            key = f"{mode}_{kind}_{length}"
            dest = folder / key
            dest.mkdir()
            samples, trace, opening = delays(timing, mode == "cold", 3, length)
            devices = []

            def factory(*args):
                obj = channel(*args, image=images[kind], kind=kind)
                devices.append(obj)
                return obj

            try:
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
                    reader_cls=reader,
                )
            except OutputFull as exc:
                runs[key] = dict(
                    end=["hold", "output_full"],
                    used=exc.used,
                    extra=exc.extra,
                    recorder=[x.stats() for x in devices],
                )
                print(key, "output_full", exc.used, exc.extra, flush=True)
                continue
            if recover and length == 3:
                recover(dest, mode, build, sources, base, r)
            stats = [x.stats() for x in devices]
            r.update(
                recorder=stats,
                finish=r["elapsed"] + opening,
                combined=r["total"] + sum(sum(v["cost"]) for v in stats),
            )
            print(key, r["finish"], r["combined"], flush=True)
            runs[key], times[key] = r, t
    return runs, times


def study(build):
    timing = json.loads(Path("reports/pd57-v1/timing.json").read_text())
    images = {k: load(build / f"pd65-{k}.elf") for k in ("150", "240", "host")}
    results = sweep(images, timing)
    results["paired"], times = connected(build, images, timing)
    return results, times


if __name__ == "__main__":
    main(study)
