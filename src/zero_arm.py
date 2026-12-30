"""PD86. RC acquisition of the input-referred bias error on each decision."""

import numpy as np
from .band_arm import BIAS, SIGN, Output, Bands, BASE, uc, TICK, decode, study, main

MODES = ("cell", "step", "cold", "between", "late", "pulse", "before", "offset")
R = 1e4
CAP = 10e-12
ACQUIRE = 80
RESET = 16


def sample_error(current):
    return (current - 4e-6) * R * (-np.expm1(-ACQUIRE * TICK / (R * CAP)))


class Zero(Bands):
    auto_reject = 0
    droop = 0.0
    peak_error = 0.0

    def receive(self, x, cal):
        mode = self.mode_name
        late = self.conversions >= 128
        if not cal and mode == "before":
            x = np.roll(x, 1)
        wire = x + BIAS
        self.maximum_wire = max(self.maximum_wire, float(np.max(wire)))
        if (mode == "late" and late) or (
            mode == "pulse" and not cal and self.conversions % 2 == 0
        ):
            wire = np.roll(wire, 1)
        err = (
            0.01
            if (mode == "step" and late) or (mode == "between" and not cal)
            else 0.0
        )
        return decode(wire, err)

    def access(self, vm, op, addr, size, value, data):
        if op == uc.UC_MEM_WRITE and addr == BASE and value == 3:
            self.wait_for("zero", RESET + ACQUIRE)
            loss = -np.expm1(-(RESET + ACQUIRE) * TICK / self.net.tau)
            self.droop = max(self.droop, float(np.max(np.abs(self.net.held))) * loss)
            self.error_v = sample_error(self.receive(np.full(4, 4e-6), True))
            if self.mode_name == "offset":
                self.error_v += SIGN * 0.001
        return super().access(vm, op, addr, size, value, data)

    def route(self, x):
        self.outside += int(not np.all((x >= 1e-6) & (x <= 9e-6)))
        y = self.receive(x, False) - self.error_v / R
        self.conversions += 1
        if np.max(np.abs(self.error_v)) > R * 0.5e-6:
            self.auto_reject += 1
            y = np.zeros(4)
        else:
            self.peak_error = max(self.peak_error, float(np.max(np.abs(y - x))))
        self.refused += int(not np.all((y >= 1e-6) & (y <= 9e-6)))
        return y

    def measure(self):
        r = super().measure()
        r.update(
            auto_reject=self.auto_reject,
            peak_extra_droop_nv=round(self.droop * 1e9, 4),
            calibration_pc=round(self.conversions * ACQUIRE * TICK * 76e-6 * 1e12, 4),
            max_residual_na=round(self.peak_error * 1e9, 5),
        )
        return r


def run(build):
    return study(build, MODES, Zero, Output, "pd81.elf")


if __name__ == "__main__":
    main(run)
