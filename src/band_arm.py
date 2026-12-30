"""PD84. Shift each analog lane into a disjoint current band before routing."""

from itertools import permutations, product
import numpy as np
from .pilot_arm import Profile, BASE, uc, TICK, study, check, main
from .race_first import device, tagged
from .capacitor import observe

BIAS = np.arange(4) * 10e-6
SIGN = np.array([1.0, -1.0, 1.0, -1.0])
MODES = ("cell", "cold", "swap", "late", "pulse", "before", "mild", "drift")


def decode(wire, err):
    return wire - BIAS * (1 + err * SIGN)


def corners():
    count = 0
    for v in product((1e-6, 9e-6), repeat=4):
        wire = np.array(v) + BIAS
        for perm in permutations(range(4)):
            if perm == tuple(range(4)):
                continue
            for e in (0.0, 0.001, 0.01):
                x = decode(wire[list(perm)], e)
                check(observe(x) == (-1, [-1] * 4))
                count += 1
    return count


class Output(device.DeviceOutput):
    def read(self, s, k, data):
        return super().read(s, k, tagged(data, "normal"))


class Bands(Profile):
    mode_name = "cell"
    conversions = outside = refused = 0
    maximum_wire = 0.0

    def route(self, x):
        self.conversions += 1
        mode = self.mode_name
        self.outside += int(not np.all((x >= 1e-6) & (x <= 9e-6)))
        if mode == "before":
            x = np.roll(x, 1)
        wire = x + BIAS
        self.maximum_wire = max(self.maximum_wire, float(np.max(wire)))
        if (
            mode == "swap"
            or (mode == "late" and self.conversions > 128)
            or (mode == "pulse" and self.conversions % 2)
        ):
            wire = np.roll(wire, 1)
        y = decode(wire, {"mild": 0.001, "drift": 0.01}.get(mode, 0.0))
        self.refused += int(not np.all((y >= 1e-6) & (y <= 9e-6)))
        return y

    def access(self, vm, op, addr, size, value, data):
        if op != uc.UC_MEM_WRITE or addr != BASE or value != 3:
            return super().access(vm, op, addr, size, value, data)
        original = self.net.currents
        self.net.currents = lambda w: self.route(original(w))
        try:
            return super().access(vm, op, addr, size, value, data)
        finally:
            del self.net.currents

    def measure(self):
        r = super().measure()
        check(self.conversions == r["transfers"]["race"])
        duration = r["delays"]["convert"] - 16 * self.conversions
        r.update(
            outside=self.outside,
            refused=self.refused,
            peak_wire_ua=round(self.maximum_wire * 1e6, 6),
            reference_pc=round(float(BIAS.sum()) * duration * TICK * 1e12, 4),
        )
        return r


def run(build):
    check(corners() == 1104)
    return study(build, MODES, Bands, Output, "pd81.elf")


if __name__ == "__main__":
    main(run)
