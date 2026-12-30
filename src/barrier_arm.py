"""PD70. Checkpoint delay is also part of the simulated analog state."""

import io, json, tempfile
from pathlib import Path
from .bundle import Replay, Hold, WAIT, BARRIER, scan, TAG
from .session_arm import (
    Journal,
    Capture,
    Rebuild,
    capture,
    compare,
    SESSION,
    EMPTY,
    check,
    main,
    load,
    setup,
)


class WaitJournal(Journal):
    version = b"PI70"

    def suffix(self, kind):
        return WAIT.pack(self.pending) if kind == BARRIER else b""


class WaitCapture(Capture):
    def flush(self, pos=None):
        self.log.file.pending = self.trace[len(self.group_sizes) % len(self.trace)]
        super().flush(pos)


class WithWait(Rebuild):
    def __init__(self, fw, out, media, restore=True):
        super().__init__(fw, out, media, True)
        self.boundaries = iter(out.boundaries)
        self.restore = restore

    def flush(self, pos=None):
        cursor, slots = next(self.boundaries)
        check(cursor == pos)
        super().flush(pos)
        if self.restore:
            self.until = self.now + slots


def count_bytes(a, b):
    return sum(x != y for x, y in zip(a, b, strict=True))


def rebuild(fw, out, media, original, restore):
    d = WithWait(fw, out, media, restore)
    r = d.measure()
    check(next(d.boundaries, None) is None)
    return dict(
        end=r["end"],
        rows=compare(d.rows, out.rows),
        observations=compare(d.log.raw, out.raw),
        model=count_bytes(d.learner(), original[0]),
        storage=count_bytes(d.store(), original[1]),
        arm=r["arm"],
    )


def damage(data, fw, media):
    for removed in (1, TAG + WAIT.size):
        out = Replay(io.BytesIO(data[:-removed]), SESSION)
        try:
            WithWait(fw, out, media)
        except Hold:
            continue
        raise AssertionError("cut accepted")
    bad = bytearray(data)
    bad[-TAG - 1] ^= 1
    try:
        Replay(io.BytesIO(bad), SESSION)
    except Hold:
        return
    raise AssertionError("damaged wait accepted")


def study(build):
    timing = json.loads(Path("reports/pd57-v1/timing.json").read_text())
    image = load(build / "pd65-240.elf")
    runs, times = {}, {}
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        folder = Path(tmp)
        _, sources, base, truth = setup(build, folder)
        for mode in ("cell", "direct", "cold"):
            original = []

            class Reference(WaitCapture):
                def measure(self):
                    r = super().measure()
                    original.extend((self.learner(), self.store()))
                    return r

            path, fw, r, t = capture(
                build,
                folder,
                sources,
                base,
                truth,
                timing,
                image,
                mode,
                reader=Reference,
                journal=WaitJournal,
            )
            media = EMPTY if mode == "cold" else base.checkpoint
            damage(path.read_bytes(), fw, media)
            with path.open("rb") as f:
                out = Replay(f, SESSION)
                r["waits"] = out.boundaries
                for name, restore in (("full", True), ("omit", False)):
                    r[name] = rebuild(fw, out, media, original, restore)
                    print(mode, name, r[name], flush=True)
            runs[mode], times[mode] = r, t
    return runs, times


if __name__ == "__main__":
    main(study)
