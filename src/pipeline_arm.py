"""PD46. Serial off-board writer with bounded outstanding groups."""

import json, tempfile
from pathlib import Path
from .group_arm import (
    Station,
    Groups,
    identity,
    main,
    setup,
    grade,
    layout,
    check,
    EMPTY,
    WORST,
)


class Writer(Station):
    def __init__(self, fw, streams, media, log, trace, depth, cut=None):
        super().__init__(fw, streams, media, log, 64, 0)
        self.queue = []
        self.depth = depth
        self.trace = trace
        self.failure = cut
        self.high = 0

    def reserve_output(self, duration):
        start = max(self.now, self.queue[-1][0]) if self.queue else self.now
        return start + duration

    def flush(self, pos=None):
        log = self.log
        end = self.reserve_output(self.trace[len(self.group_sizes) % len(self.trace)])
        self.group_sizes.append(len(log.rows))
        self.queue.append((end, pos, log.rows, log.raw, self.oldest))
        log.rows, log.raw, log.pending = [], [], {}
        self.oldest = None
        self.high = max(self.high, len(self.queue))
        check(self.high <= self.depth)
        if pos is not None:
            self.until = end
        elif len(self.queue) == self.depth:
            self.until = self.queue[0][0]

    def retire(self):
        while self.queue and self.queue[0][0] <= self.now:
            _, pos, rows, raw, first = self.queue[0]
            target = pos is not None and pos > 1559 and self.failure
            if target == "before":
                self.stop = ["before", pos]
                return True
            log = self.log
            active = log.rows, log.raw, log.pending
            log.rows, log.raw, log.pending = rows, raw, {}
            log.commit(pos)
            log.rows, log.raw, log.pending = active
            self.queue.pop(0)
            if first is not None:
                self.maximum = max(self.maximum, self.now - first)
            if target == "after":
                self.stop = ["after", pos]
                return True
        return False


def study(build):
    times = json.loads(Path("reports/pd45-v1/timing.json").read_text())["ns"][3]
    trace = [(v + 9) // 10 for v in times]
    runs = {}
    clocks = {}
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        folder = Path(tmp)
        sync, streams, base, truth = setup(build, folder)
        fw = layout(build / "pd46.elf")
        for name in ("sync", "pipeline", "constant", "before", "after", "stale"):
            image = sync if name == "sync" else fw
            path = folder / (name + ".db")
            tag = identity(image, streams)
            log = Groups(path, tag, True)
            cut = name if name in ("before", "after") else None
            media = base.checkpoint if cut or name == "stale" else EMPTY
            if cut:
                for (s, k), row in base.rows.items():
                    if s < 2:
                        log.stage(s, row)
                log.commit(1559)
                log.times.clear()
            for phase in ([name, name + "_restart"] if cut else [name]):
                try:
                    d = Writer(
                        image,
                        streams,
                        media,
                        log,
                        [WORST] if name == "constant" else trace,
                        1 if name == "sync" else 4,
                        cut,
                    )
                    r = d.measure()
                    pub = log.published()
                    raw = set(log.db.execute("SELECT * FROM raw"))
                    r.update(
                        grade=grade(pub, base, truth),
                        published=len(pub),
                        observations=len(raw),
                        position=log.position(),
                        groups=d.group_sizes,
                        depth=d.high,
                        wait=d.waiting,
                        confirmation=d.maximum,
                        reused=log.reused,
                        changed=log.changes,
                        repeated=log.duplicates,
                    )
                    print(
                        phase,
                        r["end"],
                        len(pub),
                        r["peak"],
                        r["depth"],
                        r["wait"],
                        r["grade"],
                        flush=True,
                    )
                    runs[phase] = r
                    clocks[phase] = log.times
                    if cut:
                        check(r["end"][0] == cut and d.store() == base.checkpoint)
                        previous, originals = pub, raw
                        media = d.store()
                    elif name == "stale":
                        check(r["end"][0] == 5 and r["end"][-1] == 43 and not pub)
                    elif r["error"]:
                        check(r["error"][2] == 32)
                    else:
                        check(
                            r["end"] == [4, 3, 2059, 1]
                            and log.position() == 2059
                            and not d.queue
                            and not log.rows
                            and not log.raw
                            and pub.keys() == base.rows.keys()
                            and base.learner() == d.learner()
                        )
                        if phase != name:
                            check(
                                originals <= raw
                                and all(pub[k] == v for k, v in previous.items())
                            )
                        check(all(pub[k] == v for k, v in d.rows.items()))
                finally:
                    log.close()
                if cut:
                    cut = None
                    log = Groups(path, tag)
    return dict(trace=trace, runs=runs, static=fw[0][3], rom=len(fw[0][0])), dict(
        ns=clocks
    )


if __name__ == "__main__":
    main(study)
