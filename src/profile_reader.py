"""PD77. Attribute charged blocks without changing IRQ scheduling."""

from collections import Counter
import json, tempfile
from pathlib import Path
from unittest.mock import patch
from . import receipt_arm as device
from .group_arm import main, check


class Meter(dict):
    def __init__(self):
        super().__init__()
        self.slots = Counter()

    def __getitem__(self, key):
        n = super().__getitem__(key)
        self.slots[key] += n
        return n

    def totals(self, symbols):
        counts = Counter()
        for (pc, size), n in self.slots.items():
            names = [
                k
                for k, (start, width) in symbols.items()
                if start <= pc and pc + size <= start + width
            ]
            check(len(names) == 1)
            counts[names[0]] += n
        return dict(counts)


class Profile(device.Board):
    def measure(self):
        self.cache = Meter()
        r = super().measure()
        r["functions"] = self.cache.totals(self.sym)
        check(sum(r["functions"].values()) == r["arm"])
        return r


def study(build):
    baseline = json.loads(Path("reports/pd75-v1/run.json").read_text())
    timing = json.loads(Path("reports/pd57-v1/timing.json").read_text())
    images = (device.load(build / "pd65-240.elf"), device.load(build / "pd74.elf"))
    results, times = {}, {}
    with tempfile.TemporaryDirectory(dir="..") as tmp, patch.object(
        device, "Board", Profile
    ):
        dest = Path(tmp)
        _, sources, base, truth = device.setup(build, dest)
        for key, file in (("cell", "pd71.elf"), ("direct", "pd67-direct.elf")):
            path = dest / key
            r, t, _ = device.run_device(
                path,
                device.layout(build / file),
                images,
                base.checkpoint,
                sources,
                device.delays(timing, False, 3, 2),
                2,
            )
            with path.open("rb") as f:
                out = device.Replay(f, device.SESSION)
                r.update(
                    grade=device.grade(out.rows, base, truth),
                    published=len(out.rows),
                    observations=len(out.raw),
                )
            results[key] = r.pop("functions")
            print(key, results[key], flush=True)
            check(all(v == baseline[key][k] for k, v in r.items()))
            times[key] = t
    a, b = results.values()
    results["difference"] = {
        k: a.get(k, 0) - b.get(k, 0) for k in sorted(a.keys() | b.keys())
    }
    print(results["difference"])
    return results, times


if __name__ == "__main__":
    main(study)
