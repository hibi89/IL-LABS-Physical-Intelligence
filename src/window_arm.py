"""PD42. Preserve the strict receiver and compare a separate restart trace."""

import argparse, json, struct, tempfile, sqlite3
from pathlib import Path
import numpy as np
from .latch_arm import (
    Probe,
    pending,
    check,
    material,
    inputs,
    layout,
    save,
    EMPTY,
    trial,
)
from .change_test import record
from .receiver import initialize, deliver


class Cut(Probe):
    def inject(self, pc):
        if self.word("pos") >= 1922:
            self.stop = ["cut", self.word("pos")]
            return
        super().inject(pc)


def audit(db, first, replay):
    initialize(db)
    accepted = dupes = 0
    rejected = []
    for batch in (first, replay):
        for (s, k), row in batch.items():
            try:
                if deliver(db, s, row):
                    accepted += 1
                else:
                    dupes += 1
            except ValueError as exc:
                check(str(exc) == "conflicting delivery" and (s, k) in first)
                rejected.append([s, k, first[s, k], row])
            db.commit()
    for s, k, data in db.execute("SELECT stream,start,data FROM events"):
        check(json.loads(data) == (first[s, k] if (s, k) in first else replay[s, k]))
    return dict(accepted=accepted, duplicate=dupes, rejected=rejected)


def case(fw, streams, media, seed, leak, model):
    streams = list(streams)
    for i in range(2):
        raw, y, measure = trial(seed + i, i == 1, "unknown")
        _, _, log = record(raw, measure)
        streams[i + 2] = (np.array(raw, dtype="<i2"), log, b"")
        if not i:
            truth = y
    normal = Probe(fw, streams, {}, media, leak)
    run = normal.measure()
    check(run["end"][0] == 4 and normal.learner() == model)
    first = Cut(fw, streams, {}, media, leak)
    cut = first.measure()
    if cut["end"][0] != "cut":
        return dict(seed=seed, leak=leak, no_cut=cut["end"])
    item = pending(first.store(), allowed=(1920, 1921))
    later = Probe(fw, streams, {}, first.store(), leak)
    resume = later.measure()
    check(resume["end"][0] == 4 and later.learner() == model)
    check(first.rows.keys() | later.rows.keys() == normal.rows.keys())
    check(all(v == normal.rows[k] for k, v in first.rows.items()))
    db = sqlite3.connect(":memory:")
    try:
        receipt = audit(db, first.rows, later.rows)
    finally:
        db.close()
    changed = [
        [list(k), normal.rows[k], v]
        for k, v in later.rows.items()
        if v != normal.rows[k]
    ]
    latch = None
    if item["count"] == 2:
        row = later.rows[2, item["start"]]
        latch = row[8:12] + [row[5]]
        check(latch == item["latch"])
    eligible = [v for (s, k), v in normal.rows.items() if s == 2 and v[3] == 0]
    wrong = [
        k
        for (s, k), v in normal.rows.items()
        if v[6] >= 0 and (s == 3 or v[6] != truth[k // 48])
    ]
    race_wrong = [v[0] for v in eligible if v[5] >= 0 and v[5] != truth[v[0] // 48]]
    return dict(
        seed=seed,
        leak=leak,
        events=len(normal.rows),
        wrong=wrong,
        pairs=len(eligible),
        race_wrong=race_wrong,
        abstain=sum(v[5] < 0 for v in eligible),
        fallback=sum(v[7] for v in eligible),
        held=sum(v[6] < 0 for v in normal.rows.values()),
        cursor=cut["end"][1],
        pending=item,
        restored=latch,
        receipt=receipt,
        changed=changed,
        peak=run["peak"],
        total=run["total"],
    )


def study(build):
    fw = layout(build / "pd42.elf")
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        p = Path(tmp) / "data"
        material(p)
        streams = inputs(p, (1, b"pd42"))[0]
        cold = Probe(fw, streams, {}, EMPTY)
        r = cold.measure()
        check(r["end"] == [4, 3, 2059, 1] and len(cold.rows) == 1664)
        cases = []
        for seed, leak in [
            (3201, 1e11),
            (3201, 1e8),
            (4201, 1e8),
            (4203, 1e8),
            (4205, 1e8),
        ]:
            out = case(fw, streams, cold.checkpoint, seed, leak, cold.learner())
            print(out, flush=True)
            cases.append(out)
    return dict(rom=len(fw[0][0]), static=fw[0][3], cold=r, cases=cases)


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
