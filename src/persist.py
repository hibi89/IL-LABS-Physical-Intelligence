"""Disk adapter for the emulated ARM station. No stored command tape."""

import argparse, hashlib, json, os, sqlite3, struct, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
from .journal import Controller, EMPTY, SIZE, load, events, check, save, RAM
from .change_test import trial, record
from .receiver import initialize

STREAMS = ("fit", "check", "pair", "single")
BEGIN, RESET, PROBE, FEED, LABEL, SOLVE, PROMOTE, DONE = range(8)


def material(root):
    root.mkdir()
    for name, seed in zip(STREAMS, (1701, 1702, 3201, 3202)):
        raw, y, measure = trial(
            seed, name == "single", "known" if seed < 2000 else "unknown"
        )
        _, _, log = record(raw, measure)
        (root / (name + ".q12")).write_bytes(np.asarray(raw, dtype="<i2").tobytes())
        (root / (name + ".probes")).write_bytes(log)
        if name in STREAMS[:2]:
            (root / (name + ".labels")).write_bytes(bytes(y))


def inputs(src, image):
    result = []
    h = hashlib.sha256()
    h.update(struct.pack("<I", image[0]) + image[1])
    for index, name in enumerate(STREAMS):

        def read(ext):
            b = (src / (name + ext)).read_bytes()
            h.update(struct.pack("<Q", len(b)) + b)
            return b

        raw = read(".q12")
        probe = read(".probes")
        labels = read(".labels") if index < 2 else b""
        if not raw or len(raw) % 2 or not probe or len(probe) % 264:
            raise ValueError("invalid input")
        if labels and (max(labels) > 3 or len(labels) * 96 != len(raw)):
            raise ValueError("invalid labels")
        if index < 2 and not labels:
            raise ValueError("missing labels")
        result.append((np.frombuffer(raw, dtype="<i2"), probe, labels))
    if np.array_equal(result[0][0], result[1][0]):
        raise ValueError("validation leakage")
    return result, h.hexdigest()


def read_slots(root):
    slots = []
    for i in range(2):
        p = root / f"{i}.rec"
        b = p.read_bytes() if p.exists() else b""
        if len(b) > SIZE:
            raise ValueError("bad slot")
        slots.append(b.ljust(SIZE, b"\xff"))
    return slots


def write_slot(d, root, pos, crash=0):
    slot, r = d.stage(pos, d.job)
    with (root / f"{slot}.rec").open("wb") as f:
        f.write(r[:173] if crash == 5 else r[:-4])
        f.flush()
        os.fsync(f.fileno())
        if crash in (5, 6):
            os._exit(70 + crash)
        f.write(r[-4:])
        f.flush()
        os.fsync(f.fileno())
    d.write(slot, r)


def job_number(identity):
    return int(identity[:8], 16) or 1


def start(db, root, image, identity, phase=0):
    initialize(db)
    db.execute(
        "CREATE TABLE IF NOT EXISTS receipt(id INTEGER PRIMARY KEY, identity TEXT, position INTEGER, total INTEGER)"
    )
    row = db.execute(
        "SELECT identity,position,total FROM receipt WHERE id=1"
    ).fetchone()
    slots = read_slots(root)
    d = Controller(image, slots)
    d.job = job_number(identity)
    if not row:
        if (
            slots != [EMPTY, EMPTY]
            or db.execute("SELECT count(*) FROM events").fetchone()[0]
        ):
            raise ValueError("no receipt")
        db.execute("INSERT INTO receipt VALUES(1,?,0,0)", (identity,))
        db.commit()
        row = (identity, 0, 0)
        if phase == 7:
            os._exit(77)
    if row[0] != identity:
        raise ValueError("source changed")
    if row[1] == row[2] == 0 and slots[1] == EMPTY:
        # Only repair the exact prefix of the canonical empty record.
        clean = Controller(image)
        clean.job = d.job
        _, blank = clean.stage(0, d.job)
        if slots[0] != blank:
            first = root / "0.rec"
            prefix = first.read_bytes() if first.exists() else b""
            if not blank.startswith(prefix):
                raise ValueError("invalid initial record")
            write_slot(clean, root, 0, 5 if phase == 8 else 0)
            d = clean
        if phase == 9:
            os._exit(79)
    _, pos = d.storage(2, job=d.job)
    if (
        pos > row[1]
        or row[2] != db.execute("SELECT count(*) FROM events").fetchone()[0]
    ):
        raise ValueError("receipt mismatch")
    return d, pos, row[1]


