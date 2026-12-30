"""PD-09 process interruption test. Only writes inside a new private directory."""

import os, sys, sqlite3, json, subprocess, tempfile, argparse, struct
from pathlib import Path
from .recover import config, pending, event, position, require, load
from .compact import BLANK, UNUSED, Compact
from .fixed import make, predict, parameters, hardware
from .receiver import initialize, deliver
import numpy as np


def save(path, payload):
    with path.open("wb") as f:
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())


def restore(d, root, cfg):
    banks = [(root / "bank").read_bytes(), UNUSED]
    slots = [(root / str(i)).read_bytes() for i in (0, 1)]
    require(len(banks[0]) == 416 and all(len(s) == 228 for s in slots), "wrong size")
    active, rec = d.restore(slots, banks, cfg)
    return active, rec, banks[0]


def child(image, root, phase):
    d = Compact(load(image))
    cfg = (root / "config").read_bytes()
    require(len(cfg) == 416, "model")
    stream = struct.unpack_from("<I", cfg)[0]
    active, rec, bank = restore(d, root, cfg)
    samples = (root / "input").read_bytes()
    require(samples == (root / "frozen").read_bytes(), "source changed")
    x = np.frombuffer(samples, dtype="<i2")
    db = sqlite3.connect(root / "sink.db")
    initialize(db)
    repeated = 0
    while True:
        if pending(rec):
            fresh = deliver(db, stream, event(rec))
            repeated += int(not fresh)
            if phase == 4 and fresh:
                os._exit(74)
            db.commit()
            if phase == 3:
                os._exit(73)
        offset = position(rec)
        if offset == len(x):
            break
        out = d.record(rec, cfg, x[offset : offset + 15])
        compact = d.pack(out, bank)
        active = 1 - active
        if phase == 1:
            save(root / str(active), compact[:97] + BLANK[97:])
            os._exit(71)
        save(root / str(active), compact)
        if phase == 2 and pending(out):
            os._exit(72)
        rec = out
    db.close()
    print(repeated)


def study(image, seed, damage):
    x = make(seed, damage)[0][: 16 * 48]
    d = Compact(load(image))
    cfg = config(seed)
    bank = d.bank(cfg)
    ref = predict(x, parameters(hardware(seed)), 1)
    with tempfile.TemporaryDirectory(dir=image.resolve().parent) as temp:
        root = Path(temp)
        for name, data in [
            ("bank", bank),
            ("config", cfg),
            ("0", d.pack(d.record(None, cfg), bank)),
            ("1", BLANK),
            ("input", x.tobytes()),
            ("frozen", x.tobytes()),
        ]:
            save(root / name, data)
        counts = []
        repeats = []

        def execute(phase):
            return subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "src.power",
                    str(image),
                    "--child",
                    str(root),
                    "--phase",
                    str(phase),
                ],
                text=True,
                capture_output=True,
                timeout=90,
            )

        for phase in [1, 2, 3, 4, 0, 0]:
            run = execute(phase)
            require(
                run.returncode == (70 + phase if phase else 0),
                (phase, run.returncode, run.stderr),
            )
            if not phase:
                repeats.append(int(run.stdout.strip()))
            db = sqlite3.connect(root / "sink.db")
            rows = [
                json.loads(row[0])
                for row in db.execute(
                    "SELECT data FROM events WHERE stream=? ORDER BY start", (seed,)
                )
            ]
            db.close()
            counts.append(len(rows))
            require(rows == ref[: len(rows)], "incorrect output")
        require(counts == [0, 0, 1, 1, 16, 16], "atomicity")
        for name, bad, expected in [
            ("input", b"", "source changed"),
            ("config", config(seed, 2), "no usable record"),
            ("bank", bank[:-1], "wrong size"),
        ]:
            path = root / name
            old = path.read_bytes()
            save(path, bad)
            run = execute(0)
            require(run.returncode != 0 and expected in run.stderr, run.stderr)
            save(path, old)
        return dict(
            seed=seed,
            damaged=damage,
            counts=counts,
            duplicates_after_restart=repeats,
            events=rows,
            negative_tests=3,
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("image", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--child", type=Path)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    p.add_argument("--phase", type=int, default=0)
    a = p.parse_args()
    if a.child:
        child(a.image, a.child, a.phase)
    else:
        rows = [study(a.image, 1401, False), study(a.image, 1402, True)]
        if a.out:
            a.out.mkdir(parents=True, exist_ok=False)
            (a.out / "run.json").write_text(json.dumps(rows) + "\n")
            (a.out / "manifest.json").write_text(
                json.dumps(
                    dict(
                        source=subprocess.check_output(
                            ["git", "rev-parse", "HEAD"], text=True
                        ).strip(),
                        sqlite=sqlite3.sqlite_version,
                    )
                )
                + "\n"
            )
        else:
            require(rows == json.loads((a.replay / "run.json").read_text()), "replay")
        print([r["counts"] for r in rows])
