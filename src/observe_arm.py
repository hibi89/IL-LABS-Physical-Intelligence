"""PD43. Reuse durable measurement inputs, retain new raw readings separately."""

import argparse, hashlib, json, struct, sqlite3, tempfile
from pathlib import Path
import numpy as np
from .window_arm import (
    Probe,
    audit,
    material,
    inputs,
    layout,
    trial,
    record,
    EMPTY,
    check,
    save,
)
from .charge_arm import BASE, uc
from .measurement_log import Observations


class Logged(Probe):
    def access(self, vm, op, addr, size, value, data):
        super().access(vm, op, addr, size, value, data)
        if op != uc.UC_MEM_WRITE or addr != BASE:
            return
        if value == 1:
            n = struct.unpack("<I", vm.mem_read(self.r + 896 + 3448 + 128, 4))[0]
            self.origin = n - len(self.stream) // 2
        if value == 3:
            idx = self.origin + self.positions[-1]
            raw = bytes(vm.mem_read(BASE + 8, 20))
            answer = self.log.read(self.s, idx, raw)
            if answer != raw:
                vm.mem_write(BASE + 8, answer)


class BeforeCut(Logged):
    def inject(self, pc):
        if self.word("pos") >= 1922:
            self.stop = ["cut", self.word("pos")]
            return
        super().inject(pc)


def experiment(fw, streams, media, seed, leak, model, path, wal=False):
    streams = list(streams)
    for i in range(2):
        raw, _, measure = trial(seed + i, i == 1, "unknown")
        _, _, probes = record(raw, measure)
        streams[i + 2] = (np.array(raw, dtype="<i2"), probes, b"")
    h = hashlib.sha256(fw[0][0] + media + struct.pack("<d", leak))
    for triplet in streams:
        for field in triplet:
            b = bytes(field)
            h.update(struct.pack("<I", len(b)) + b)
    identity = h.hexdigest()
    first = BeforeCut(fw, streams, {}, media, leak)
    first.log = Observations(path, identity, True, wal)
    try:
        cut = first.measure()
        check(cut["end"][0] == "cut" and not first.log.reused)
        originals = first.log.db.execute(
            "SELECT * FROM raw ORDER BY stream,sample"
        ).fetchall()
    finally:
        first.log.close()
    later = Logged(fw, streams, {}, first.store(), leak)
    later.log = Observations(path, identity, wal=wal)
    try:
        r = later.measure()
        check(r["end"] == [4, 3, 2059, 1] and later.learner() == model)
        after = later.log.db.execute(
            "SELECT * FROM raw ORDER BY stream,sample"
        ).fetchall()
        check(set(originals).issubset(after))
    finally:
        later.log.close()
    db = sqlite3.connect(":memory:")
    try:
        receipt = audit(db, first.rows, later.rows)
    finally:
        db.close()
    truth = trial(seed, False, "unknown")[1]
    wrong = [
        k
        for (s, k), v in {**first.rows, **later.rows}.items()
        if v[6] >= 0 and (s == 3 or truth[k // 48] != v[6])
    ]
    result = dict(
        seed=seed,
        leak=leak,
        cut=cut["end"][1],
        total=len(after),
        reused=later.log.reused,
        changes=later.log.changes,
        receipt=receipt,
        wrong=wrong,
        original_bytes=20 * len(after),
        measurement_bytes=20 * (len(after) + later.log.reused),
    )
    return result, dict(bytes=path.stat().st_size, ns=first.log.ns + later.log.ns)


def study(build, wal=False):
    fw = layout(build / "pd42.elf")
    rows = []
    timing = []
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        p = Path(tmp) / "data"
        material(p)
        streams = inputs(p, (1, b"pd42"))[0]
        cold = Probe(fw, streams, {}, EMPTY)
        check(cold.measure()["end"] == [4, 3, 2059, 1])
        for seed, leak in [
            (3201, 1e11),
            (3201, 1e8),
            (4201, 1e8),
            (4203, 1e8),
            (4205, 1e8),
        ]:
            row, t = experiment(
                fw,
                streams,
                cold.checkpoint,
                seed,
                leak,
                cold.learner(),
                Path(tmp) / f"{len(rows)}.db",
                wal,
            )
            print(
                seed,
                leak,
                row["total"],
                row["reused"],
                len(row["changes"]),
                row["receipt"],
                row["wrong"],
                flush=True,
            )
            rows.append(row)
            timing.append(t)
    return dict(cases=rows), dict(host=timing)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("build", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    p.add_argument("--wal", action="store_true")
    a = p.parse_args()
    r, t = study(a.build, a.wal)
    if a.out:
        save(a.out, r, t)
    else:
        check(r == json.loads((a.replay / "run.json").read_text()))
