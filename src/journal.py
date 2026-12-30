"""PD-25. Cold boots from two mapped records, no restored SRAM image."""

import argparse, json, struct, sqlite3, tempfile, zlib
from pathlib import Path
import numpy as np
from .station_arm import Device, RAM, ar, STOP, load, trial, check, save
from .receiver import initialize, deliver

MEDIA = 0x60000000
REQ = RAM + 0x6000
SIZE = 6940
EMPTY = b"\xff" * SIZE
JOB = 25001


class Controller(Device):
    def __init__(self, image, slots=(EMPTY, EMPTY)):
        super().__init__(image)
        self.vm.mem_map(MEDIA, 24576)
        for i, r in enumerate(slots):
            self.write(i, r)

    def write(self, i, data):
        self.vm.mem_write(MEDIA + i * 8192, data)

    def storage(self, action, cursor=0, job=JOB, allowed=(0, 1)):
        vm = self.vm
        vm.mem_write(REQ, struct.pack("<4I", action, job, cursor, 0))
        vm.reg_write(ar.UC_ARM_REG_R0, RAM)
        vm.reg_write(ar.UC_ARM_REG_SP, RAM + 32768)
        vm.reg_write(ar.UC_ARM_REG_LR, STOP | 1)
        vm.emu_start(self.pc, STOP, count=15000000)
        code = vm.reg_read(ar.UC_ARM_REG_R0)
        if code not in allowed or vm.reg_read(ar.UC_ARM_REG_PC) != STOP:
            raise ValueError((action, code, cursor))
        _, _, offset, size = struct.unpack("<4I", vm.mem_read(REQ, 16))
        check(size == SIZE)
        vm.mem_write(REQ, bytes(16))
        return code, offset

    def stage(self, cursor, job=JOB):
        k, _ = self.storage(1, cursor, job)
        record = bytes(self.vm.mem_read(MEDIA + 16384, SIZE))
        check(valid(record) and struct.unpack_from("<I", record, 12)[0] == cursor)
        return k, record


def valid(r):
    magic, job, seq, _ = struct.unpack_from("<4I", r)
    crc, commit = struct.unpack_from("<2I", r, SIZE - 8)
    return (
        magic == 0x50492501
        and job != 0
        and seq != 0
        and commit == 0x3C795AA5
        and crc == zlib.crc32(r[:-8])
    )


def torn(r, n):
    return r[:n] + EMPTY[n:]


