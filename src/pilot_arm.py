"""PD83. A measured lane reference before every held-current conversion."""

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest.mock import patch
import json, tempfile
import numpy as np

from .capacitor import observe, TICK
from .charge_arm import BASE, uc
from .race_first import READ, device, transform
from .profile_reader import Profile, check, main

REF = np.array([3.0, 4.0, 5.5, 8.0]) * 1e-6
MODES = ("cell", "cold", "swap", "late", "pulse", "digital", "kick")


def packet(raw, reference):
    winner, *times = READ.unpack(raw)
    check(all(-1 <= t < 4095 for t in times))
    words = [
        (i << 22) | ((p if 0 <= p < 1023 else 1023) << 12) | (t & 4095)
        for i, (p, t) in enumerate(zip(reference, times, strict=True))
    ]
    return READ.pack(winner, *words)


class Output(device.DeviceOutput):
    def read(self, s, k, data):
        raw = packet(data, self.device.pilot)
        if self.device.mode_name == "digital":
            raw = transform(raw, "rotate")
        return super().read(s, k, raw)


class Pilot(Profile):
    mode_name = "cell"
    count_ref = 0
    charge = 0.0
    droop = 0.0

    def reference(self, swap):
        currents = np.roll(REF, 1) if swap else REF
        _, self.pilot = observe(currents)
        duration = max(self.pilot) if min(self.pilot) >= 0 else 1786
        self.wait_for("pilot", 16 + duration)
        self.charge += float(currents.sum()) * duration * TICK
        loss = -np.expm1(-(duration + 16) * TICK / self.net.tau)
        self.droop = max(self.droop, float(np.max(np.abs(self.net.held))) * loss)
        if self.mode_name == "kick":
            self.net.held += 1e-4

    def access(self, vm, op, addr, size, value, data):
        if op != uc.UC_MEM_WRITE or addr != BASE or value != 3:
            return super().access(vm, op, addr, size, value, data)
        self.count_ref += 1
        mode = self.mode_name
        swap = mode == "swap" or (mode == "late" and self.count_ref > 128)
        self.reference(swap)
        original = self.weights
        if swap or mode == "pulse":
            self.weights = np.roll(original, 1, axis=1)
        try:
            return super().access(vm, op, addr, size, value, data)
        finally:
            self.weights = original

    def measure(self):
        r = super().measure()
        r.update(
            references=self.count_ref,
            reference_pc=round(self.charge * 1e12, 4),
            peak_extra_droop_nv=round(self.droop * 1e9, 4),
        )
        return r


def exercise(build, mode, board=Pilot, output=Output, rom="pd83.elf"):
    class Circuit(board):
        mode_name = mode

    cold = mode == "cold"
    timing = json.loads(Path("reports/pd57-v1/timing.json").read_text())
    fw = device.layout(build / rom)
    images = (device.load(build / "pd65-240.elf"), device.load(build / "pd74.elf"))
    plan = device.delays(timing, cold, 3, 2)
    with tempfile.TemporaryDirectory(dir="..") as tmp, patch.object(
        device, "Board", Circuit
    ), patch.object(device, "DeviceOutput", output):
        dest = Path(tmp)
        _, sources, base, truth = device.setup(build, dest)
        path, target = dest / "a.pi", dest / "b.pi"
        media = device.EMPTY if cold else base.checkpoint
        r, t, initial = device.run_device(
            path, fw, images, media, sources, plan, 0 if cold else 2
        )
        with path.open("rb") as f:
            session = device.Replay(f, device.SESSION)
        r["grade"] = device.grade(session.rows, base, truth)
        r["published"] = len(session.rows)
        r["observations"] = len(session.raw)
        rows = [v for (s, _), v in session.rows.items() if s >= 2 and v[3] == 0]
        check(
            all(
                v[4] == -1
                and v[7] == int(v[5] not in range(4))
                and (v[7] or v[6] == v[5])
                for v in rows
            )
        )
        r["winner_used"] = sum(v[7] == 0 for v in rows)
        r["eligible"] = len(rows)
        r["class_changes"] = sum(
            v[6] != base.rows[k][6] for k, v in session.rows.items()
        )
        again, rt, final = device.repeat(path, target, fw, images, media)
        r["match"] = dict(
            file=path.read_bytes() == target.read_bytes(),
            model=initial[0] == base.learner() == final[0],
            media=initial[1] == final[1],
            net_finish=again["finish"] == r["finish"] - plan[1][-1],
        )
        r["rom"], r["static"] = len(fw[0][0]), fw[0][3]
        r["accepted"] = (
            all(r["match"].values())
            and not r["grade"]["mismatch"]
            and (mode not in ("cell", "cold") or r["winner_used"] >= 491)
        )
        print(
            mode,
            r["accepted"],
            r["class_changes"],
            r["winner_used"],
            r["all_cpu"],
            r["finish"],
            r["match"],
            flush=True,
        )
        return r, dict(record=t, repeat=rt)


def study(build, modes=MODES, *args):
    result, times = {}, {}
    with ProcessPoolExecutor(3) as pool:
        jobs = {m: pool.submit(exercise, build, m, *args) for m in modes}
        for m, job in jobs.items():
            result[m], times[m] = job.result()
    return result, times


if __name__ == "__main__":
    main(study)
