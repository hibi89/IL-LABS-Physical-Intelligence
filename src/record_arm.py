"""PD49. Reboot an ARM station from closed input files and two durable stores."""

import json, tempfile
from pathlib import Path
from .pipeline_arm import (
    Writer,
    Groups,
    layout,
    grade,
    setup,
    main,
    EMPTY,
    check,
    identity,
)
from .signal_tape import store, backlog, Recording, Hold, HEAD, PROBES, FRAME


class Stop(Writer):
    def retire(self):
        if super().retire():
            return True
        if (
            self.start
            and self.s == 2
            and len(self.log.times) != getattr(self, "seen", -1)
        ):
            self.seen = len(self.log.times)
            if len(self.log.published()) == 1216:
                self.stop = ["cut", self.i]
                return True
        return False


def faults(folder, keys):
    path = folder / "0.rec"
    data = path.read_bytes()
    start = HEAD.size + PROBES + 512
    results = []
    for what, idx in (
        ("probe", HEAD.size + 8),
        ("label", HEAD.size + PROBES),
        ("frame", start + 55),
        ("order", 0),
        ("short", 0),
        ("swap", 0),
        ("missing", 0),
    ):
        b = bytearray(data)
        if idx:
            b[idx] ^= 1
        elif what == "order":
            b[start : start + 2 * FRAME] = (
                b[start + FRAME : start + 2 * FRAME] + b[start : start + FRAME]
            )
        elif what == "short":
            b = b[:-1]
        elif what == "swap":
            b = (folder / "1.rec").read_bytes()
        if what == "missing":
            path.unlink()
        else:
            path.write_bytes(b)
        try:
            with Recording(folder, keys):
                raise AssertionError(what)
        except Hold:
            results.append(what)
        finally:
            path.write_bytes(data)
    return results


def study(build):
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        root = Path(tmp)
        _, streams, base, truth = setup(build, root)
        fw = layout(build / "pd46.elf")
        tag = identity(fw, streams)
        result = {}
        timings = {}
        keys = []
        for batch in (1, 16, 64):
            out = root / str(batch)
            out.mkdir()
            samples = []
            for s, stream in enumerate(streams):
                path = out / f"{s}.rec"
                key, t = store(path, s, stream, batch)
                if batch == 1:
                    keys.append(key)
                check(keys[s] == key)
                samples.append(dict(**t, **backlog(t["groups"])))
            timings[str(batch)] = samples
            print(batch, [v["peak"] for v in samples], flush=True)
        folder = root / "16"
        result["bytes"] = [(folder / f"{i}.rec").stat().st_size for i in range(4)]
        result["keys"] = keys
        result["hold"] = faults(folder, keys)
        trace = [
            (n + 9) // 10
            for n in json.loads(Path("reports/pd45-v1/timing.json").read_text())["ns"][
                3
            ]
        ]
        db = root / "out.db"
        media = EMPTY
        for name, cls in (("cut", Stop), ("restart", Writer)):
            with Recording(folder, keys) as tape:
                log = Groups(db, tag, name == "cut")
                try:
                    d = cls(fw, tape.streams, media, log, trace, 4)
                    r = d.measure()
                    pub = log.published()
                    raw = set(log.db.execute("SELECT * FROM raw"))
                    r.update(
                        position=log.position(),
                        published=len(pub),
                        read=[a.reads for a, b, c in tape.streams],
                        reused=log.reused,
                        duplicates=log.duplicates,
                        grade=grade(pub, base, truth),
                    )
                    print(name, r["end"], r["read"], len(pub), r["grade"], flush=True)
                    check(not r["grade"]["mismatch"])
                    if name == "cut":
                        check(
                            r["end"][0] == "cut"
                            and len(pub) == 1216
                            and log.position() == 1559
                        )
                        media = d.store()
                        first, prior = pub, raw
                    else:
                        check(
                            r["end"] == [4, 3, 2059, 1]
                            and log.position() == 2059
                            and not d.queue
                            and pub.keys() == base.rows.keys()
                            and d.learner() == base.learner()
                            and prior <= raw
                            and log.duplicates == 192
                            and all(pub[k] == v for k, v in first.items())
                            and all(pub[k] == v for k, v in d.rows.items())
                        )
                    result[name] = r
                    timings[name] = dict(
                        preflight=tape.preflight,
                        reads=[a.ns for a, b, c in tape.streams],
                        sqlite=log.times,
                    )
                finally:
                    log.close()
        return result, timings


if __name__ == "__main__":
    main(study)