def sweep(image, prev, record):
    for n in range(SIZE + 1):
        check(valid(torn(record, n)) == (n == SIZE))
    data = bytearray(record)
    for i in range(SIZE * 8):
        data[i // 8] ^= 1 << (i % 8)
        check(not valid(data))
        data[i // 8] ^= 1 << (i % 8)
    d = Controller(image, (prev, EMPTY))
    for cut in [0, 1, 15, 16, 895, 896, 3772, 5000, SIZE - 8, SIZE - 4, SIZE - 1, SIZE]:
        d.write(1, torn(record, cut))
        slot, at = d.storage(2)
        check(slot == int(cut == SIZE))
        check(at == struct.unpack_from("<I", record if slot else prev, 12)[0])
    for i in [0, 15, 900, 3448, SIZE - 8, SIZE - 1]:
        b = bytearray(record)
        b[i] ^= 8
        d.write(1, bytes(b))
        check(d.storage(2)[0] == 0)
    d.write(1, record)
    d.storage(2, job=JOB + 1, allowed=(11,))
    d.storage(1, cursor=0, allowed=(14,))
    conflict = bytearray(record)
    conflict[12] ^= 1
    struct.pack_into("<I", conflict, SIZE - 8, zlib.crc32(conflict[:-8]))
    d.write(0, bytes(conflict))
    d.storage(2, allowed=(12,))
    d.write(0, EMPTY)
    d.write(1, EMPTY)
    d.storage(2, allowed=(10,))
    d.storage(1, cursor=1, allowed=(15,))


class Trace(Device):
    def __init__(self, image):
        super().__init__(image)
        self.actions = []
        self.expected = []
        self.stream = 0

    def op(self, op, values=(), n=None, valid=(0,), offset=None):
        if op == 0:
            self.stream += 1
        if offset is None:
            offset = self.state()[7]
        code = super().op(op, values, n, valid, offset)
        self.actions.append((self.stream, op, np.array(values, dtype="<i2"), n, offset))
        self.expected.append((code, self.read(0, 896)))
        return code


def record_trace(image):
    d = Trace(image)

    def stream(seed, kind="known", single=False, training=True):
        raw, y, measure = trial(seed, single, kind)
        d.stream_raw(raw, measure, y if training else None)

    d.op(4)
    stream(1701)
    d.op(6)
    stream(1702)
    d.op(7)
    first = d.active()
    d.op(4, n=1)
    stream(1703)
    d.op(6)
    stream(1702)
    d.op(7)
    check(d.active() != first)
    d.op(8)
    check(d.active() == first)
    stream(3101, training=False)
    stream(3102, "unknown", training=False)
    stream(3103, "unknown", True, False)
    return d


def events(payload):
    count = struct.unpack_from("<I", payload, 8)[0]
    return [
        list(struct.unpack_from("<3I9i", payload, 416 + 112 * j)) for j in range(count)
    ]


def study(image, interval=64):
    ref = record_trace(image)
    actions = ref.actions
    expected = ref.expected
    slots = [EMPTY, EMPTY]
    d = Controller(image)
    slot, r = d.stage(0)
    slots[slot] = r
    d.write(slot, r)
    rng = np.random.default_rng(2501)
    forced = {}
    for j, ((stream, op, *_), (code, payload)) in enumerate(zip(actions, expected), 1):
        if stream == 1 and events(payload):
            forced.setdefault("label", j)
        if stream == 1 and code == 1:
            forced.setdefault("request", j)
        if op == 7:
            forced.setdefault("promote", j)
        if stream == 5 and events(payload):
            forced.setdefault("output", j)
        if op == 8:
            forced.setdefault("rollback", j)
        if stream == 3 and op == 5:
            forced.setdefault("update", j)
        if stream == 2 and op == 5:
            forced.setdefault("validation", j)
    check(len(forced) == 7)
    points = set(forced.values())
    schedule = (
        set(range(interval, len(actions) + 1, interval)) | points | {len(actions)}
    )
    tested = set()
    written = SIZE
    resets = cuts = duplicates = lost = replayed = 0
    dropped = set()
    idx = 0
    last = 0
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        path = Path(tmp) / "events.db"
        db = sqlite3.connect(path)
        initialize(db)
        while idx < len(actions):
            stream, op, values, n, offset = actions[idx]
            code = d.op(op, values, n, valid=(0, 1), offset=offset)
            payload = d.read(0, 896)
            if (code, payload) != expected[idx]:
                raise ValueError(("replay mismatch", idx, op))
            idx += 1
            rows = events(payload)
            for row in rows:
                duplicates += int(not deliver(db, stream, row))
                db.commit()
            reboot = False
            if (
                rows
                and idx not in dropped
                and (idx == forced["output"] or idx % 307 == 0)
            ):
                dropped.add(idx)
                lost += 1
                reboot = True
            elif idx in schedule:
                k, r = d.stage(idx)
                if idx in points and idx not in tested:
                    sweep(image, slots[1 - k], r)
                if idx not in tested and (idx in points or idx % (interval * 5) == 0):
                    tested.add(idx)
                    cut = int(rng.integers(1, SIZE))
                    slots[k] = torn(r, cut)
                    cuts += 1
                    written += cut
                    reboot = True
                else:
                    slots[k] = r
                    d.write(k, r)
                    last = idx
                    written += SIZE
                    reboot = idx in points or idx == len(actions)
            if reboot:
                resets += 1
                db.close()
                db = sqlite3.connect(path)
                initialize(db)
                d = Controller(image, slots)
                check(d.read(0, 23300) == bytes(23300))
                _, pos = d.storage(2)
                check(pos == last)
                replayed += idx - pos
                idx = pos
        actual = [
            (s, json.loads(data))
            for s, data in db.execute(
                "SELECT stream,data FROM events ORDER BY stream,start"
            )
        ]
        db.close()
        exp = [
            (a[0], row)
            for a, (_, payload) in zip(actions, expected)
            for row in events(payload)
        ]
        check(actual == exp)
    check(d.read(0, 23044) == ref.read(0, 23044))
    return dict(
        interval=interval,
        commands=len(actions),
        events=len(actual),
        inference=sum(s >= 5 for s, _ in actual),
        cold_boots=resets,
        torn=cuts,
        lost=lost,
        duplicates=duplicates,
        replayed=replayed,
        checkpoints=len(schedule) + 1,
        logical_bytes=written,
        points=forced,
        cuts_per_point=SIZE + 1,
        bits_per_point=8 * SIZE,
        record_size=SIZE,
        version=d.state()[1],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("image", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = p.parse_args()
    image = load(a.image)
    report = study(image)
    print(report)
    if a.out:
        save(a.out, report, dict(text_bytes=len(image[1])))
    else:
        check(report == json.loads((a.replay / "run.json").read_text()))
