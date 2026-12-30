"""PD63. Isolate recorder scheduling and acknowledgement boundaries."""

import json
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from .paired_queue import (
    CAP,
    RAM,
    SIZE,
    Recorder,
    Sliced,
    check,
    clock,
    load,
    main,
    packet,
)
from .change_test import trial


def audit(image, mode, frames, wide=False):
    q = Recorder(image, mode, SIZE + 4 + 4096 * wide)
    for f in frames[:16]:
        check(q.push(f))
    for _ in range(16):
        before = bytes(q.vm.mem_read(RAM, q.size))
        q.call(3, 4)
        check(bytes(q.vm.mem_read(RAM, q.size)) == before)
        q.call(2)
    q.call(2, 2)
    for i in range(16, len(frames)):
        if not q.push(frames[i]):
            break
    else:
        raise AssertionError("expected saturation")
    check(q.status()[2] == i)
    for start in range(0, i - 15, 16):
        if start:
            for _ in range(16):
                q.call(2)
        check(
            bytes(q.vm.mem_read(RAM + 152, 2112))
            == b"".join(frames[start : start + 16])
        )
        q.ack()
        q.call(3, 4)
    check(q.status()[2] == i % 16)
    return i


def replay(image, mode, raw, frames, profile, wide=False):
    log = SimpleNamespace(file=SimpleNamespace(f=None))
    s = Sliced(
        log,
        2,
        (raw, b"", b""),
        profile,
        CAP + 4096 * wide,
        image=image,
        packed=mode,
        wide=wide,
    )
    status = "ok"
    for _, op in s.jobs:
        if op == "issue":
            continue
        if op != "done":
            status = op
            break
        check(s.buffer == b"".join(frames[s.saved : s.saved + 16]))
        s.saved += 16
        s.buffer = None
    if status == "ok":
        check(s.saved == s.arrived == 384 and s.board.status()[::2] == (0, 0))
    return dict(status=status, saved=s.saved, **s.stats())


def study(build, wide=False):
    image = load(build / ("pd64.elf" if wide else "pd62.elf"))
    timing = json.loads(Path("reports/pd57-v1/timing.json").read_text())["cell"][
        "joint"
    ]
    runs = []
    audits = []
    for seed in (3201, *range(4201, 4206), 6301):
        raw = (
            np.random.default_rng(seed).integers(-32768, 32768, 24576, dtype="<i2")
            if seed == 6301
            else np.asarray(trial(seed, False, "unknown")[0], dtype="<i2").ravel()
        )
        frames = [packet(2, i, v.tobytes()) for i, v in enumerate(raw.reshape(384, 64))]
        for mode in range(1 if wide else 3):
            if seed == 3201:
                audits.append(audit(image, mode, frames, wide))
            positions = list(range(24) if seed == 3201 else (0, 3))
            if wide and seed in (3201, 6301):
                positions.append(-1)
            for phase in positions:
                profile = clock(timing, False, False)[0][2]
                for pos in ((3, 4) if phase == -1 else (phase,)):
                    profile["groups"][pos][1] = 36414500
                runs.append(
                    dict(
                        seed=seed,
                        mode=mode,
                        phase=phase,
                        **replay(image, mode, raw, frames, profile, wide)
                    )
                )
        print(seed, len(runs), flush=True)
    return dict(audits=audits, runs=runs), {}


if __name__ == "__main__":
    main(study)
