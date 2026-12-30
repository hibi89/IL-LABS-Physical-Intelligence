"""PD61. Replay a serial recorder CPU and concurrent disk into the reader ARM."""

import json, tempfile
from pathlib import Path
from .queue_arm import Recorder, load, CAP, RAM, SIZE
from .bundle_cost import clock
from .bundle_arm import Channel, run, setup, check, main, Hold
from .signal_tape import COUNTS, packet
from .live_spool import PERIOD


class Sensor(Channel):
    sliced = False
    salvage = False

    def __init__(self, *args, image, packed, wide=False):
        super().__init__(*args)
        self.board = Recorder(image, packed, SIZE + 4 * int(self.sliced) + 4096 * wide)
        self.reset_schedule()

    def reset_schedule(self):
        self.max_bytes = self.max_service = 0
        self.jobs = self.schedule()
        self.buffer = None
        self.literal = 0
        self.recovery_steps = 0

    def incoming(self):
        return packet(self.s, self.arrived, bytes(next(self.source)))

    def batch_bytes(self):
        return bytes(self.board.vm.mem_read(RAM + 152, 2112))

    def schedule(self):
        cpu = 0
        due = PERIOD
        n = COUNTS[self.s]
        disk = None
        index = 0
        while self.saved < n:
            if disk is not None and (self.arrived == n or disk <= max(cpu, due)):
                yield disk, "done"
                self.board.ack()
                cpu = max(cpu, disk) + self.board.cost
                disk = None
                continue
            if (
                disk is None
                and self.arrived - self.saved >= 16
                and (not self.sliced or self.arrived == n or cpu < due)
            ):
                if self.sliced:
                    self.board.call(2)
                    cpu += self.board.cost
                    index += 1
                    self.recovery_steps += 1
                    if index < 16:
                        continue
                    self.buffer = self.batch_bytes()
                    index = 0
                else:
                    self.buffer = self.board.prepare()
                    cpu += self.board.cost
                count, ns = next(self.durations)
                check(count == 16)
                disk = cpu + (ns + 9) // 10
                yield cpu, "issue"
                continue
            check(self.arrived < n)
            cpu = max(cpu, due)
            v = self.incoming()
            prior = self.board.status()[0]
            ok = self.board.push(v)
            cpu += self.board.cost
            self.max_service = max(self.max_service, cpu - due)
            if cpu > due + PERIOD:
                yield due + PERIOD, "overrun"
                return
            if not ok:
                if self.salvage:
                    check(self.arrived % 16 == 0 and self.arrived > self.saved)
                    n = self.arrived
                    continue
                yield cpu, "full"
                return
            self.arrived += 1
            used, _, count, _ = self.board.status()
            self.literal += int(used - prior == (133 if self.board.packed else 132))
            self.peak = max(self.peak, count)
            self.max_bytes = max(self.max_bytes, used)
            due += PERIOD
        if n < COUNTS[self.s]:
            check(self.board.status()[2] == 0)
            yield cpu, "full"

    def advance(self, at):
        if not self.ends:
            self.future = next(self.jobs, None)
        while self.future and self.future[0] <= at:
            when, op = self.future
            if op == "issue":
                self.batch = self.log.take(self.epoch + when)
            elif op == "done":
                # The only input payload sent to the log is the firmware's decoded block.
                self.offsets.append(
                    self.log.store(2, self.buffer, self.batch, self.epoch + when)
                )
                self.saved += 16
                self.buffer = None
            else:
                raise Hold(op)
            self.future = next(self.jobs, None)
        self.ends.clear()
        if self.future:
            self.ends.append(self.future[0])

    def stats(self):
        return dict(
            bytes=self.max_bytes,
            frames=self.peak,
            service=self.max_service,
            arrived=self.arrived,
            stack=self.board.stack() if self.arrived else 0,
            cost=[sum(a) for a in self.board.costs],
        )


class Sliced(Sensor):
    sliced = True

    def stats(self):
        r = super().stats()
        r.update(
            literal=self.literal,
            steps=self.recovery_steps,
            step_max=max(self.board.costs[1], default=0),
        )
        return r


def study(build, sliced=False, wide=False):
    timing = json.loads(Path("reports/pd57-v1/timing.json").read_text())
    image = load(build / ("pd64.elf" if wide else "pd62.elf" if sliced else "pd60.elf"))
    runs = {}
    times = {}
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        folder = Path(tmp)
        _, sources, base, truth = setup(build, folder)
        for mode, stress in (
            ("cell", False),
            ("cell", True),
            ("direct", True),
            ("cold", True),
        ):
            for packed in ((0,) if wide else (0, 1, 2) if sliced else (0, 1)):
                key = (
                    mode
                    + ("_stall" if stress else "_normal")
                    + ("_adaptive" if packed == 2 else "_packed" if packed else "_raw")
                )
                dest = folder / key
                dest.mkdir()
                cold = mode == "cold"
                samples, trace, opening = clock(
                    timing["cold" if cold else "cell"]["joint"], cold, stress
                )
                devices = []

                def factory(*args):
                    obj = (Sliced if sliced else Sensor)(
                        *args, image=image, packed=packed, wide=wide
                    )
                    devices.append(obj)
                    return obj

                r, t = run(
                    dest,
                    build,
                    sources,
                    base,
                    truth,
                    mode,
                    samples,
                    trace,
                    capacity=CAP + 4096 * wide,
                    channel_cls=factory,
                )
                stats = [x.stats() for x in devices]
                r.update(
                    recorder=stats,
                    finish=r["elapsed"] + opening,
                    combined=r["total"] + sum(sum(v["cost"]) for v in stats),
                )
                print(
                    key,
                    r["finish"],
                    r["combined"],
                    [v["bytes"] for v in stats],
                    flush=True,
                )
                runs[key], times[key] = r, t
    return runs, times


if __name__ == "__main__":
    main(study)
