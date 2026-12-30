"""PD79. Test current selection and the effect of a permuted sensor bus."""

from concurrent.futures import ProcessPoolExecutor
import json, struct, tempfile
from pathlib import Path
from unittest.mock import patch
from . import receipt_arm as device
from .profile_reader import Profile, check, main

READ = struct.Struct("<5i")


def transform(raw, mode):
    winner, *ticks = READ.unpack(raw)
    if mode == "rotate":
        return READ.pack(
            (winner + 1) % 4 if winner in range(4) else winner, ticks[-1], *ticks[:-1]
        )
    if mode == "missing":
        return READ.pack(-1, *ticks)
    return raw


def tagged(raw, mode):
    if mode == "upstream":
        raw = transform(raw, "rotate")
    w, *ticks = READ.unpack(raw)
    check(all(-1 <= t < 4095 for t in ticks))
    return transform(
        READ.pack(w, *[((i + 1) << 12) | (t & 4095) for i, t in enumerate(ticks)]), mode
    )


def wiring(mode, tags):
    class Wiring(device.DeviceOutput):
        def read(self, s, k, data):
            self.reads = getattr(self, "reads", 0) + 1
            fault = "rotate" if mode == "late" and self.reads > 128 else mode
            return super().read(
                s, k, tagged(data, fault) if tags else transform(data, fault)
            )

    return Wiring


def exercise(build, mode, audit=False, tags=False):
    Wiring = wiring(mode, tags)
    cold = mode == "cold"
    timing = json.loads(Path("reports/pd57-v1/timing.json").read_text())
    fw = device.layout(
        build / ("pd81.elf" if tags else "pd80.elf" if audit else "pd79.elf")
    )
    images = (device.load(build / "pd65-240.elf"), device.load(build / "pd74.elf"))
    with tempfile.TemporaryDirectory(dir="..") as tmp, patch.object(
        device, "Board", Profile
    ), patch.object(device, "DeviceOutput", Wiring):
        dest = Path(tmp)
        _, sources, base, truth = device.setup(build, dest)
        path = dest / "record.pi"
        target = dest / "repeat.pi"
        media = device.EMPTY if cold else base.checkpoint
        r, t, original = device.run_device(
            path,
            fw,
            images,
            media,
            sources,
            device.delays(timing, cold, 3, 2),
            0 if cold else 2,
        )
        with path.open("rb") as f:
            out = device.Replay(f, device.SESSION)
            r["grade"] = device.grade(out.rows, base, truth)
            r["published"] = len(out.rows)
            r["observations"] = len(out.raw)
            rows = [v for (s, k), v in out.rows.items() if s >= 2 and v[3] == 0]
            if audit:
                check(
                    all(
                        (v[7] and v[6] in range(4))
                        or (not v[7] and v[5] in range(4) and v[5] == v[6])
                        for v in rows
                    )
                )
                r["audited"] = sum(v[4] >= 0 for v in rows)
                r["unchecked"] = sum(v[4] == -1 and not v[7] for v in rows)
                r["disagreements"] = sum(v[4] >= 0 and v[4] != v[5] for v in rows)
            else:
                check(
                    all(
                        v[4] == -1
                        and v[7] == int(v[5] not in range(4))
                        and (v[7] or v[6] == v[5])
                        for v in rows
                    )
                )
            r["eligible"] = len(rows)
            r["winner_used"] = sum(v[7] == 0 for v in rows)
            r["class_changes"] = sum(
                v[6] != base.rows[k][6] for k, v in out.rows.items()
            )
            r["model_ok"] = original[0] == base.learner()
        if mode in ("cell", "cold"):
            again, _, new = device.repeat(path, target, fw, images, media)
            wait = device.delays(timing, cold, 3, 2)[1][-1]
            r["match"] = dict(
                file=target.read_bytes() == path.read_bytes(),
                model=new[0] == original[0],
                media=new[1] == original[1],
                net_finish=r["finish"] - wait == again["finish"],
            )
        r["rom"] = len(fw[0][0])
        r["static"] = fw[0][3]
        print(
            mode,
            r["all_cpu"],
            r["eligible"],
            r["winner_used"],
            r["class_changes"],
            len(r["grade"]["race_wrong"]),
            r.get("match"),
            flush=True,
        )
        return r, t


def study(build, audit=False, tags=False):
    result, times = {}, {}
    with ProcessPoolExecutor(3) as pool:
        jobs = {
            k: pool.submit(exercise, build, k, audit, tags)
            for k in (
                ("cell", "cold", "rotate", "missing", "late", "upstream")
                if tags
                else (
                    ("cell", "cold", "rotate", "missing", "late")
                    if audit
                    else ("cell", "cold", "rotate", "missing")
                )
            )
        }
        for k, j in jobs.items():
            result[k], times[k] = j.result()
    return result, times


if __name__ == "__main__":
    main(study)