def advance(d, streams):
    stream, op, probe_no = struct.unpack("<BBH", d.read(28, 4))
    raw, probes, labels = streams[stream]
    at = d.state()[7]
    if op == BEGIN:
        d.op(4)
        op = RESET
    elif op == RESET:
        d.op(0)
        probe_no = 0
        op = PROBE
    elif op == PROBE:
        k = probe_no * 264
        if k + 264 > len(probes) or struct.unpack_from("<Q", probes, k)[0] != at:
            raise ValueError("probe order")
        d.op(2, np.frombuffer(probes, dtype="<i2", offset=k + 8, count=128))
        probe_no += 1
        op = FEED
    elif op == FEED:
        if at < len(raw):
            if d.op(1, raw[at : at + 64], valid=(0, 1)):
                op = PROBE
        else:
            d.op(3)
    elif op == LABEL:
        rows = events(d.read(0, 896))
        d.op(5, [labels[row[0] // 48] if not row[3] else -1 for row in rows])
        op = FEED
    elif op == SOLVE:
        d.op(6)
        stream = 1
        op = RESET
    elif op == PROMOTE:
        d.op(7)
        stream = 2
        op = RESET
    else:
        raise ValueError("unknown step")
    rows = events(d.read(0, 896))
    output = [(stream, r) for r in rows]
    if op == FEED:
        if rows and labels:
            op = LABEL
        elif d.state()[6]:
            check(probe_no * 264 == len(probes))
            if stream == 0:
                op = SOLVE
            elif stream == 1:
                op = PROMOTE
            elif stream == 2:
                stream = 3
                op = RESET
            else:
                op = DONE
    d.vm.mem_write(RAM + 28, struct.pack("<BBH", stream, op, probe_no))
    return output, stream, op


def flush(db, pos, batch, crash=False):
    db.execute("BEGIN IMMEDIATE")
    duplicates = 0
    for stream, row in batch:
        payload = json.dumps(row, separators=(",", ":"))
        key = (stream, row[0])
        previous = db.execute(
            "SELECT data FROM events WHERE stream=? AND start=?", key
        ).fetchone()
        if previous:
            if previous[0] != payload:
                raise ValueError("conflicting result")
            duplicates += 1
        else:
            db.execute("INSERT INTO events VALUES(?,?,?)", (*key, payload))
    db.execute(
        "UPDATE receipt SET position=max(position,?), total=(SELECT count(*) FROM events) WHERE id=1",
        (pos,),
    )
    if crash:
        os._exit(73)
    db.commit()
    return duplicates


def resume(image, src, root, phase=0, interval=64):
    if interval not in (64, 128, 256):
        raise ValueError("interval")
    streams, identity = inputs(src, image)
    root.mkdir(exist_ok=True)
    db = sqlite3.connect(root / "sink.db")
    try:
        d, pos, watermark = start(db, root, image, identity, phase)
        begin = pos
        batch = []
        duplicates = 0
        writes = 0
        stream, op = struct.unpack("<BB", d.read(28, 2))
        while op != DONE:
            prev = op
            output, stream, op = advance(d, streams)
            batch.extend(output)
            pos += 1
            stop = (phase == 1 and op == LABEL) or (
                phase == 2 and op == PROBE and d.state()[7] > 0
            )
            pending = (
                phase in (4, 5, 6) and stream == 2 and bool(batch) and pos > watermark
            )
            if (
                stop
                or pending
                or pos % 64 == 0
                or op in (DONE, SOLVE, PROMOTE)
                or prev in (SOLVE, PROMOTE)
                or pos == watermark
            ):
                duplicates += flush(db, pos, batch, phase == 3 and prev == PROMOTE)
                if pending and phase == 4:
                    os._exit(74)
                if phase == 10 and pos == 1920:
                    os._exit(80)
                if (
                    stop
                    or pending
                    or pos % interval == 0
                    or op in (DONE, SOLVE, PROMOTE)
                    or prev in (SOLVE, PROMOTE)
                    or pos == watermark
                ):
                    write_slot(d, root, pos, phase if pending else 0)
                    writes += 1
                batch = []
                if stop:
                    os._exit(70 + phase)
        total = db.execute("SELECT count(*) FROM events").fetchone()[0]
        return dict(
            start=begin,
            end=pos,
            events=total,
            writes=writes,
            duplicates=duplicates,
            model=hashlib.sha256(d.active()).hexdigest(),
        )
    finally:
        db.close()


def rows(root):
    db = sqlite3.connect(root / "sink.db")
    try:
        return db.execute(
            "SELECT stream,start,data FROM events ORDER BY stream,start"
        ).fetchall()
    finally:
        db.close()


def study(elf):
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        src = Path(tmp) / "source"
        a = Path(tmp) / "full"
        b = Path(tmp) / "recover"
        material(src)
        image = load(elf)
        base = resume(image, src, a)
        checkpoints = []
        job = job_number(inputs(src, image)[1])
        for phase in range(1, 7):
            child = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "src.persist",
                    str(elf),
                    "--child",
                    str(b),
                    "--source",
                    str(src),
                    "--interval",
                    "64",
                    "--phase",
                    str(phase),
                ],
                capture_output=True,
                timeout=180,
            )
            if child.returncode != 70 + phase:
                raise ValueError((phase, child.returncode, child.stderr))
            d = Controller(image, read_slots(b))
            _, pos = d.storage(2, job=job)
            checkpoints.append([phase, pos, len(rows(b))])
        recovered = resume(image, src, b)
        repeat = resume(image, src, b)
        check(
            repeat["writes"] == 0
            and base["end"] == recovered["end"]
            and base["model"] == recovered["model"]
        )
        check(rows(a) == rows(b))

        def latest(root):
            slots = read_slots(root)
            k, pos = Controller(image, slots).storage(2, job=job)
            check(pos == base["end"])
            return slots[k][12:-8]

        check(latest(a) == latest(b))
        for name in ["pair.q12", "check.probes", "fit.labels"]:
            path = src / name
            original = path.read_bytes()
            path.write_bytes(bytes([original[0] ^ 1]) + original[1:])
            try:
                resume(image, src, b)
            except ValueError as e:
                check(str(e) in ("source changed", "invalid labels"))
            else:
                raise ValueError("accepted modified input")
            path.write_bytes(original)
        return dict(
            base=base,
            recovered=recovered,
            repeat=repeat,
            checkpoints=checkpoints,
            changes_rejected=3,
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("elf", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    for name in ["out", "replay", "child", "demo"]:
        g.add_argument("--" + name, type=Path)
    p.add_argument("--source", type=Path)
    p.add_argument("--phase", type=int, choices=range(11), default=0)
    p.add_argument("--interval", type=int, choices=(64, 128, 256), default=128)
    a = p.parse_args()
    if a.child:
        if not a.source:
            raise ValueError("source")
        print(resume(load(a.elf), a.source, a.child, a.phase, a.interval))
    elif a.demo:
        a.demo.mkdir(parents=True, exist_ok=False)
        material(a.demo / "source")
        print(
            resume(
                load(a.elf), a.demo / "source", a.demo / "station", interval=a.interval
            )
        )
    else:
        report = study(a.elf)
        print(report)
        if a.out:
            save(a.out, report, dict(sqlite=sqlite3.sqlite_version))
        else:
            check(report == json.loads((a.replay / "run.json").read_text()))
