"""PD50. Firmware-side validation of frames after external acquisition."""

import json, tempfile
from pathlib import Path
from .pipeline_arm import Writer, Groups, check, setup, layout, grade, identity, main
from .signal_tape import Recording, store


class Verified(Writer):
    damage = None

    def frame_payload(self, raw, i):
        block = raw.fetch(i)
        if self.s == 2 and i == 10 and self.damage:
            if self.damage == "repeat":
                return raw.fetch(i - 1)
            b = bytearray(block)
            b[0 if self.damage == "data" else -1] ^= 1
            return bytes(b)
        return block


def trial_run(folder, fw, tag, streams, base, truth, cls, name, damage, trace):
    log = Groups(folder / (name + ".db"), tag, True)
    try:
        for (s, k), row in base.rows.items():
            if s < 2:
                log.stage(s, row)
        log.commit(1559)
        log.times.clear()
        d = cls(fw, streams, base.checkpoint, log, trace, 4)
        d.damage = damage
        r = d.measure()
        pub = log.published()
        stats = grade(pub, base, truth)
        if "direct" in name:
            stats = {k: stats[k] for k in ("held", "mismatch")}
        r.update(
            grade=stats,
            published=len(pub) - 1024,
            elapsed=d.now,
            wait=d.waiting,
            position=log.position(),
            rom=len(fw[0][0]),
            static=fw[0][3],
        )
        print(
            name,
            r["end"],
            r["error"],
            r["peak"],
            r["isr"],
            r["total"],
            stats,
            flush=True,
        )
        if damage:
            check(
                r["error"][:2] == [2, 10]
                and r["end"][0] == 5
                and len(pub) == 1024
                and log.position() == 1559
                and d.store() == base.checkpoint
            )
        elif r["error"]:
            check(r["error"][2] == 32)
        else:
            check(
                r["end"] == [4, 3, 2059, 1]
                and r["irq"] == 480
                and d.learner() == base.learner()
                and not stats["mismatch"]
                and log.position() == 2059
                and not d.queue
                and pub.keys() == base.rows.keys()
                and all(pub[k] == v for k, v in d.rows.items())
            )
        return r, log.times
    finally:
        log.close()


def study(build):
    trace = [
        (v + 9) // 10
        for v in json.loads(Path("reports/pd45-v1/timing.json").read_text())["ns"][3]
    ]
    runs = {}
    times = {}
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        folder = Path(tmp)
        _, sources, base, truth = setup(build, folder)
        keys = [
            store(folder / f"{i}.rec", i, src, 16)[0] for i, src in enumerate(sources)
        ]
        check(keys == json.loads(Path("reports/pd49-v1/run.json").read_text())["keys"])
        with Recording(folder, keys) as tape:
            for mode, plain, checked in (
                ("direct", "pd47", "pd50-direct"),
                ("cell", "pd46", "pd50"),
            ):
                for version, cls in ((plain, Writer), (checked, Verified)):
                    fw = layout(build / (version + ".elf"))
                    tag = identity(fw, sources)
                    for damage in (
                        [None] if cls == Writer else [None, "data", "crc", "repeat"]
                    ):
                        name = mode + "_" + version + "_" + (damage or "clean")
                        runs[name], times[name] = trial_run(
                            folder,
                            fw,
                            tag,
                            tape.streams,
                            base,
                            truth,
                            cls,
                            name,
                            damage,
                            trace,
                        )
    return runs, dict(ns=times)


if __name__ == "__main__":
    main(study)
