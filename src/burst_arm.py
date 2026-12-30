"""PD40 blocking DMA and charge sharing with firmware-driven split points."""

import argparse, hashlib, struct, tempfile, json
from pathlib import Path
from .network_arm import (
    Plates,
    BASE,
    layout,
    material,
    inputs,
    grade,
    trial,
    check,
    uc,
    save,
    EMPTY,
)
from .compare_irq import run
from .boot_arm import RAM


class Wire(Plates):
    def __init__(
        self, fw, streams, rows, media, leak=1e11, cut=False, dma=True, fail=0
    ):
        super().__init__(fw, streams, rows, media, 100, leak, cut)
        self.dma = dma
        self.fail = fail
        self.stream = bytearray()
        self.positions = []
        self.sizes = []
        self.bad = None

    def access(self, vm, op, addr, size, value, data):
        write = op == uc.UC_MEM_WRITE
        if write and addr == BASE + 4:
            if self.dma:
                self.count["writes"] += 1
                self.wait_for("bus", 2)
                check(size == 4 and RAM <= value < RAM + self.static and value % 2 == 0)
                return
            self.stream.extend(struct.pack("<H", value & 65535))
        if write and addr == BASE:
            if value == 2:
                self.positions.append(len(self.stream) // 2)
            if value >= 256:
                n = value - 256
                ptr = struct.unpack("<I", vm.mem_read(BASE + 4, 4))[0]
                check(
                    self.dma
                    and 1 <= n <= 64
                    and RAM <= ptr
                    and ptr + 2 * n <= RAM + self.static
                )
                self.count["writes"] += 1
                self.wait_for("bus", 2)
                self.wait_for("setup", 6)
                self.sizes.append(n)
                raw = vm.mem_read(ptr, 2 * n)
                self.stream.extend(raw)
                for (x,) in struct.iter_unpack("<H", raw):
                    # The 2-slot DMA read replaces the model's MMIO sample write.
                    super().access(vm, uc.UC_MEM_WRITE, BASE + 4, 4, x, None)
                    self.count["writes"] -= 1
                    self.delay["bus"] -= 2
                    self.delay["dma_read"] += 2
                ack = n
                if len(self.sizes) == self.fail:
                    self.bad = (len(self.rows), self.store())
                    ack = n - 1
                vm.mem_write(BASE + 8, struct.pack("<i", ack))
                return
        return super().access(vm, op, addr, size, value, data)

    def measure(self):
        r = super().measure()
        r.update(
            descriptors=len(self.sizes),
            payload_bytes=len(self.stream),
            digest=hashlib.sha256(self.stream).hexdigest(),
            holds=hashlib.sha256(json.dumps(self.positions).encode()).hexdigest(),
            control_bytes=4 * (self.count["reads"] + self.count["writes"]),
        )
        if self.dma:
            check(sum(self.sizes) * 2 == len(self.stream))
        return r


def study(build, version=40):
    fw = layout(build / f"pd{version}.elf")
    scalar = layout(build / "pd38.elf")
    expected = {
        (s, k): json.loads(row)
        for s, k, row in json.loads(Path("reports/pd29-v1/run.json").read_text())[
            "rows"
        ]
        if s >= 2
    }
    truth = trial(3201, False, "unknown")[1]
    result = {"static": fw[0][3], "rom": len(fw[0][0])}
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        p = Path(tmp) / "data"
        material(p)
        streams = inputs(p, (1, fw[0][0]))[0]
        cold = Wire(fw, streams, {}, EMPTY)
        result["cold"] = cold.measure()
        check(
            len(cold.rows) == 1664
            and hashlib.sha256(cold.learner()).hexdigest()
            == json.loads(Path("reports/pd34-v1/run.json").read_text())["model"]
        )
        media = cold.checkpoint
        direct, _ = run(layout(build / "pd37.elf"), streams, expected, 32000, media)
        check(not direct["mismatch"])
        result["direct"] = direct
        for key, leak, dma in [
            ("scalar", 1e11, False),
            ("dma", 1e11, True),
            ("leak_scalar", 1e8, False),
            ("leak_dma", 1e8, True),
            ("restart", 1e11, True),
        ]:
            rows = {}
            d = Wire(
                fw if dma else scalar, streams, rows, media, leak, key == "restart", dma
            )
            r = d.measure()
            if key == "restart":
                check(r["end"][0] == "cut")
                result["cut"] = r
                d = Wire(fw, streams, rows, d.store(), leak)
                r = d.measure()
                check(r["duplicates"] > 0)
            else:
                check(
                    d.stream == cold.stream
                    and d.positions == cold.positions
                    and len(d.stream) == 61440
                )
            if key == "dma":
                check(
                    d.store() == cold.store()
                    and all(cold.rows[k] == v for k, v in rows.items())
                )
            check(d.learner() == cold.learner() and r["end"] == [4, 3, 2059, 1])
            stats = grade(rows, expected, truth)
            across = [v for v in rows.values() if v[0] // 64 != v[2] // 64]
            check(across)
            result[key] = dict(r, grade=stats, crossing=len(across))
            print(
                key,
                r["total"],
                r["arm"],
                r["control_bytes"],
                r["descriptors"],
                len(across),
                stats,
                flush=True,
            )
        bad = Wire(fw, streams, {}, media, fail=10)
        r = bad.measure()
        check(
            r["end"][0] == 5
            and r["end"][3] == 41
            and bad.bad == (len(bad.rows), bad.store())
        )
        result["bad"] = r["end"]
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("build", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = p.parse_args()
    r = study(a.build)
    if a.out:
        save(a.out, r, {})
    else:
        check(r == json.loads((a.replay / "run.json").read_text()))
