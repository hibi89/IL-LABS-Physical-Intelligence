"""PD48. Exit the SQLite writer mid-transaction or immediately after commit."""

import os, sys, subprocess, json, tempfile, struct
from pathlib import Path
from .group_log import Groups
from .pipeline_arm import Writer, identity, main, check, setup, grade, layout


def child():
    path, tag, phase = sys.argv[2:]
    log = Groups(Path(path), tag)
    rows, raw = json.load(sys.stdin)
    for s, k, b in raw:
        check(log.read(s, k, bytes.fromhex(b)) == bytes.fromhex(b))
    for s, b in rows:
        log.stage(s, struct.unpack("<3I9i", bytes.fromhex(b)))
    if phase == "middle":
        count = 0

        def inserted():
            nonlocal count
            count += 1
            if count == 32:
                os._exit(72)
            return 0

        log.db.create_function("inserted", 0, inserted)
        log.db.execute(
            "CREATE TEMP TRIGGER watch AFTER INSERT ON decisions BEGIN SELECT inserted(); END"
        )
    log.commit()
    os._exit(73)


class Cut(Writer):
    def retire(self):
        if self.queue and self.queue[0][0] <= self.now and len(self.log.times) == 3:
            _, pos, rows, raw, _ = self.queue[0]
            check(
                pos is None and len(rows) == 64 and raw and not any(x[0] for x in raw)
            )
            self.expected = self.log.published()
            self.readings = set(self.log.db.execute("SELECT * FROM raw"))
            self.log.close()
            batch = [
                [(s, b.hex()) for s, k, b, c in rows],
                [(s, k, b.hex()) for _, s, k, b, c in raw],
            ]
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "src.cut_writer",
                    "--worker",
                    str(self.path),
                    self.tag,
                    self.phase,
                ],
                text=True,
                input=json.dumps(batch),
                timeout=60,
            )
            check(proc.returncode == (72 if self.phase == "middle" else 73))
            if self.phase == "after":
                self.expected.update(
                    {(s, k): list(struct.unpack("<3I9i", b)) for s, k, b, c in rows}
                )
                self.readings.update((s, k, b, c) for _, s, k, b, c in raw)
            self.stop = [self.phase, proc.returncode, len(raw)]
            return True
        return super().retire()


def study(build):
    trace = [
        (v + 9) // 10
        for v in json.loads(Path("reports/pd45-v1/timing.json").read_text())["ns"][3]
    ]
    runs = {}
    times = {}
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        folder = Path(tmp)
        _, streams, base, truth = setup(build, folder)
        fw = layout(build / "pd46.elf")
        tag = identity(fw, streams)
        for phase, n in (("middle", 192), ("after", 256)):
            path = folder / (phase + ".db")
            log = Groups(path, tag, True)
            try:
                for (s, k), row in base.rows.items():
                    if s < 2:
                        log.stage(s, row)
                log.commit(1559)
                log.times.clear()
                d = Cut(fw, streams, base.checkpoint, log, trace, 4)
                d.phase, d.path, d.tag = phase, path, tag
                start = d.measure()
                check(start["end"][0] == phase and d.store() == base.checkpoint)
            finally:
                log.close()
            log = Groups(path, tag)
            try:
                check(log.db.execute("PRAGMA integrity_check").fetchall() == [("ok",)])
                check(
                    log.position() == 1559
                    and len(d.expected) == 1024 + n
                    and log.published() == d.expected
                    and set(log.db.execute("SELECT * FROM raw")) == d.readings
                )
                later = Writer(fw, streams, d.store(), log, trace, 4)
                r = later.measure()
                pub = log.published()
                check(
                    r["end"] == [4, 3, 2059, 1]
                    and log.position() == 2059
                    and not later.queue
                    and log.duplicates == n
                    and pub.keys() == base.rows.keys()
                    and base.learner() == later.learner()
                    and all(pub[k] == v for k, v in d.expected.items())
                    and d.readings <= set(log.db.execute("SELECT * FROM raw"))
                )
                runs[phase] = dict(
                    cut=start,
                    restart=r,
                    retained=n,
                    readings=len(d.readings),
                    reused=log.reused,
                    duplicates=log.duplicates,
                    grade=grade(pub, base, truth),
                )
                times[phase] = log.times
                print(phase, start["end"], n, log.reused, r["end"], flush=True)
            finally:
                log.close()
    return runs, dict(restart_ns=times)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        child()
    else:
        main(study)
