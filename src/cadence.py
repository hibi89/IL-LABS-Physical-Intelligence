"""PD-27 file bootstrap and checkpoint spacing under the same outage."""

from pathlib import Path
import sys, subprocess, struct, tempfile, json, argparse, sqlite3
from .persist import load, material, resume, read_slots, rows, inputs, job_number, start
from .journal import check, valid, SIZE, Controller, save


def crash(elf, root, src, phase, period):
    child = subprocess.run(
        [
            sys.executable,
            "-m",
            "src.persist",
            str(elf),
            "--child",
            str(root),
            "--source",
            str(src),
            "--phase",
            str(phase),
            "--interval",
            str(period),
        ],
        capture_output=True,
        timeout=180,
    )
    if child.returncode != (75 if phase == 8 else 70 + phase):
        raise ValueError((phase, child.returncode, child.stderr))


def state(image, root, job):
    records = read_slots(root)
    k, pos = Controller(image, records).storage(2, job=job)
    check(valid(records[k]))
    return pos, struct.unpack_from("<I", records[k], 8)[0], records[k][12:-8]


def verify_boot(image, elf, src, root, identity):
    job = job_number(identity)
    crash(elf, root, src, 7, 64)
    check(not (root / "0.rec").exists())
    crash(elf, root, src, 8, 64)
    p = root / "0.rec"
    prefix = p.read_bytes()
    check(len(prefix) == 173)
    p.write_bytes(b"!" + prefix[1:])
    db = sqlite3.connect(root / "sink.db")
    try:
        try:
            start(db, root, image, identity)
        except ValueError as exc:
            check(str(exc) == "invalid initial record")
        else:
            raise ValueError("accepted bad prefix")
    finally:
        db.close()
    p.write_bytes(prefix)
    crash(elf, root, src, 9, 64)
    check(state(image, root, job)[:2] == (0, 1))
    d = Controller(image, read_slots(root))
    d.storage(2, job=job + 1 if job < 0xFFFFFFFF else 1, allowed=(11,))


def study(elf):
    image = load(elf)
    report = []
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        src = Path(tmp) / "source"
        material(src)
        identity = inputs(src, image)[1]
        job = job_number(identity)
        for period in [64, 128, 256]:
            root = Path(tmp) / str(period)
            if period == 64:
                verify_boot(image, elf, src, root, identity)
            crash(elf, root, src, 10, period)
            last, seq, _ = state(image, root, job)
            run = resume(image, src, root, interval=period)
            pos, n, final = state(image, root, job)
            check(
                pos == run["end"] and n == seq + run["writes"] and last == run["start"]
            )
            if period == 64:
                ref = final
                expected = rows(root)
                cost = n * SIZE
            check(expected == rows(root) and final == ref)
            report.append(
                dict(
                    interval=period,
                    bytes=n * SIZE,
                    records=n,
                    replay=1920 - last,
                    duplicates=run["duplicates"],
                    events=run["events"],
                    candidate=n * SIZE <= 0.7 * cost and period <= 128,
                )
            )
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("elf", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = p.parse_args()
    result = study(a.elf)
    print(result)
    if a.out:
        save(a.out, result, dict(record_bytes=SIZE))
    else:
        check(result == json.loads((a.replay / "run.json").read_text()))
