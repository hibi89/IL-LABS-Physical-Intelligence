"""Exercise PD34 via its vector table and a peripheral mailbox only."""

from pathlib import Path
import argparse, json, struct, tempfile, hashlib
import unicorn as uc
from unicorn import arm_const as ar
from elftools.elf.elffile import ELFFile
from .capture_arm import (
    Compact,
    load,
    material,
    inputs,
    advance,
    DONE,
    check,
    save,
    RAM,
)
from .journal import MEDIA

BUS = 0x40000000
EMPTY = b"\xff" * 16384


def image(path):
    with path.open("rb") as f:
        e = ELFFile(f)
        rom = bytearray()
        for s in e.iter_sections():
            if not s["sh_flags"] & 2 or s["sh_type"] == "SHT_NOBITS":
                continue
            addr = s["sh_addr"]
            check(len(rom) <= addr < 65536)
            rom.extend(bytes(addr - len(rom)) + s.data())
        sp, pc = struct.unpack_from("<II", rom)
        check(
            sp == RAM + 16384
            and pc & 1
            and pc == e.header.e_entry
            and len(rom) <= 65536
        )
        table = e.get_section_by_name(".symtab")

        def symbol(key):
            return table.get_symbol_by_name(key)[0]["st_value"]

        return bytes(rom), symbol("bus_wait"), symbol("r"), symbol("_end") - RAM


class Boot:
    def __init__(self, elf, store=EMPTY, job=3401):
        code, self.wait, self.r, self.static = elf
        vm = self.vm = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
        vm.ctl_set_cpu_model(ar.UC_CPU_ARM_CORTEX_M4)
        vm.mem_map(0, 65536, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        vm.mem_write(0, code)
        for base, n in [(RAM, 16384), (BUS, 4096), (MEDIA, 16384), (0xE000E000, 4096)]:
            vm.mem_map(base, n, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        vm.mem_write(RAM, b"\xa5" * 16384)
        vm.mem_write(MEDIA, store)
        vm.mem_write(BUS + 24, struct.pack("<I", job))
        # Unicorn does not route the virtual SCB register to its VFP engine.
        vm.reg_write(ar.UC_ARM_REG_C1_C0_2, 0xF00000)
        vm.reg_write(ar.UC_ARM_REG_FPEXC, 0x40000000)
        sp, self.pc = struct.unpack("<II", vm.mem_read(0, 8))
        vm.reg_write(ar.UC_ARM_REG_SP, sp)

    def ask(self):
        vm = self.vm
        if self.pc == self.wait:
            vm.emu_start(self.pc | 1, 65536, count=1)
            self.pc = vm.reg_read(ar.UC_ARM_REG_PC)
        vm.emu_start(self.pc | 1, self.wait, count=15000000)
        self.pc = vm.reg_read(ar.UC_ARM_REG_PC)
        check(self.pc == self.wait)
        return struct.unpack("<5I", vm.mem_read(BUS, 20))

    def answer(self, n, data=b""):
        check(len(data) <= 256)
        self.vm.mem_write(BUS + 28, data)
        self.vm.mem_write(BUS + 20, struct.pack("<I", n))
        self.vm.mem_write(BUS, bytes(4))

    def store(self):
        return bytes(self.vm.mem_read(MEDIA, 16384))

    def learner(self):
        return bytes(self.vm.mem_read(self.r + 896, 3448))

    def stack(self):
        data = self.vm.mem_read(RAM + self.static, 16384 - self.static)
        index = next(i for i, b in enumerate(data) if b != 165)
        check(index > 0)
        return len(data) - index


def exercise(elf, streams, expected, model, interrupt):
    d = Boot(elf)
    rows = {}
    duplicates = 0
    cuts = []
    probes = [
        {
            struct.unpack_from("<Q", p, i)[0]: p[i + 8 : i + 264]
            for i in range(0, len(p), 264)
        }
        for _, p, _ in streams
    ]
    for _ in range(6000):
        kind, s, at, cursor, n = d.ask()
        if interrupt and cursor >= 160 and not cuts:
            cuts.append(cursor)
            d = Boot(elf, d.store())
            kind, s, at, cursor, n = d.ask()
            cuts.append(cursor)
            check(cursor == 128)
        raw, _, labels = streams[s]
        if kind == 1:
            check(n == 128)
            d.answer(n, probes[s][at])
        elif kind == 2:
            check(at <= len(raw) and n == 64)
            block = raw[at : at + n]
            d.answer(len(block), block.tobytes())
        elif kind == 3:
            check(1 <= n <= 4)
            feedback = []
            for i in range(n):
                row = list(
                    struct.unpack("<3I9i", d.vm.mem_read(BUS + 284 + 48 * i, 48))
                )
                key = (s, row[0])
                if key in rows:
                    check(interrupt and row == rows[key])
                    duplicates += 1
                rows[key] = row
                if labels:
                    feedback.append(-1 if row[3] else labels[row[0] // 48])
            d.answer(n, struct.pack("<" + "h" * len(feedback), *feedback))
        elif kind == 4:
            check(
                cursor == 2059
                and n == 1
                and s == 3
                and rows == expected
                and model == d.learner()
            )
            check((duplicates > 0) == interrupt)
            check(d.vm.mem_read(0xE000ED88, 4) == struct.pack("<I", 0xF00000))
            cold = Boot(elf, d.store())
            check(
                cold.ask() == (kind, s, at, cursor, n)
                and cold.learner() == model
                and cold.store() == d.store()
            )
            return (
                dict(
                    events=len(rows),
                    duplicates=duplicates,
                    cut=cuts,
                    stack=d.stack(),
                    cursor=cursor,
                ),
                d.store(),
            )
        else:
            raise ValueError((kind, s, at, cursor, n))
    raise ValueError("no completion")


def study(build):
    elf = image(build / "pd34.elf")
    expected = {
        (s, k): json.loads(row)
        for s, k, row in json.loads(Path("reports/pd29-v1/run.json").read_text())[
            "rows"
        ]
    }
    check(len(expected) == 1664)
    ref = Compact(load(build / "pd33.elf"))
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        src = Path(tmp) / "source"
        material(src)
        streams = inputs(src, ref.image)[0]
        op = 0
        while op != DONE:
            s = ref.read(28, 1)[0]
            at = ref.state()[7]
            if op == 3 and at < len(streams[s][0]):
                from .capture_arm import push

                check(push(ref, at // 64, streams[s][0][at : at + 64]) == 0)
            _, _, op = advance(ref, streams)
        model = ref.read(896, 3448)
        normal, store = exercise(elf, streams, expected, model, False)
        resumed, recovered = exercise(elf, streams, expected, model, True)
        check(store == recovered)
        for data, job, reason in [(store, 3402, 12), (bytes(16384), 3401, 11)]:
            bad = Boot(elf, data, job)
            check(bad.ask()[::4] == (5, reason) and bad.store() == data)
        d = Boot(elf)
        check(d.ask()[0] == 1)
        d.answer(128, streams[0][1][8:264])
        check(d.ask()[0] == 2)
        d.answer(63)
        check(d.ask()[::4] == (5, 16))
        return dict(
            static=elf[3],
            rom=len(elf[0]),
            model=hashlib.sha256(model).hexdigest(),
            normal=normal,
            resumed=resumed,
            rejected=[12, 11, 16],
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("build", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = p.parse_args()
    r = study(a.build)
    print(r)
    if a.out:
        save(a.out, r, {})
    else:
        check(r == json.loads((a.replay / "run.json").read_text()))
