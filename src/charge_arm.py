"""PD38. A blocking charge-memory peripheral on the virtual ARM bus."""

import argparse, hashlib, json, struct, tempfile
from pathlib import Path
from importlib.resources import files
from collections import Counter
import numpy as np
from .compare_irq import Meter, run
from .irq_arm import layout, material, inputs, check, save, uc, EMPTY, BUS
from .change_test import trial

BASE = BUS + 2048


def decay():
    line = next(
        x
        for x in files("src")
        .joinpath("embedded")
        .joinpath("basis.h")
        .read_text(encoding="utf8")
        .splitlines()
        if " decay[" in x
    )
    return np.array(
        [float.fromhex(x[:-1]) for x in line.split("{")[1].split("}")[0].split(",")]
    )


def quantize(v, span):
    return np.clip(np.rint(v * 2048 / span), -2048, 2047) * span / 2048


def race(m, w):
    currents = 4 + w[16] + m @ w[:16]
    if not np.all((currents >= 1) & (currents <= 9)):
        return -1, [-1] * 4
    ticks = np.rint(-8000 * np.log1p(-0.2 / currents)).astype(int).tolist()
    a, b = sorted(ticks)[:2]
    return (ticks.index(a) if b - a >= 10 else -1), ticks


class Cell(Meter):
    def __init__(self, fw, streams, rows, media, mode, interrupt=False):
        super().__init__(fw, streams, 32000, rows, media)
        self.mode = mode
        self.interrupt = interrupt
        self.count = Counter()
        self.delay = Counter()
        rng = np.random.default_rng(3801)
        self.alpha = decay()
        self.gain = np.ones((17, 4))
        if mode == "tolerance":
            self.alpha *= rng.uniform(0.99, 1.01, 16)
            self.gain = rng.uniform(0.99, 1.01, (17, 4))
        self.vm.hook_add(
            uc.UC_HOOK_MEM_WRITE | uc.UC_HOOK_MEM_READ,
            self.access,
            begin=BASE,
            end=BASE + 427,
        )

    def inject(self, pc):
        if self.interrupt and self.word("pos") >= 1700:
            self.stop = ["cut", self.word("pos")]
            return
        super().inject(pc)

    def wait_for(self, name, n):
        self.delay[name] += n
        self.now += n

    def discharge(self):
        if self.mode == "continuous":
            self.v *= self.alpha ** ((self.now - self.last) / 500)
            self.last = self.now

    def access(self, vm, op, addr, size, value, _):
        check(size == 4)
        self.count["reads" if op == uc.UC_MEM_READ else "writes"] += 1
        self.wait_for("bus", 2)
        if op == uc.UC_MEM_READ or addr > BASE + 4:
            return
        if addr == BASE + 4:
            self.count["sample"] += 1
            self.wait_for("inject", 8)
            if self.mode == "continuous":
                self.discharge()
            else:
                self.v *= self.alpha
            self.v += ((value & 65535) - 65536 * (bool(value & 32768))) / 4096
            return
        if value == 1:
            self.count["load"] += 1
            x = np.frombuffer(vm.mem_read(BASE + 28, 400), dtype="<f4").astype(float)
            self.v = x[:16].copy()
            self.held = x[16:32].copy()
            self.weights = x[32:].reshape(17, 4)
            if self.mode == "tolerance":
                self.weights = quantize(self.weights, 8) * self.gain
            self.last = self.now
        elif value == 2:
            self.count["capture"] += 1
            self.discharge()
            self.held = self.v.copy()
            self.wait_for("hold", 8)
        elif value == 3:
            self.count["race"] += 1
            winner, ticks = race(self.held, self.weights)
            self.wait_for("convert", 16 + (max(ticks) if min(ticks) >= 0 else 1786))
            vm.mem_write(BASE + 8, struct.pack("<5i", winner, *ticks))
        elif value == 4:
            self.count["save"] += 1
            self.discharge()
            data = np.concatenate([self.v, self.held])
            if self.mode == "tolerance":
                data = quantize(data, 16)
            vm.mem_write(BASE + 28, data.astype("<f4").tobytes())
        else:
            raise ValueError(value)

    def measure(self):
        r = self.run()
        r.update(
            transfers=dict(self.count),
            delays=dict(self.delay),
            total=self.now - self.skipped,
            arm=self.now - self.skipped - sum(self.delay.values()),
        )
        return r


def grade(rows, expected, truth):
    test = {k: x for k, x in rows.items() if k[0] >= 2}
    check(test.keys() == expected.keys())
    diff = [
        list(k)
        for k, x in test.items()
        if x[:4] != expected[k][:4] or x[6] != expected[k][6]
    ]
    pairs = [v for (s, _), v in test.items() if s == 2 and not v[3]]
    wrong = [v[0] for v in pairs if v[5] >= 0 and v[5] != truth[v[0] // 48]]
    return dict(
        diff=diff,
        pairs=len(pairs),
        race_wrong=wrong,
        race_hold=sum(v[5] < 0 for v in pairs),
        fallback=sum(v[7] for v in pairs),
        held=sum(v[6] < 0 for v in test.values()),
        tick_diff=sum(x[8:] != expected[k][8:] for k, x in test.items()),
    )


def study(build):
    fw = layout(build / "pd38.elf")
    full = {
        (s, k): json.loads(row)
        for s, k, row in json.loads(Path("reports/pd29-v1/run.json").read_text())[
            "rows"
        ]
    }
    expected = {k: r for k, r in full.items() if k[0] >= 2}
    truth = trial(3201, False, "unknown")[1]
    result = {"rom": len(fw[0][0]), "static": fw[0][3]}
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        p = Path(tmp) / "data"
        material(p)
        streams = inputs(p, (1, fw[0][0]))[0]
        digest = json.loads(Path("reports/pd34-v1/run.json").read_text())["model"]
        rows = {}
        cold = Cell(fw, streams, rows, EMPTY, "switch")
        r = cold.measure()
        check(
            len(rows) == 1664 and hashlib.sha256(cold.learner()).hexdigest() == digest
        )
        result["cold"] = dict(r, grade=grade(rows, expected, truth))
        media = cold.checkpoint
        check(media is not None)
        for name, image in [("software", 36), ("direct", 37)]:
            r, original = run(
                layout(build / f"pd{image}.elf"), streams, full, 32000, media
            )
            check(original == media)
            result[name] = r
        for mode in ("switch", "continuous", "tolerance", "restart"):
            rows = {}
            cut = mode == "restart"
            d = Cell(fw, streams, rows, media, "switch" if cut else mode, cut)
            r = d.measure()
            if cut:
                check(r["end"][0] == "cut")
                result["cut"] = r
                d = Cell(fw, streams, rows, d.store(), "switch")
                r = d.measure()
                check(r["duplicates"] > 0)
            check(
                r["end"] == [4, 3, 2059, 1]
                and hashlib.sha256(d.learner()).hexdigest() == digest
            )
            if not cut:
                check(r["transfers"]["sample"] == 30720)
            stats = grade(rows, expected, truth)
            if mode == "switch":
                check(
                    cold.rows
                    == {**{k: v for k, v in cold.rows.items() if k[0] < 2}, **rows}
                )
                check(d.store() == cold.store())
            result[mode] = dict(r, grade=stats)
            print(
                mode,
                r["arm"],
                r["total"],
                r["transfers"],
                r["delays"],
                {k: len(v) if isinstance(v, list) else v for k, v in stats.items()},
                flush=True,
            )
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
