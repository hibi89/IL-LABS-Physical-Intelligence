"""PD37. Cold costs and paired inference from a common checkpoint."""

import argparse, json, tempfile, struct
from pathlib import Path
from .irq_arm import Device, layout, material, inputs, check, save, BUS, EMPTY


class Meter(Device):
    skipped = 0
    checkpoint = None

    def idle(self, *args):
        last = self.now
        super().idle(*args)
        self.skipped += self.now - last

    def mail(self, vm, *args):
        if struct.unpack("<3I", vm.mem_read(BUS, 12)) == (1, 2, 0):
            self.checkpoint = self.store()
        super().mail(vm, *args)


def run(fw, streams, expected, period, store=EMPTY):
    rows = {}
    d = Meter(fw, streams, period, rows, store)
    r = d.run()
    ref = {k: v for k, v in expected.items() if k[0] >= 2}
    actual = {k: v for k, v in rows.items() if k[0] >= 2}

    def same(a, b):
        return a[:4] == b[:4] and a[6] == b[6]

    diff = [list(k) for k, v in actual.items() if k not in ref or not same(v, ref[k])]
    r.update(
        slots=d.now - d.skipped,
        skipped=d.skipped,
        rom=len(fw[0][0]),
        test_events=len(actual),
        mismatch=diff,
        held=sum(v[6] < 0 for v in actual.values()),
    )
    if r["end"][0] == 4:
        check(actual.keys() == ref.keys() and len(actual) == 640)
    else:
        check(r["error"] and r["error"][2] == 32)
    print(period, r["end"], r["slots"], r["peak"], len(actual), len(diff), flush=True)
    return r, d.checkpoint


def study(build):
    hybrid = layout(build / "pd36.elf")
    direct = layout(build / "pd37.elf")
    expected = {
        (s, k): json.loads(row)
        for s, k, row in json.loads(Path("reports/pd29-v1/run.json").read_text())[
            "rows"
        ]
    }
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        p = Path(tmp) / "data"
        material(p)
        streams = inputs(p, (1, hybrid[0][0]))[0]
        a, media = run(hybrid, streams, expected, 32000)
        b, _ = run(direct, streams, expected, 32000)
        check(
            a["events"] == 1664
            and a["end"] == [4, 3, 2059, 1]
            and b["end"] == [4, 3, 500, 0]
        )
        check(
            max(struct.unpack_from("<I", media, i + 232 + 12)[0] for i in [0, 8192])
            == 1559
        )
        result = {"cold": [a, b]}
        for period in [32000, 24000, 16000]:
            pair = []
            for fw in (hybrid, direct):
                r, initial = run(fw, streams, expected, period, media)
                check(initial == media)
                if r["end"][0] == 4:
                    check(r["irq"] == 480 and r["end"][2] == 2059)
                pair.append(r)
            result[str(period)] = pair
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
