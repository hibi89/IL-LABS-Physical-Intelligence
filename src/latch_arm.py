"""PD41. Read the race at capture, publish only after the guard window."""

import argparse, struct, tempfile, json, hashlib
from pathlib import Path
from .burst_arm import (
    Wire,
    layout,
    inputs,
    material,
    trial,
    check,
    save,
    EMPTY,
    BASE,
    uc,
    grade,
)


class Probe(Wire):
    def __init__(self, *args, stop=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.stop_after = stop
        self.gaps = []

    def inject(self, pc):
        if self.stop_after and self.word("pos") >= 1921:
            self.stop = ["cut", self.word("pos")]
            return
        super().inject(pc)

    def access(self, vm, op, addr, size, value, data):
        if op == uc.UC_MEM_WRITE and addr == BASE and value == 3:
            self.gaps.append(self.now + 2 - self.latched)
        super().access(vm, op, addr, size, value, data)

    def measure(self):
        r = super().measure()
        if self.gaps:
            r.update(
                worst=max(self.gaps),
                median=sorted(self.gaps)[len(self.gaps) // 2],
                intervals=len(self.gaps),
            )
        return r


def pending(media, allowed=(1920,)):
    records = [media[o + 232 : o + 232 + 6940] for o in (0, 8192)]
    last = max(records, key=lambda r: struct.unpack_from("<I", r, 8)[0])
    version, _, _, pos = struct.unpack_from("<4I", last)
    check(version == 0x50492502 and pos in allowed)
    base = 16 + 896 + 3448
    n, start, end, count = struct.unpack_from("<4I", last, base + 128)
    latch = list(struct.unpack_from("<5f", last, base + 64))
    return dict(pos=pos, n=n, start=start, end=end, count=count, latch=latch)


def study(build):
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
        streams = inputs(p, (1, b"pd41"))[0]
        fws = [layout(build / f"pd{v}.elf") for v in (40, 41)]
        versions = []
        reference = None
        for fw, key in zip(fws, ["late", "early"]):
            cold = Probe(fw, streams, {}, EMPTY)
            stats = cold.measure()
            check(stats["end"] == [4, 3, 2059, 1] and len(cold.rows) == 1664)
            check(
                hashlib.sha256(cold.learner()).hexdigest()
                == json.loads(Path("reports/pd34-v1/run.json").read_text())["model"]
            )
            versions.append(cold.checkpoint)
            if reference is None:
                reference = (cold.stream, cold.positions)
            result[key + "_cold"] = stats
            for tag, leak in [("nominal", 1e11), ("loss", 1e8)]:
                d = Probe(fw, streams, {}, cold.checkpoint, leak)
                r = d.measure()
                check(
                    (d.stream, d.positions) == reference
                    and d.learner() == cold.learner()
                )
                check(r["end"] == [4, 3, 2059, 1] and r["intervals"] == 505)
                g = grade(d.rows, expected, truth)
                result[key + "_" + tag] = dict(r, grade=g)
                print(key, tag, r["median"], r["worst"], r["total"], g, flush=True)
                if tag == "nominal":
                    check(d.store() == cold.store())
                    normal = d.rows
        for fw, media in zip(fws, versions[::-1]):
            bad = Probe(fw, streams, {}, media)
            check(bad.measure()["end"][::3] == [5, 11] and bad.store() == media)
        rows = {}
        d = Probe(fws[1], streams, rows, versions[1], stop=True)
        result["cut"] = d.measure()
        check(result["cut"]["end"][0] == "cut")
        item = pending(d.store())
        result["pending"] = item
        # A strict receiver rejected a replay. Keep the two streams separate
        # for diagnosis. No conflicting result is delivered or overwritten.
        replay = {}
        d = Probe(fws[1], streams, replay, d.store())
        result["resume"] = d.measure()
        check(
            result["resume"]["end"] == [4, 3, 2059, 1] and d.learner() == cold.learner()
        )
        duplicates = sorted(rows.keys() & replay.keys())
        result["duplicates"] = len(duplicates)
        result["rejected"] = [
            [list(k), rows[k], replay[k]] for k in duplicates if rows[k] != replay[k]
        ]
        result["changed"] = [
            [list(k), normal[k], v] for k, v in replay.items() if v != normal[k]
        ]
        result["missing"] = [
            list(k) for k in sorted(normal.keys() - rows.keys() - replay.keys())
        ]
        if item["count"] == 2:
            result["restored"] = replay[2, item["start"]]
        print(
            item, result["duplicates"], result["rejected"][:1], len(result["changed"])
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
