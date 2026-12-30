"""PD56. More sample slots versus delaying all output until a stream boundary."""

import tempfile
from pathlib import Path
from .shared_arm import Shared, run, setup, main, check, Hold
from .live_spool import PERIOD


class Monitor(Shared):
    pending_bytes = 0

    def account(self):
        n = sum(len(rows) * 48 + len(raw) * 20 for _, _, rows, raw, _ in self.queue)
        self.pending_bytes = max(
            self.pending_bytes, n + len(self.log.rows) * 48 + len(self.log.raw) * 20
        )

    def retire(self):
        if self.queue and self.queue[0][0] <= self.now:
            self.account()
        if hasattr(self, "current"):
            src = self.current
            at = self.now - self.epoch
            if src.arrived * 64 < len(src) and at >= (src.arrived + 1) * PERIOD:
                try:
                    src.advance(at)
                except Hold as exc:
                    self.stop = [
                        "hold",
                        str(exc),
                        self.s,
                        self.i,
                        src.arrived,
                        src.saved,
                    ]
                    return True
        return super().retire()

    def flush(self, pos=None):
        self.account()
        super().flush(pos)

    def measure(self):
        r = super().measure()
        self.account()
        r.update(output_bytes=self.pending_bytes)
        return r


class Deferred(Monitor):
    def __init__(self, *args):
        super().__init__(*args)
        self.depth = 9
        self.deferred = []

    def account(self):
        super().account()
        n = sum(len(rows) * 48 + len(raw) * 20 for rows, raw, _ in self.deferred)
        self.pending_bytes = max(
            self.pending_bytes, n + len(self.log.rows) * 48 + len(self.log.raw) * 20
        )

    def flush(self, pos=None):
        self.account()
        log = self.log
        if pos is None:
            check(len(self.deferred) < 8 and not self.queue)
            self.deferred.append((log.rows, log.raw, self.oldest))
            log.rows, log.raw, log.pending = [], [], {}
            self.oldest = None
            return
        if self.deferred:
            check(self.current.saved * 64 == len(self.current))
            active = log.rows, log.raw, log.pending, self.oldest
            while self.deferred:
                log.rows, log.raw, self.oldest = self.deferred.pop(0)
                log.pending = {}
                super().flush()
            log.rows, log.raw, log.pending, self.oldest = active
        super().flush(pos)


def study(build):
    runs = {}
    times = {}
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        folder = Path(tmp)
        _, sources, base, truth = setup(build, folder)
        for policy, cls, cap in (
            ("control", Monitor, 48),
            ("wide", Monitor, 160),
            ("defer", Deferred, 48),
        ):
            for mode in ("cell", "direct", "cold"):
                name = policy + "_" + mode
                runs[name], times[name] = run(
                    folder,
                    build,
                    sources,
                    base,
                    truth,
                    name,
                    mode == "cold",
                    mode == "direct",
                    True,
                    mode != "cold",
                    cap,
                    cls,
                )
    return runs, times


if __name__ == "__main__":
    main(study)
