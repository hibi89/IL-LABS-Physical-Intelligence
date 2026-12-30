"""Power-cut injection on the actual Cortex-M4 checkpoint routines."""

from .verify_arm import load, machine, RAM, STOP, ar
from .fixed import make, predict, parameters, hardware
from .adapt import weights, update, stats, program
import argparse, struct, json, zlib, subprocess
from pathlib import Path
import numpy as np

SIZE = 632
WRITE = 628
EMPTY = b"\xff" * SIZE


def require(ok, label):
    if not ok:
        raise ValueError(label)


def config(seed, rev=1):
    w, g = hardware(seed)
    if rev == 2:
        b = weights(update(stats(501, 1024), stats(801, 512)))
        r = g + np.random.default_rng(seed + 3500).normal(0, 0.005, g.shape)
        w = program(b, r)
    return (
        struct.pack("<4I", seed, rev, rev, 1)
        + parameters((w, g)).astype("<i4").tobytes()
    )


def position(rec):
    return struct.unpack_from("<Q", rec, 424)[0]


def pending(rec):
    return struct.unpack_from("<I", rec, 616)[0]


def event(rec):
    return list(struct.unpack_from("<QQQ7i", rec, 560))


def partial(rec, n):
    return rec[:n] + EMPTY[n:]


def flip(rec, bit):
    a = bytearray(rec)
    a[bit // 8] ^= 1 << (bit % 8)
    return bytes(a)


class Driver:
    def __init__(self, image):
        self.entry, code = image
        self.vm = machine(code, b"", bytes(136))

    def call(self, args):
        vm = self.vm
        vm.mem_write(RAM, args)
        vm.reg_write(ar.UC_ARM_REG_R0, RAM)
        vm.reg_write(ar.UC_ARM_REG_SP, RAM + 32768)
        vm.reg_write(ar.UC_ARM_REG_LR, STOP | 1)
        vm.emu_start(self.entry, STOP, count=300000)
        require(vm.reg_read(ar.UC_ARM_REG_PC) == STOP, "timeout")
        return struct.unpack("<i", struct.pack("<I", vm.reg_read(ar.UC_ARM_REG_R0)))[0]

    def boot(self, a, b, cfg):
        return self.call(a + b + EMPTY + cfg + bytes(20))

    def record(self, old, cfg, x=(), ack=1, offset=None, expect=None):
        if offset is None:
            offset = position(old) if old else 0
        samples = np.asarray(x, dtype="<i2").tobytes()
        rc = self.call(
            (old or EMPTY)
            + EMPTY
            + EMPTY
            + cfg
            + struct.pack("<QIII", offset, len(x), ack, 1 if old else 3)
            + samples
        )
        if expect is not None:
            require(rc == expect, ("expected rejection", rc, expect))
            return
        require(0 <= rc <= len(x) and (not len(x) or rc > 0), ("record", rc))
        rec = bytes(self.vm.mem_read(RAM + SIZE * 2, SIZE))
        require(position(rec) == offset + rc and rec[8:424] == cfg, "progress/config")
        require(zlib.crc32(rec[:620]) == struct.unpack_from("<I", rec, 620)[0], "crc")
        return rec


def audit(driver):
    cfg, new = config(1301), config(1301, 2)
    root = driver.record(None, cfg)
    first = driver.record(root, cfg, [2300])
    second = driver.record(first, cfg, [0, 0, 0, 4096])
    result = driver.record(second, cfg, [0] * 15)
    require(pending(result) and event(result)[:3] == [0, 4, 19], "two pulses")
    learned = driver.record(result, new)
    checks = {}
    for label, old, current in [
        ("first", root, first),
        ("second", first, second),
        ("output", second, result),
        ("update", result, learned),
    ]:
        for n in range(WRITE + 1):
            wanted = current[8:424] if n == WRITE else old[8:424]
            require(
                driver.boot(old, partial(current, n), wanted) == int(n == WRITE),
                (label, n),
            )
        checks[label] = WRITE + 1
    for i in range(WRITE * 8):
        require(driver.boot(result, flip(learned, i), cfg) == 0, ("bit", i))
    require(driver.boot(flip(result, 1), flip(learned, 2), cfg) == -1, "both corrupt")
    require(driver.boot(root, driver.record(None, new), cfg) == -2, "conflict")
    for field in (0, 4, 8, 12, 16, 415):
        require(driver.boot(result, learned, flip(new, field * 8)) == -3, "version")
    require(driver.boot(result, learned, cfg) == -3, "stale fallback")
    driver.record(first, new, expect=-5)
    driver.record(second, new, expect=-5)
    driver.record(result, cfg, [0], ack=0, expect=-5)
    driver.record(first, cfg, [0], offset=2, expect=-4)
    driver.record(first, cfg, [0], offset=0, expect=-4)
    driver.record(second, cfg, [0] * 16, expect=-6)
    return dict(
        cuts=checks,
        bits=WRITE * 8,
        slot_bytes=SIZE,
        bytes_per_save=WRITE,
        guards="PASS",
    )


def accept(ledger, stream, rec):
    if not pending(rec):
        return 0
    e = event(rec)
    key = (stream, e[0])
    if key in ledger:
        require(ledger[key] == e, "conflicting delivery")
        return 1
    ledger[key] = e
    return 0


def stream(image, seed, damaged):
    driver = Driver(image)
    x, _, _, _ = make(seed, damaged)
    cfg = config(seed)
    # The source owns a distinct ID for each immutable recording.
    stream_id = seed * 2 + int(damaged)
    cfg = struct.pack("<I", stream_id) + cfg[4:]
    rng = np.random.default_rng(seed + 6000)
    slots = [driver.record(None, cfg), EMPTY]
    active = 0
    ledger = {}
    commits = cuts = duplicates = lost_ack = 0
    attempts = 0
    programmed = WRITE
    while True:
        rec = slots[active]
        offset = position(rec)
        duplicates += accept(ledger, stream_id, rec)
        if pending(rec) and rng.random() < 0.18:
            lost_ack += 1
            active = driver.boot(*slots, cfg)
            require(active >= 0, "lost ack")
            duplicates += accept(ledger, stream_id, slots[active])
        if offset == len(x):
            break
        n = int(rng.integers(1, 16))
        out = driver.record(rec, cfg, x[offset : offset + n])
        target = 1 - active
        attempts += 1
        if rng.random() < 0.12:
            cuts += 1
            length = int(rng.integers(0, WRITE))
            programmed += length
            slots[target] = partial(out, length)
            require(driver.boot(*slots, cfg) == active, "cut")
            continue
        programmed += WRITE
        slots[target] = partial(out, WRITE)
        active = target
        commits += 1
    ref = predict(x, parameters(hardware(seed)), 1)
    require(list(ledger.values()) == ref and len(ref) == 512, "events")
    require(duplicates >= lost_ack > 0 and cuts > 0, "injection coverage")
    # A real reset loses volatile state. Boot a fresh machine and redeliver.
    cold = Driver(image)
    chosen = cold.boot(*slots, cfg)
    require(chosen == active and position(slots[chosen]) == len(x), "cold boot")
    duplicates += accept(ledger, stream_id, slots[chosen])
    return dict(
        stream=stream_id,
        damaged=damaged,
        events=len(ledger),
        commits=commits,
        cuts=cuts,
        lost_ack=lost_ack,
        retries=duplicates,
        bytes=programmed,
        attempts=attempts,
        ids=[v[0] for v in ledger.values()],
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("image", type=Path)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--replay", type=Path)
    args = p.parse_args()
    image = load(args.image)
    checks = audit(Driver(image))
    print(checks, flush=True)
    runs = [stream(image, seed, d) for seed in range(1301, 1306) for d in (False, True)]
    totals = {
        k: sum(r[k] for r in runs)
        for k in (
            "events",
            "commits",
            "cuts",
            "lost_ack",
            "retries",
            "bytes",
            "attempts",
        )
    }
    print(totals, flush=True)
    result = dict(checks=checks, totals=totals, runs=runs)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        (args.out / "run.json").write_text(json.dumps(result) + "\n")
        (args.out / "manifest.json").write_text(
            json.dumps(
                dict(
                    source=subprocess.check_output(
                        ["git", "rev-parse", "HEAD"], text=True
                    ).strip(),
                    text_bytes=len(image[1]),
                )
            )
            + "\n"
        )
    else:
        require(json.loads((args.replay / "run.json").read_text()) == result, "replay")


if __name__ == "__main__":
    main()
