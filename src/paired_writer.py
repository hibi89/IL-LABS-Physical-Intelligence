"""PD47. Matched test-only runs with serial external persistence."""

import json, tempfile
from pathlib import Path
from .pipeline_arm import Writer, Groups, main, grade, check, setup, layout, identity


def study(build):
    ns = json.loads(Path("reports/pd45-v1/timing.json").read_text())["ns"][3]
    runs = {}
    times = {}
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        folder = Path(tmp)
        _, streams, base, truth = setup(build, folder)
        for condition, trace in (("zero", [0]), ("trace", [(v + 9) // 10 for v in ns])):
            for mode, n in (("direct", 47), ("cell", 46)):
                fw = layout(build / f"pd{n}.elf")
                key = condition + "_" + mode
                log = Groups(folder / (key + ".db"), identity(fw, streams), True)
                try:
                    for (s, k), row in base.rows.items():
                        if s < 2:
                            log.stage(s, row)
                    log.commit(1559)
                    log.times.clear()
                    d = Writer(fw, streams, base.checkpoint, log, trace, 4)
                    r = d.measure()
                    pub = log.published()
                    stats = grade(pub, base, truth)
                    if mode == "direct":
                        stats = {k: stats[k] for k in ("held", "mismatch")}
                    r.update(
                        elapsed=d.now,
                        idle=d.skipped,
                        grade=stats,
                        depth=d.high,
                        confirmation=d.maximum,
                        groups=d.group_sizes,
                        wait=d.waiting,
                        rom=len(fw[0][0]),
                        static=fw[0][3],
                    )
                    print(
                        key, r["end"], r["total"], d.now, r["peak"], stats, flush=True
                    )
                    check(
                        r["end"] == [4, 3, 2059, 1]
                        and not d.queue
                        and log.position() == 2059
                        and pub.keys() == base.rows.keys()
                        and d.learner() == base.learner()
                        and r["irq"] == 480
                        and all(pub[k] == v for k, v in d.rows.items())
                    )
                    runs[key] = r
                    times[key] = log.times
                finally:
                    log.close()
    return runs, dict(ns=times)


if __name__ == "__main__":
    main(study)
