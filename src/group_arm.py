"""PD45. Interruptible foreground stalls for durable external receipts."""

import argparse, hashlib, json, struct, tempfile
from pathlib import Path
from .observe_arm import (
    Logged,
    Probe,
    EMPTY,
    check,
    layout,
    inputs,
    material,
    save,
    trial,
)
from .boot_arm import BUS
from .group_log import Groups

P95 = 181140
WORST = 732180


class Station(Logged):
    def __init__(self, fw, streams, media, log, limit, delay):
        super().__init__(fw, streams, {}, media, 1e8)
        self.log = log
        self.limit = limit
        self.storage_delay = delay
        self.until = self.waiting = self.during = self.maximum = 0
        self.oldest = None
        self.group_sizes = []

    def measure(self):
        r = super().measure()
        r["arm"] -= self.waiting
        r["delays"]["storage"] = self.waiting
        return r

    def block(self, vm, pc, size, ctx):
        if not self.handler and self.now < self.until:
            target = self.until if self.due is None else min(self.until, self.due)
            delta = max(0, target - self.now)
            self.waiting += delta
            self.now += delta
        if not self.handler and self.retire():
            vm.emu_stop()
            return
        super().block(vm, pc, size, ctx)

    def retire(self):
        return False

    def inject(self, pc):
        if self.now < self.until:
            self.during += 1
        super().inject(pc)

    def flush(self, pos=None):
        self.group_sizes.append(len(self.log.rows))
        self.log.commit(pos)
        self.until = self.now + self.storage_delay
        if self.oldest is not None:
            self.maximum = max(self.maximum, self.until - self.oldest)
            self.oldest = None

    def mail(self, vm, *args):
        kind, s, at, pos, n = struct.unpack("<5I", vm.mem_read(BUS, 20))
        if kind == 8:
            self.answer(int(n == pos and self.log.position() >= pos))
            return
        if kind == 7:
            check(n == pos)
            self.flush(pos)
            self.answer(pos)
            return
        super().mail(vm, *args)
        if kind == 3:
            if self.oldest is None:
                self.oldest = self.now
            for j in range(n):
                row = struct.unpack("<3I9i", vm.mem_read(BUS + 284 + 48 * j, 48))
                self.log.stage(s, row)
            if len(self.log.rows) >= self.limit:
                self.flush()


def identity(fw, streams):
    h = hashlib.sha256(fw[0][0] + b"100Mohm")
    for stream in streams:
        for field in stream:
            data = bytes(field)
            h.update(struct.pack("<Q", len(data)) + data)
    return h.hexdigest()


def setup(build, folder):
    fw = layout(build / "pd45.elf")
    src = folder / "signals"
    material(src)
    streams = inputs(src, (1, fw[0][0]))[0]
    base = Probe(layout(build / "pd42.elf"), streams, {}, EMPTY, 1e8)
    check(base.measure()["end"] == [4, 3, 2059, 1])
    media = base.checkpoint
    check(
        max(struct.unpack_from("<I", media, i + 232 + 12)[0] for i in (0, 8192)) == 1559
    )
    truth = trial(3201, False, "unknown")[1]
    return fw, streams, base, truth


def grade(rows, base, truth):
    wrong = []
    fallback = abstain = held = 0
    solo = []
    for key, v in rows.items():
        s, k = key
        ref = base.rows[key]
        if v[:4] != ref[:4] or v[6] != ref[6]:
            wrong.append([s, k])
        if s == 2 and not v[3]:
            fallback += v[7]
            abstain += int(v[5] < 0)
            if v[5] >= 0 and v[5] != truth[k // 48]:
                solo.append(k)
        if s >= 2:
            held += int(v[6] < 0)
    return dict(
        mismatch=wrong, race_wrong=solo, fallback=fallback, abstain=abstain, held=held
    )


def study(build):
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        folder = Path(tmp)
        fw, streams, base, truth = setup(build, folder)
        tag = identity(fw, streams)
        runs = []
        latency = []
        for cold, limit, delay in (
            [(False, 64, 0)]
            + [(False, k, t) for t in (P95, WORST) for k in (1, 16, 64)]
            + [(True, 64, P95)]
        ):
            path = folder / f"{len(runs)}.db"
            log = Groups(path, tag, True)
            try:
                # Warm tests import the approved PD42 image and its completed prefix.
                if not cold:
                    for (s, k), row in base.rows.items():
                        if s < 2:
                            log.stage(s, row)
                    log.commit(1559)
                    log.times.clear()
                d = Station(
                    fw, streams, EMPTY if cold else base.checkpoint, log, limit, delay
                )
                r = d.measure()
                pub = log.published()
                check(all(pub[k] == v for k, v in d.rows.items() if k in pub))
                if r["end"][0] == 4:
                    check(
                        r["end"] == [4, 3, 2059, 1]
                        and log.position() == 2059
                        and pub.keys() == base.rows.keys()
                        and base.learner() == d.learner()
                        and not log.rows
                        and not log.raw
                    )
                else:
                    check(r["error"] and r["error"][2] == 32)
                stats = grade(pub, base, truth)
                r.update(
                    cold=cold,
                    limit=limit,
                    delay=delay,
                    published=len(pub) - (0 if cold else 1024),
                    pending=len(log.rows),
                    wait=d.waiting,
                    irq_wait=d.during,
                    max_confirmation=d.maximum,
                    groups=d.group_sizes,
                    grade=stats,
                )
                runs.append(r)
                latency.append(log.times)
                print(
                    cold,
                    limit,
                    delay,
                    r["end"],
                    r["error"],
                    r["published"],
                    r["peak"],
                    d.during,
                    d.maximum,
                    stats,
                    flush=True,
                )
            finally:
                log.close()
    return dict(rom=len(fw[0][0]), static=fw[0][3], runs=runs), dict(ns=latency)


def main(fn):
    p = argparse.ArgumentParser()
    p.add_argument("build", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = p.parse_args()
    r, t = fn(a.build)
    if a.out:
        save(a.out, r, t)
    else:
        check(r == json.loads((a.replay / "run.json").read_text()))


if __name__ == "__main__":
    main(study)
