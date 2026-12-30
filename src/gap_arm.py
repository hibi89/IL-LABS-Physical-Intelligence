"""PD54. A missing frame is an explicit ADC fault, never a normal EOF."""

import json, tempfile
from pathlib import Path
from .chain_tape import Prefix, SealedSpool
from .chain_test import SESSION
from .spool_arm import Elastic, Verified, Groups, check, grade, main, layout, setup


def schedules():
    samples = json.loads(Path("reports/pd53-v1/timing.json").read_text())["streams"]
    trace = [
        (n + 9) // 10
        for n in json.loads(Path("reports/pd45-v1/timing.json").read_text())["ns"][3]
    ]
    return samples, trace


def prime(log, base):
    for (s, k), row in base.rows.items():
        if s < 2:
            log.stage(s, row)
    log.commit(1559)
    log.times.clear()


class Cut(Elastic):
    lag_frames = 15

    def retire(self):
        if super().retire():
            return True
        if len(self.log.times) == 3:
            self.stop = ["cut", self.s, self.i]
            return True
        return False


class Gap(Verified):
    def frame_payload(self, raw, i):
        if i == raw.saved:
            return b""
        return super().frame_payload(raw, i)


def run(folder, fw, name, src, base, truth):
    sample, trace = schedules()
    job = SESSION.hex() + name
    db = folder / (name + ".db")
    path = folder / (name + ".rec")
    empty = (None, b"", b"")
    log = Groups(db, job, True)
    try:
        prime(log, base)
        with path.open("x+b", buffering=0) as f:
            spool = SealedSpool(f, 2, src, sample[2], 48, SESSION)
            d = Cut(
                fw,
                [empty, empty, (spool, *src[1:]), empty],
                base.checkpoint,
                log,
                trace,
                4,
            )
            r = d.measure()
            first = log.published()
            prior = set(log.db.execute("SELECT * FROM raw"))
            check(
                r["end"][0] == "cut" and len(first) == 1216 and log.position() == 1559
            )
            check(d.store() == base.checkpoint and spool.q and spool.saved < 384)
            media = d.store()
            f.seek(0, 2)
            check(f.write(spool.q[0][:37]) == 37)
            r.update(arrived=spool.arrived, saved=spool.saved, published=len(first))
            times = dict(input=spool.elapsed, output=log.times)
        del d, spool, src
    finally:
        log.close()
    log = Groups(db, job)
    try:
        with path.open("rb", buffering=0) as f:
            raw = Prefix(f, SESSION, 2)
            check(raw.saved == r["saved"] and raw.tail == 37)
            later = Gap(
                fw,
                [empty, empty, (raw, raw.probes, raw.labels), empty],
                media,
                log,
                trace,
                4,
            )
            end = later.measure()
            pub = log.published()
            stats = grade(pub, base, truth)
            if name == "direct":
                stats = {k: stats[k] for k in ("held", "mismatch")}
            end.update(
                published=len(pub),
                duplicates=log.duplicates,
                reused=log.reused,
                changes=log.changes,
                grade=stats,
                position=log.position(),
                tail=raw.tail,
            )
            print(
                name,
                r["end"],
                r["arrived"],
                raw.saved,
                end["end"],
                end["error"],
                len(pub),
                log.duplicates,
                log.reused,
                flush=True,
            )
            check(
                end["end"][0] == 5
                and end["error"][:2] == [2, raw.saved]
                and later.store() == media
                and later.learner() == base.learner()
                and log.position() == 1559
            )
            check(
                all(pub[k] == row for k, row in first.items())
                and prior <= set(log.db.execute("SELECT * FROM raw"))
            )
            check(
                not stats["mismatch"]
                and all(s < 2 or (s == 2 and k < raw.saved * 64) for s, k in pub)
            )
            times["replay"] = log.times
            return dict(cut=r, restart=end), times
    finally:
        log.close()


def study(build):
    runs = {}
    times = {}
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        folder = Path(tmp)
        _, sources, base, truth = setup(build, folder)
        for name, image in (("cell", "pd50.elf"), ("direct", "pd50-direct.elf")):
            runs[name], times[name] = run(
                folder, layout(build / image), name, sources[2], base, truth
            )
    return runs, times


if __name__ == "__main__":
    main(study)
