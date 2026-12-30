"""PD71. Read the charge state before the durable output fence."""

import json, tempfile
from pathlib import Path
from .barrier_arm import count_bytes
from .session_arm import (
    Capture,
    Rebuild,
    Replay,
    SESSION,
    EMPTY,
    capture,
    compare,
    check,
    load,
    main,
    setup,
    BUS,
)


def observe(build, folder, sources, base, truth, timing, image, mode):
    original = []

    class Reference(Capture):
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
        physical="pd71.elf",
    )
    return path, fw, r, t, original


def regenerate(fw, out, media, original, timed):
    d = Rebuild(fw, out, media, timed)
    r = d.measure()
    return dict(
        end=r["end"],
        rows=compare(d.rows, out.rows),
        observations=compare(d.log.raw, out.raw),
        model=count_bytes(d.learner(), original[0]),
        storage=count_bytes(d.store(), original[1]),
        arm=r["arm"],
    )


def reject(fw, out, media, at):
    class Reject(Rebuild):
        boundary = 0

        def mail(self, vm, *args):
            if int.from_bytes(vm.mem_read(BUS, 4), "little") == 7:
                self.boundary += 1
                if self.boundary == at:
                    self.before = self.store()
                    self.answer(0)
                    return
            super().mail(vm, *args)

    d = Reject(fw, out, media, True)
    r = d.measure()
    check(r["end"][0] == 5 and r["end"][-1] == 42 and d.boundary == at)
    check(d.before == d.store() and (at != 1 or d.before == media))
    return dict(end=r["end"], changed=count_bytes(d.before, d.store()))


def study(build):
    timing = json.loads(Path("reports/pd57-v1/timing.json").read_text())
    image = load(build / "pd65-240.elf")
    runs, times = {}, {}
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        folder = Path(tmp)
        _, sources, base, truth = setup(build, folder)
        for mode in ("cell", "direct", "cold"):
            path, fw, r, t, original = observe(
                build, folder, sources, base, truth, timing, image, mode
            )
            media = EMPTY if mode == "cold" else base.checkpoint
            with path.open("rb") as f:
                out = Replay(f, SESSION)
                for name, timed in (("timed", True), ("fixed", False)):
                    r[name] = regenerate(fw, out, media, original, timed)
                    print(mode, name, r[name], flush=True)
                if mode == "cell":
                    r["reject"] = [reject(fw, out, media, i) for i in (1, 2)]
                    print(r["reject"], flush=True)
            runs[mode], times[mode] = r, t
    return runs, times


if __name__ == "__main__":
    main(study)
