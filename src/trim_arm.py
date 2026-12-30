"""PD85. Firmware reads an RC reference and programs per-lane nanoamp trim."""

import struct
import numpy as np
from .band_arm import (
    BIAS,
    Bands,
    Output,
    decode,
    study,
    main,
    check,
    BASE,
    uc,
    TICK,
    observe,
)

MODES = ("cell", "drift", "cold", "step", "swap", "late", "pulse", "before")
FOUR = struct.Struct("<4i")


class Trim(Bands):
    def __init__(self, *args):
        super().__init__(*args)
        self.calibration_log = []
        self.cal_charge = 0.0
        self.trim = None

    def receive(self, x, cal=False):
        mode = self.mode_name
        if mode == "before" and not cal:
            x = np.roll(x, 1)
        wire = x + BIAS
        self.maximum_wire = max(self.maximum_wire, float(np.max(wire)))
        late = self.conversions > 128
        if (
            mode == "swap"
            or (mode == "late" and late)
            or (mode == "pulse" and not cal and self.conversions % 2)
        ):
            wire = np.roll(wire, 1)
        err = 0.01 if mode == "drift" or (mode == "step" and late) else 0.0
        return decode(wire, err)

    def route(self, x):
        self.conversions += 1
        self.outside += int(not np.all((x >= 1e-6) & (x <= 9e-6)))
        y = self.receive(x)
        if self.trim is None:
            y = np.zeros(4)
        else:
            y = y + self.trim
        self.refused += int(not np.all((y >= 1e-6) & (y <= 9e-6)))
        return y

    def access(self, vm, op, addr, size, value, data):
        if op != uc.UC_MEM_WRITE or addr != BASE or value not in (5, 6):
            return super().access(vm, op, addr, size, value, data)
        check(size == 4)
        self.count["writes"] += 1
        self.wait_for("bus", 2)
        if value == 5:
            self.trim = None
            x = np.full(4, 4e-6)
            _, ticks = observe(self.receive(x, True))
            duration = max(ticks) if min(ticks) >= 0 else 1786
            self.wait_for("calibration", 16 + duration)
            self.cal_charge += float((x + BIAS).sum()) * duration * TICK
            vm.mem_write(BASE + 12, FOUR.pack(*ticks))
            self.calibration_log.append(dict(at=self.conversions, ticks=ticks))
        else:
            corr = list(FOUR.unpack(vm.mem_read(BASE + 12, 16)))
            self.wait_for("calibration", 16)
            self.calibration_log[-1]["trim_na"] = corr
            if all(-511 <= i <= 511 for i in corr):
                self.trim = np.array(corr) * 1e-9

    def measure(self):
        r = super().measure()
        check(len(self.calibration_log) == r["transfers"]["load"])
        r.update(
            calibration=self.calibration_log, calibration_pc=round(self.cal_charge * 1e12, 4)
        )
        return r


def run(build):
    return study(build, MODES, Trim, Output, "pd85.elf")


if __name__ == "__main__":
    main(run)
