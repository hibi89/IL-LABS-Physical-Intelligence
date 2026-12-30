"""PD74. Charge every output call to the virtual reader before it can proceed."""

from concurrent.futures import ProcessPoolExecutor
import json, tempfile
from pathlib import Path
import numpy as np

from .output_arm import Engine, Output, DeviceFile, limits
from .early_arm import regenerate
from .session_arm import (
    Capture,
    Replay,
    SESSION,
    EMPTY,
    compare,
    check,
    setup,
    main,
    load,
    capture,
)


class SerialEngine(Engine):
    reader = None

    def invoke(self, *args, **kwargs):
        rc = super().invoke(*args, **kwargs)
        if self.reader is not None:
            self.reader.wait_for("output", self.cost)
        return rc


class SerialOutput(Output):
    engine = SerialEngine


class Charged(Capture):
    def __init__(self, *args):
        super().__init__(*args)
        self.log.board.reader = self
        self.wait_for("output", self.log.board.cost)

    def flush(self, pos=None):
        start = self.now
        super().flush(pos)
        self.until += self.now - start

    def inject(self, pc):
        start = self.now
        prior = getattr(self, "extra", 0)
        super().inject(pc)
        if getattr(self, "extra", 0) != prior:
            self.until += self.now - start
            self.due = self.until


def execute(build, dest, sources, base, truth, timing, image, mode, engine):
    original = []

    class Reader(Charged):
        def measure(self):
            r = super().measure()
            original.extend((self.learner(), self.store(), self.log.board))
            return r

    dest.mkdir()
    path, fw, r, t = capture(
        build,
        dest,
        sources,
        base,
        truth,
        timing,
        image,
        mode,
        reader=Reader,
        journal=DeviceFile,
        physical="pd71.elf",
        pending=lambda f, s: SerialOutput(f, s, engine),
    )
    r["engine"] = original[2].stats()
    cost = sum(r["engine"]["cost"])
    check(cost == r["delays"]["output"])
    r["all_cpu"] = r["cpu"] + cost
    return path, fw, r, t, original[:2]


def sources_from(out):
    check(out.complete)
    src = [(None, b"", b"")] * out.first
    for s in range(out.first, 4):
        raw = b"".join(out.fetch(s, i)[:128] for i in range(out.saved[s]))
        src.append((np.frombuffer(raw, dtype="<i2"), *out.meta[s]))
    return src


def exercise(build, mode):
    timing = json.loads(Path("reports/pd57-v1/timing.json").read_text())
    image = load(build / "pd65-240.elf")
    runs, times = {}, {}
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        folder = Path(tmp)
        _, sources, base, truth = setup(build, folder)
        media = EMPTY if mode == "cold" else base.checkpoint
        for label, number in (("linear", 73), ("bisect", 74)):
            engine = load(build / f"pd{number}.elf")
            path, fw, r, t, original = execute(
                build, folder / label, sources, base, truth, timing, image, mode, engine
            )
            print(mode, label, r["end"], r["engine"], r["all_cpu"], flush=True)
            with path.open("rb") as f:
                out = Replay(f, SESSION)
                if out.complete:
                    r["clock_only"] = regenerate(fw, out, media, original, True)
                    copy, _, again, ta, new = execute(
                        build,
                        folder / (label + "-second"),
                        sources_from(out),
                        base,
                        truth,
                        timing,
                        image,
                        mode,
                        engine,
                    )
                    with copy.open("rb") as g:
                        second = Replay(g, SESSION)
                        r["match"] = dict(
                            file=copy.read_bytes() == path.read_bytes(),
                            model=new[0] == original[0],
                            media=new[1] == original[1],
                            rows=compare(second.rows, out.rows),
                            raw=compare(second.raw, out.raw),
                            finish=again["finish"] == r["finish"],
                        )
                    t["second"] = ta["initial"]
                    if label == "linear":
                        reference = out
                    else:
                        r["vs_linear"] = dict(
                            rows=compare(reference.rows, out.rows),
                            raw=compare(reference.raw, out.raw),
                            class_changes=compare(
                                {k: v[6] for k, v in reference.rows.items()},
                                {k: v[6] for k, v in out.rows.items()},
                            ),
                        )
                    print(mode, label, r["match"], r["clock_only"], flush=True)
            runs[label], times[label] = r, t
    return runs, times


def study(build):
    runs = {"limits": {str(n): limits(load(build / f"pd{n}.elf")) for n in (73, 74)}}
    times = {}
    with ProcessPoolExecutor(3) as pool:
        jobs = {
            mode: pool.submit(exercise, build, mode)
            for mode in ("cell", "direct", "cold")
        }
        for mode, job in jobs.items():
            runs[mode], times[mode] = job.result()
    return runs, times


if __name__ == "__main__":
    main(study)
