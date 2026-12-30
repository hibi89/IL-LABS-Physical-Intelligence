"""PD66: bound pending outputs and salvage pinned frames on capture overrun."""

import json
from pathlib import Path
from .bundle import OUTPUT, Replay
from .bundle_arm import Joint, SESSION, layout
from .bundle_cut import restart, WinnerChanged
from .guard_ring import Guard, connected, check, load, main, packet
from .group_arm import WORST


class Drain(Guard):
    salvage = True


class Bounded(Joint):
    def pressure(self):
        return self.log.used >= 8192

    def inject(self, pc):
        src = self.streams[self.s][0]
        if src.saved * 64 == len(src) and self.pressure():
            self.until = self.now + (WORST + 9) // 10
            self.log.store(OUTPUT, b"", self.log.take(self.now), self.until)
            check(not self.log.used)
            self.due = self.until
            self.extra = getattr(self, "extra", 0) + 1
            return
        super().inject(pc)

    def measure(self):
        r = super().measure()
        r["extra_sync"] = getattr(self, "extra", 0)
        return r


def recover(dest, mode, build, sources, base, r):
    with (dest / (mode + ".pi")).open("rb") as f:
        out = Replay(f, SESSION)
        check(not out.complete and not out.tail and out.saved[2] == 320)
        check(r["end"][:2] == ["hold", "full"] and r["end"][-2:] == [320, 320])
        raw = sources[2][0]
        for i in range(320):
            check(out.fetch(2, i) == packet(2, i, bytes(raw[i * 64 : i * 64 + 64])))
        fw = layout(build / ("pd50-direct.elf" if mode == "direct" else "pd50.elf"))
        try:
            r["restart"] = restart(
                out, fw, base.checkpoint, base.learner(), diagnose=True
            )
        except WinnerChanged as exc:
            r["restart"] = dict(hold="winner_changed", detail=exc.detail)


def study(build):
    timing = json.loads(Path("reports/pd57-v1/timing.json").read_text())
    images = {k: load(build / f"pd65-{k}.elf") for k in ("240", "host")}
    return connected(
        build, images, timing, channel=Drain, reader=Bounded, recover=recover
    )


if __name__ == "__main__":
    main(study)
