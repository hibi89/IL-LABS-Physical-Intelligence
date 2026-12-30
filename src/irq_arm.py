"""PD35. Cooperative emulator scheduling, preemptive firmware input."""

import argparse, json, struct, tempfile, hashlib
from collections import Counter
from pathlib import Path
from .boot_arm import (
    Boot,
    BUS,
    EMPTY,
    image,
    uc,
    ar,
    ELFFile,
    exercise,
    material,
    inputs,
    check,
    save,
)

ADC = BUS + 1024
STOP = 65534


def layout(path):
    with path.open("rb") as f:
        symbols = {
            s.name: (s["st_value"] & ~1, s["st_size"])
            for s in ELFFile(f).get_section_by_name(".symtab").iter_symbols()
        }
    return image(path), symbols


class Device(Boot):
    def __init__(
        self, firmware, streams, period, rows, store=EMPTY, fault=None, cut=False
    ):
        elf, self.sym = firmware
        super().__init__(elf, store)
        self.code = elf[0]
        self.irq = struct.unpack_from("<I", self.code, 64)[0]
        check(self.irq == self.sym["sensor_irq"][0] + 1)
        self.rows = rows
        self.streams = streams
        self.probes = [
            {
                struct.unpack_from("<Q", p, i)[0]: p[i + 8 : i + 264]
                for i in range(0, len(p), 264)
            }
            for _, p, _ in streams
        ]
        self.fault = fault
        self.period = period
        self.cut = cut
        self.cache = {}
        self.now = self.isr = self.total = self.peak = self.lag = self.duplicates = 0
        self.due = None
        self.handler = False
        self.stop = None
        self.where = Counter()
        self.start = []
        self.error = None
        self.vm.hook_add(uc.UC_HOOK_BLOCK, self.block)
        for addr, cb in [(self.wait, self.mail), (self.sym["adc_idle"][0], self.idle)]:
            self.vm.hook_add(uc.UC_HOOK_CODE, cb, begin=addr, end=addr)

    def word(self, key):
        return struct.unpack("<I", self.vm.mem_read(self.sym[key][0], 4))[0]

    def block(self, vm, pc, size, _):
        if not self.handler and self.due is not None and self.now >= self.due:
            self.stop = "tick"
            vm.emu_stop()
            return
        key = (pc, size)
        if key not in self.cache:
            n = 0
            end = pc + size
            while pc < end:
                pc += 4 if self.code[pc + 1] >= 232 else 2
                n += 1
            check(pc == end)
            self.cache[key] = n
        self.now += self.cache[key]

    def idle(self, vm, *_):
        # The IRQ can arrive between the firmware's empty check and NOP.
        head, tail, fault = struct.unpack(
            "<III", vm.mem_read(self.sym["capture"][0], 12)
        )
        if head != tail or fault:
            return
        check(self.due is not None)
        self.now = max(self.now, self.due)

    def mail(self, vm, *_):
        kind, s, at, pos, n = struct.unpack("<5I", vm.mem_read(BUS, 20))
        raw, _, labels = self.streams[s]
        if kind == 1:
            self.answer(128, self.probes[s][at])
        elif kind == 6:
            check(n == 64 and at <= len(raw) and self.due is None)
            self.s = s
            self.i = at // 64
            self.start.append([s, self.i, pos])
            if at < len(raw):
                self.due = self.now + self.period
            self.answer(len(raw))
        elif kind == 3:
            check(0 < n <= 4 and self.error is None)
            feedback = []
            for i in range(n):
                row = list(struct.unpack("<3I9i", vm.mem_read(BUS + 284 + 48 * i, 48)))
                key = (s, row[0])
                if key in self.rows:
                    check(self.rows[key] == row)
                    self.duplicates += 1
                self.rows[key] = row
                if labels:
                    feedback.append(-1 if row[3] else labels[row[0] // 48])
            self.answer(n, struct.pack("<" + "h" * len(feedback), *feedback))
        elif kind in (4, 5):
            self.stop = [kind, s, pos, n]
            vm.emu_stop()
        else:
            raise ValueError(kind)

    def frame_payload(self, raw, i):
        return raw[i * 64 : i * 64 + 64].tobytes()

    def inject(self, pc):
        vm = self.vm
        stream, i = self.s, self.i
        raw = self.streams[stream][0]
        self.lag = max(self.lag, self.now - self.due)
        if self.cut and self.word("pos") >= 160:
            self.stop = ["cut", self.word("pos")]
            return
        check(self.lag < self.period)
        phase = "other"
        for key in [
            "page_save",
            "program",
            "erase",
            "newest",
            "patch",
            "auto_calibrate",
            "wait_frame",
        ]:
            # Optimized builds may inline the entire function into its caller.
            if key not in self.sym:
                continue
            begin, size = self.sym[key]
            if begin <= pc < begin + size:
                phase = key
                break
        if phase == "other" and vm.mem_read(self.r + 29, 1)[0] == 4:
            phase = "label_phase"
        self.where[phase] += 1
        bad = self.fault if stream == 0 and i == 10 else None
        payload = self.frame_payload(raw, i)
        number = i + {"missing": 1, "duplicate": -1}.get(bad, 0)
        vm.mem_write(
            ADC,
            struct.pack(
                "<4I",
                stream + (bad == "channel"),
                number,
                64 - (bad == "length") if payload else 0,
                999,
            )
            + payload,
        )
        before = self.now
        ctx = vm.context_save()
        sp = vm.reg_read(ar.UC_ARM_REG_SP)
        vm.reg_write(ar.UC_ARM_REG_SP, (sp - 104) & ~7)
        vm.reg_write(ar.UC_ARM_REG_LR, STOP | 1)
        # Exception entry must not inherit an interrupted Thumb IT block.
        # The foreground xPSR (including IT bits) is restored with ctx.
        xpsr = vm.reg_read(ar.UC_ARM_REG_XPSR)
        if xpsr & 0x0600FC00:
            vm.reg_write(ar.UC_ARM_REG_XPSR, xpsr & ~0x0600FC00)
        self.handler = True
        try:
            vm.emu_start(self.irq, STOP, count=10000)
        except uc.UcError as exc:
            raise ValueError(
                (
                    pc,
                    self.irq,
                    vm.reg_read(ar.UC_ARM_REG_PC),
                    hex(vm.reg_read(ar.UC_ARM_REG_XPSR)),
                    self.s,
                    self.i,
                )
            ) from exc
        check(vm.reg_read(ar.UC_ARM_REG_PC) == STOP)
        vm.context_restore(ctx)
        self.handler = False
        self.isr += self.now - before
        self.total += 1
        head, tail, fault = struct.unpack(
            "<III", vm.mem_read(self.sym["capture"][0], 12)
        )
        self.peak = max(self.peak, head - tail)
        ack = struct.unpack("<I", vm.mem_read(ADC + 12, 4))[0]
        check(ack == (31 if fault else 0) and 0 <= head - tail <= 32)
        if fault:
            self.error = [stream, i, head - tail]
            self.due = None
        else:
            check(not bad and head == i + 1)
            self.i += 1
            self.due = self.due + self.period if self.i * 64 < len(raw) else None

    def run(self):
        for _ in range(1500):
            self.stop = None
            self.vm.emu_start(self.pc | 1, STOP, count=20000000)
            self.pc = self.vm.reg_read(ar.UC_ARM_REG_PC)
            if self.stop == "tick":
                self.inject(self.pc)
            if self.stop != "tick":
                check(self.stop is not None)
                return dict(
                    end=self.stop,
                    starts=self.start,
                    irq=self.total,
                    peak=self.peak,
                    lag=self.lag,
                    isr=self.isr,
                    where=dict(self.where),
                    error=self.error,
                    events=len(self.rows),
                    duplicates=self.duplicates,
                    stack=self.stack(),
                )
        raise ValueError("interrupt limit")


def study(build, chunks=False):
    fw = layout(build / ("pd36.elf" if chunks else "pd35.elf"))
    ref = image(build / "pd34.elf")
    expected = {
        (s, k): json.loads(row)
        for s, k, row in json.loads(Path("reports/pd29-v1/run.json").read_text())[
            "rows"
        ]
    }
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        p = Path(tmp) / "data"
        material(p)
        streams = inputs(p, (1, ref[0]))[0]
        # Verify the learner digest from a completed reference boot.
        model_digest = json.loads(Path("reports/pd34-v1/run.json").read_text())["model"]

        class Digest:
            def __eq__(self, other):
                return hashlib.sha256(other).hexdigest() == model_digest

        _, media = exercise(ref, streams, expected, Digest(), False)
        result = {"rom": len(fw[0][0]), "static": fw[0][3]}
        for scenario in [
            64000,
            32000,
            8000,
            "cut",
            "missing",
            "duplicate",
            "channel",
            "length",
        ]:
            rows = {}
            d = Device(
                fw,
                streams,
                scenario if isinstance(scenario, int) else 64000,
                rows,
                fault=(
                    scenario
                    if scenario in ("missing", "duplicate", "channel", "length")
                    else None
                ),
                cut=scenario == "cut",
            )
            r = d.run()
            result[str(scenario)] = r
            print(scenario, r, flush=True)
            if scenario == "cut":
                check(r["end"][0] == "cut")
                d = Device(fw, streams, 64000, rows, d.store())
                r = d.run()
                print("recovered", r, flush=True)
                result["resume"] = r
                check(r["duplicates"] > 0)
            if r["end"][0] == 4:
                check(scenario in (64000, 32000, 8000, "cut"))
                check(
                    r["end"] == [4, 3, 2059, 1]
                    and rows == expected
                    and d.store() == media
                    and Digest() == d.learner()
                )
                if scenario != "cut":
                    check(r["irq"] == 1248 and r["duplicates"] == 0)
            else:
                check(r["end"][0] == 5 and r["end"][3] in (31, 231) and r["error"])
                check(all(expected[k] == v for k, v in rows.items()))
                if isinstance(scenario, int):
                    check(r["error"][2] == 32)
                else:
                    check(scenario != "cut" and r["error"][:2] == [0, 10])
        return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("build", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    p.add_argument("--chunks", action="store_true")
    a = p.parse_args()
    r = study(a.build, a.chunks)
    if a.out:
        save(a.out, r, {})
    else:
        check(r == json.loads((a.replay / "run.json").read_text()))
