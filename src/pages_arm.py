"""Memory-mapped two-sector record adapter on emulated ARM. PD-28."""

import argparse, struct, tempfile, json, sqlite3, zlib
from pathlib import Path
from .journal import ar, RAM, MEDIA, STOP, Device, load, check, save, SIZE
from .persist import material, inputs, job_number, advance, flush, DONE, SOLVE, PROMOTE
from .station_arm import Device as Reference
from .change_test import trial

SLOT = 8192
CTRL = 23300
CANARY = b"\x59" * 64


class Board(Device):
    ctrl = CTRL

    def __init__(self, image, memory=None):
        super().__init__(image)
        self.vm.mem_map(MEDIA, SLOT * 2)
        self.vm.mem_write(MEDIA, memory if memory is not None else b"\xff" * (SLOT * 2))
        self.vm.mem_write(RAM + 30300, CANARY)

    def media(self):
        return bytes(self.vm.mem_read(MEDIA, SLOT * 2))

    def request(self, action, job, cursor=0, stop=0, mode=0):
        vm = self.vm
        vm.mem_write(
            RAM + self.ctrl,
            struct.pack("<8I", action, job, cursor, 0, stop, mode, 0, 0),
        )
        vm.reg_write(ar.UC_ARM_REG_R0, RAM)
        vm.reg_write(ar.UC_ARM_REG_SP, RAM + 32768)
        vm.reg_write(ar.UC_ARM_REG_LR, STOP | 1)
        vm.emu_start(self.pc, STOP, count=15000000)
        check(vm.reg_read(ar.UC_ARM_REG_PC) == STOP and self.read(30300, 64) == CANARY)
        result = struct.unpack("<8I", self.read(self.ctrl, 32))
        vm.mem_write(RAM + self.ctrl, bytes(32))
        return vm.reg_read(ar.UC_ARM_REG_R0), result


def exact(d, slot, job, sequence, pos):
    state = d.read(0, CTRL)
    prefix = (
        struct.pack("<4I", 0x50492501, job, sequence, pos)
        + state[:4668]
        + state[4668 + 16386 :]
        + bytes(2)
    )
    expected = prefix + struct.pack("<II", zlib.crc32(prefix), 0x3C795AA5)
    check(d.media()[slot * SLOT + 232 : slot * SLOT + 232 + SIZE] == expected)


def sweep(d, job, old, old_pos, now):
    initial = d.media()
    current = d.read(0, CTRL)
    k, info = d.request(1, job, now)
    check(k in (0, 1) and info[-2:] == (31, SIZE))
    new = d.media()
    results = []
    for stop in range(1, 32):
        for mode in [1, 2, 3, 4]:
            d.vm.mem_write(MEDIA, initial)
            code, r = d.request(1, job, now, stop, mode)
            expected = (
                (22 if stop <= 2 else 24 if stop < 31 else 26)
                if mode == 4
                else (21 if stop <= 2 else 23 if stop < 31 else 25)
            )
            if code != expected:
                raise ValueError((stop, mode, code, expected))
            torn = d.media()
            pos = (1 - k) * SLOT
            check(torn[pos : pos + SLOT] == initial[pos : pos + SLOT])
            after = Board(d.image, torn)
            slot, boot = after.request(2, job)
            committed = stop == 31 and mode == 3
            check(
                slot == (k if committed else 1 - k)
                and boot[2] == (now if committed else old_pos)
            )
            if after.read(0, CTRL) != (current if committed else old):
                raise ValueError(("state", stop, mode))
            results.append([stop, mode, code, r[-1], boot[2]])
    d.vm.mem_write(MEDIA, new)
    return results


def study(image):
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        src = Path(tmp) / "input"
        material(src)
        streams, identity = inputs(src, image)
        job = job_number(identity)
        d = Board(image)
        check(d.request(2, job)[0] == 10)
        pristine = bytes(d.read(0, CTRL))
        check(pristine == bytes(CTRL))
        k, info = d.request(1, job)
        check(k == 0 and info[-2:] == (31, SIZE))
        exact(d, k, job, 1, 0)
        pos = 0
        op = 0
        batch = []
        db = sqlite3.connect(":memory:")
        from .receiver import initialize

        initialize(db)
        db.execute("CREATE TABLE receipt(position INTEGER,total INTEGER,id INTEGER)")
        db.execute("INSERT INTO receipt VALUES(0,0,1)")
        db.commit()
        old = pristine
        previous = 0
        records = [0]
        tests = []
        while op != DONE:
            prev = op
            output, stream, op = advance(d, streams)
            batch.extend(output)
            pos += 1
            if (
                pos % 64 == 0
                or op in (SOLVE, PROMOTE, DONE)
                or prev in (SOLVE, PROMOTE)
            ):
                flush(db, pos, batch)
                batch = []
            if (
                pos % 128 == 0
                or op in (SOLVE, PROMOTE, DONE)
                or prev in (SOLVE, PROMOTE)
            ):
                check(d.read(30300, 64) == CANARY)
                if pos == 256:
                    tests = sweep(d, job, old, previous, pos)
                else:
                    k, info = d.request(1, job, pos)
                    check(k == len(records) % 2 and info[-2:] == (31, SIZE))
                old = d.read(0, CTRL)
                exact(d, len(records) % 2, job, len(records) + 1, pos)
                previous = pos
                records.append(pos)
                d = Board(image, d.media())
                k, info = d.request(2, job)
                check(
                    k == (len(records) - 1) % 2
                    and info[2] == pos
                    and d.read(0, CTRL) == old
                )
        actual = db.execute(
            "SELECT stream,start,data FROM events ORDER BY stream,start"
        ).fetchall()
        db.close()
        expected = []
        ref = Reference(image)
        ref.vm.mem_map(MEDIA, SLOT * 2)
        ref.op(4)
        for s, (name, seed) in enumerate(
            zip(["fit", "check", "pair", "single"], [1701, 1702, 3201, 3202])
        ):
            raw, y, measure = trial(seed, s == 3, "known" if s < 2 else "unknown")
            result = ref.stream_raw(raw, measure, y if s < 2 else None)[0]
            for r in result:
                values = [
                    r["start"],
                    r["end"],
                    r["at"],
                    r["reason"],
                    r["pair"],
                    r["race"],
                    r["final"],
                    int(r["cpu"]),
                    *r["ticks"],
                ]
                expected.append(
                    (s, r["start"], json.dumps(values, separators=(",", ":")))
                )
            if s == 0:
                ref.op(6)
            if s == 1:
                ref.op(7)
        check(actual == expected and ref.active() == d.active())
        return dict(
            cursors=records,
            events=len(actual),
            slots=SLOT * 2,
            written=SIZE * len(records),
            erased=SLOT * len(records),
            static_bytes=info[3],
            tests=tests,
            rows=actual,
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("elf", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    p.add_argument("--compact", action="store_true")
    a = p.parse_args()
    image = load(a.elf)
    result = study(image)
    if a.compact:
        previous = json.loads(Path("reports/pd28-v1/run.json").read_text())
        check(result["static_bytes"] <= 24576)
        check(
            dict(previous, static_bytes=result["static_bytes"])
            == json.loads(json.dumps(result))
        )
    print(
        len(result["tests"]),
        len(result["cursors"]),
        result["events"],
        result["static_bytes"],
    )
    if a.out:
        save(a.out, result, dict(text_bytes=len(image[1])))
    else:
        check(
            json.loads(json.dumps(result))
            == json.loads((a.replay / "run.json").read_text())
        )
