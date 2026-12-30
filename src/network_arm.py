"""PD39: switched capacitors driven by the live PD38 firmware."""

import argparse, json, struct, tempfile
from pathlib import Path
import numpy as np
from .charge_arm import (
    Cell,
    BASE,
    grade,
    trial,
    inputs,
    material,
    layout,
    check,
    save,
    uc,
    EMPTY,
)
from .capacitor import Network, TICK, SCALE, observe, deck


class Plates(Cell):
    def __init__(self, fw, streams, rows, media, on, leak, interrupt=False):
        super().__init__(fw, streams, rows, media, "plates", interrupt)
        self.on, self.leak = on, leak
        self.history = []
        self.first = None
        self.pre = None
        self.energy = self.peak_v = 0.0

    def access(self, vm, op, addr, size, value, _):
        if op == uc.UC_MEM_READ or addr > BASE + 4:
            return super().access(vm, op, addr, size, value, _)
        check(size == 4)
        self.count["writes"] += 1
        self.wait_for("bus", 2)
        if addr == BASE and value == 1:
            self.count["load"] += 1
            x = np.frombuffer(vm.mem_read(BASE + 28, 400), dtype="<f4").astype(float)
            self.net = Network(self.on, self.leak)
            self.net.v = x[:16] * SCALE
            self.net.held = x[16:32] * SCALE
            self.weights = x[32:].reshape(17, 4)
            self.last = self.now
            return
        net = self.net
        net.wait((self.now - self.last) * TICK)
        self.last = self.now
        if addr == BASE + 4:
            self.count["sample"] += 1
            x = (value & 65535) - 65536 * bool(value & 32768)
            if self.first is None:
                self.history.append([self.now, x])
                if self.pre is None and np.max(np.abs(net.v)) > 0.04:
                    self.pre = (net.v.copy(), net.u.copy())
            before = net.energy
            net.step(x / 4096)
            self.energy += net.energy - before
            self.peak_v = max(self.peak_v, net.peak)
            self.wait_for("inject", 8)
            self.last = self.now
        elif value == 2:
            self.count["capture"] += 1
            net.held = net.v.copy()
            self.latched = self.now
            self.wait_for("hold", 8)
        elif value == 3:
            self.count["race"] += 1
            current = net.currents(self.weights)
            winner, ticks = observe(current)
            if self.first is None and self.pre is not None:
                self.first = dict(
                    held=net.held.tolist(),
                    weights=self.weights.tolist(),
                    current=current.tolist(),
                    ticks=ticks,
                    latched=self.latched,
                    read=self.now,
                    history=self.history,
                )
            self.wait_for("convert", 16 + (max(ticks) if min(ticks) >= 0 else 1786))
            vm.mem_write(BASE + 8, struct.pack("<5i", winner, *ticks))
        elif value == 4:
            self.count["save"] += 1
            data = np.concatenate([net.v, net.held]) / SCALE
            vm.mem_write(BASE + 28, data.astype("<f4").tobytes())
        else:
            raise ValueError(value)

    def measure(self):
        r = super().measure()
        return dict(
            r, share_pj=round(self.energy * 1e12, 5), peak_uv=round(self.peak_v * 1e6)
        )


def study(build):
    fw = layout(build / "pd38.elf")
    expected = {
        (s, k): json.loads(row)
        for s, k, row in json.loads(Path("reports/pd29-v1/run.json").read_text())[
            "rows"
        ]
        if s >= 2
    }
    truth = trial(3201, False, "unknown")[1]
    result = {}
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        p = Path(tmp) / "data"
        material(p)
        streams = inputs(p, (1, fw[0][0]))[0]
        ref = Cell(fw, streams, {}, EMPTY, "switch")
        check(ref.measure()["end"] == [4, 3, 2059, 1])
        for key, on, leak in [
            ("nominal", 100, 1e11),
            ("slow", 1000, 1e11),
            ("loss", 100, 1e8),
            ("both", 1000, 1e8),
            ("restart", 100, 1e11),
        ]:
            rows = {}
            d = Plates(fw, streams, rows, ref.checkpoint, on, leak, key == "restart")
            r = d.measure()
            if key == "restart":
                check(r["end"][0] == "cut")
                result["cut"] = r
                d = Plates(fw, streams, rows, d.store(), on, leak)
                r = d.measure()
                check(r["duplicates"] > 0)
            check(r["end"] == [4, 3, 2059, 1] and ref.learner() == d.learner())
            if key == "nominal":
                first = d.first
                circuit = deck(
                    np.array(first["weights"]), np.array(first["held"]), *d.pre, on
                )
            stats = grade(rows, expected, truth)
            result[key] = dict(r, grade=stats)
            print(
                key,
                r["total"],
                r["share_pj"],
                r["peak_uv"],
                {k: len(x) if isinstance(x, list) else x for k, x in stats.items()},
                flush=True,
            )
    return result, first, circuit


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("build", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = p.parse_args()
    r, first, circuit = study(a.build)
    files = {"first.json": json.dumps(first, indent=2) + "\n", "bench.cir": circuit}
    if a.out:
        save(a.out, r, {})
        for name, data in files.items():
            (a.out / name).write_text(data)
    else:
        check(r == json.loads((a.replay / "run.json").read_text()))
        for name, data in files.items():
            check((a.replay / name).read_text() == data)
