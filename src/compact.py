"""PD-08. Keep model bytes separately and run identical interruption traces."""

import argparse, json, struct, zlib, subprocess
from pathlib import Path
import numpy as np
from .recover import (
    Driver,
    EMPTY,
    WRITE,
    SIZE,
    position,
    pending,
    flip,
    require,
    load,
    RAM,
    config,
    make,
    predict,
    parameters,
    hardware,
    accept,
)

BLANK = b"\xff" * 228
UNUSED = b"\xff" * 416


class Compact(Driver):
    def op(self, code, payload=b"", record=EMPTY, cfg=UNUSED):
        return self.call(
            record
            + 2 * EMPTY
            + cfg
            + struct.pack("<QIII", 0, 0, 0, code)
            + bytes(32)
            + payload
        )

    def fetch(self, offset, size):
        return bytes(self.vm.mem_read(RAM + offset, size))

    def bank(self, cfg):
        require(self.op(4, cfg=cfg) == 0, "make bank")
        bank = self.fetch(2364, 416)
        require(
            bank[:408] == cfg[4:12] + cfg[16:]
            and zlib.crc32(bank[:408]) == struct.unpack_from("<I", bank, 408)[0],
            "bank layout",
        )
        return bank

    def pack(self, r, b):
        require(self.op(7, b, record=r) == 0, "shorten")
        s = self.fetch(3196, 228)
        require(s == r[:24] + r[424:WRITE], "compact bytes")
        return s

    def expand(self, s, banks):
        rc = self.op(5, b"".join(banks) + s)
        if rc == -1:
            return EMPTY
        require(rc == 0, ("bad bank or record", rc))
        return self.fetch(2 * SIZE, SIZE)

    def restore(self, slots, banks, cfg):
        records = [self.expand(s, banks) for s in slots]
        active = self.boot(*records, cfg)
        require(active >= 0, "no usable record")
        return active, records[active]

    def reclaim(self, bank, slots):
        return self.op(6, bank + UNUSED + b"".join(slots))


def cut(data, n):
    return data[:n] + b"\xff" * (len(data) - n)


def audit(d):
    c1, c2 = config(1301), config(1301, 2)
    a, b = d.bank(c1), d.bank(c2)
    old = d.record(None, c1)
    new = d.record(old, c2)
    x, y = d.pack(old, a), d.pack(new, b)
    for n in range(417):
        banks = [a, cut(b, n)]
        require(d.restore([x, BLANK], banks, c1) == (0, old), "prior bank")
        if n < 416:
            require(d.op(5, a + banks[1] + y) == -3, "partial model")
    for n in range(229):
        slots = [x, cut(y, n)]
        expected = (0, old) if n < 228 else (1, new)
        require(d.restore(slots, [a, b], c1 if n < 228 else c2) == expected, "torn")
    for bit in range(416 * 8):
        require(d.op(5, a + flip(b, bit) + y) < 0, "bank corruption")
    for bit in range(228 * 8):
        require(d.op(5, a + b + flip(y, bit)) < 0, "state corruption")
    require(d.op(5, b + b + y) == -2, "ambiguous bank")
    require(d.op(5, a + UNUSED + y) == -3, "missing model")
    require(d.op(7, b, record=old) == -3, "wrong bank")
    require(d.reclaim(a, [x, y]) == d.reclaim(b, [x, y]) == -5, "still referenced")
    require(d.reclaim(a, [BLANK, y]) == 0, "unreferenced")
    require(d.boot(old, new, c1) == -3, "old revision")
    return dict(model_cuts=417, record_cuts=229, single_bit_checks=(416 + 228) * 8)


def run(image, seed, damaged):
    d = Compact(image)
    stream_id = 2 * seed + int(damaged)
    cfg = struct.pack("<I", stream_id) + config(seed)[4:]
    banks = [d.bank(cfg), UNUSED]
    x = make(seed, damaged)[0]
    rng = np.random.default_rng(seed + 6000)
    rec = d.record(None, cfg)
    slots = [d.pack(rec, banks[0]), BLANK]
    active = 0
    ledger = {}
    written = 416 + 228
    cuts = lost = duplicates = commits = 0
    while True:
        offset = position(rec)
        duplicates += accept(ledger, stream_id, rec)
        if pending(rec) and rng.random() < 0.18:
            lost += 1
            active, rec = d.restore(slots, banks, cfg)
            duplicates += accept(ledger, stream_id, rec)
        if offset == len(x):
            break
        n = int(rng.integers(1, 16))
        updated = d.record(rec, cfg, x[offset : offset + n])
        wire = d.pack(updated, banks[0])
        if rng.random() < 0.12:
            cuts += 1
            size = int(rng.integers(0, WRITE)) * 228 // WRITE
            slots[1 - active] = cut(wire, size)
            written += size
            active, restored = d.restore(slots, banks, cfg)
            require(rec == restored, "restore")
            rec = restored
        else:
            commits += 1
            active = 1 - active
            slots[active] = wire
            written += len(wire)
            rec = updated
    _, cold = Compact(image).restore(slots, banks, cfg)
    require(cold == rec, "cold boot")
    duplicates += accept(ledger, stream_id, cold)
    ref = predict(x, parameters(hardware(seed)), 1)
    require(list(ledger.values()) == ref and len(ref) == 512, "output")
    return dict(
        stream=stream_id,
        events=len(ref),
        cuts=cuts,
        lost_ack=lost,
        retries=duplicates,
        commits=commits,
        bytes=written,
        ids=[r[0] for r in ref],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("image", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = p.parse_args()
    image = load(a.image)
    checks = audit(Compact(image))
    print(checks, flush=True)
    prior = json.loads(Path("reports/pd07-v1/run.json").read_text())
    runs = []
    for seed in range(1301, 1306):
        for damaged in [False, True]:
            r = run(image, seed, damaged)
            base = prior["runs"][len(runs)]
            require(all(r[k] == base[k] for k in r if k != "bytes"), "trace")
            runs.append(r)
        print(seed, flush=True)
    written = sum(r["bytes"] for r in runs)
    result = dict(
        checks=checks,
        runs=runs,
        bytes=written,
        baseline=prior["totals"]["bytes"],
        halved=written * 2 <= prior["totals"]["bytes"],
    )
    print(written, result["halved"])
    if a.out:
        a.out.mkdir(parents=True, exist_ok=False)
        (a.out / "run.json").write_text(json.dumps(result) + "\n")
        (a.out / "manifest.json").write_text(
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
        require(result == json.loads((a.replay / "run.json").read_text()), "replay")
