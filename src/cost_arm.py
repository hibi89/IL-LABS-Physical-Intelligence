"""Fixed ARM traces. Count Thumb instruction slots per executed basic block."""

from pathlib import Path
from collections import Counter
import argparse, json
import unicorn as uc
from .station_arm import Device, load, RAM, execute, trial, check, save, score
from .verify_arm import FLASH
from .lookup import table


class Meter(Device):
    def __init__(self, image):
        super().__init__(image)
        self.counts = Counter()
        self.kind = "init"
        self.vm.hook_add(uc.UC_HOOK_BLOCK, self.visit)

    def op(self, op, *args, **kwargs):
        self.kind = [
            "init",
            "input",
            "calibration",
            "flush",
            "begin",
            "labels",
            "solve",
            "validate",
            "restore",
        ][op]
        return super().op(op, *args, **kwargs)

    def visit(self, vm, addr, size, data):
        self.counts[self.kind, addr, size] += 1

    def summary(self):
        result = Counter()
        code = self.image[1]
        for (kind, addr, size), visits in self.counts.items():
            start = addr - FLASH
            end = start + size
            check(0 <= start < end <= len(code))
            slots = 0
            while start < end:
                start += 4 if code[start + 1] >= 232 else 2
                slots += 1
            check(start == end)
            result[kind] += slots * visits
        self.counts.clear()
        return dict(result)


class Checked(Device):
    def calibrate(self, measure):
        at, c = super().calibrate(measure)
        check(self.read(896 + 3448 + 284 + 40, 16386) == table(c).tobytes())
        return [at, c]


def fit(dev):
    dev.op(4)
    execute(dev, 1701, "known", False, True)
    dev.op(6)
    execute(dev, 1702, "known", False, True)
    dev.op(7)


def study(images):
    report = {}
    refs = {}
    prior = None
    for name, image in images.items():
        direct = name == "direct"
        dev = Checked(image)
        if not direct:
            fit(dev)
            if prior is None:
                prior = dev.active()
            else:
                check(dev.active() == prior)
        summary = []
        for seed in [2904, 3001, 3002, 3003]:
            for kind in ["known", "unknown"]:
                for single in [False, True]:
                    raw, y, measure = trial(seed, single, kind)
                    rows, x, changes, splits = dev.stream_raw(raw, measure)
                    key = (seed, kind, single)
                    final = [(r["start"], r["end"], r["at"], r["final"]) for r in rows]
                    if name == "base":
                        refs[key] = (x, changes, splits, final, rows)
                    else:
                        check(refs[key][:4] == (x, changes, splits, final))
                        if not direct:
                            check(refs[key][4] == rows)
                    a = score(rows, y, single)
                    summary.append(dict(seed=seed, kind=kind, single=single, **a))
        meter = Meter(image)
        if not direct:
            meter.op(4)
            for seed in [1701, 1702]:
                raw, y, measure = trial(seed, False, "known")
                meter.stream_raw(raw, measure, y)
                meter.op(6 if seed == 1701 else 7)
        training = meter.summary()
        raw, y, measure = trial(3001, False, "unknown")
        rows, x, changes, splits = meter.stream_raw(raw, measure)
        check(rows == next_rows(dev, raw, measure))
        test = meter.summary()
        report[name] = dict(
            training=training, test=test, text=len(image[1]), rows=summary
        )
        print(name, len(image[1]), sum(training.values()), sum(test.values()), test)
    return report


def next_rows(dev, raw, measure):
    return dev.stream_raw(raw, measure)[0]


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("images", nargs=4, type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = p.parse_args()
    report = study(dict(zip(["base", "table", "both", "direct"], map(load, a.images))))
    if a.out:
        save(a.out, report, {k: v["test"] for k, v in report.items()})
    else:
        check(report == json.loads((a.replay / "run.json").read_text()))
