"""PD39. Finite two-capacitor sharing and independent voltage comparisons."""

import numpy as np
from .charge_arm import decay

TICK = 1e-8
C = 10e-12
D = C * (1 / decay() - 1)
SCALE = 0.1
SHARE = 4 * TICK


class Network:
    def __init__(self, on, leak):
        self.on = on
        self.tau = leak * C
        self.eq = C * D / (C + D)
        self.residue = np.exp(-SHARE / (on * self.eq))
        self.dump = np.exp(-SHARE / (on * D))
        self.energy = 0.0
        self.v = np.zeros(16)
        self.u = np.zeros(16)
        self.held = np.zeros(16)
        self.peak = 0.0

    def wait(self, t):
        if t < 0:
            raise ValueError("nonmonotone time")
        loss = np.exp(-t / self.tau)
        self.v *= loss
        self.held *= loss
        self.u *= np.exp(-t / (self.on * D))

    def step(self, x):
        delta = self.v - self.u
        transfer = self.eq * delta * (1 - self.residue)
        self.energy += float(np.sum(0.5 * self.eq * delta**2 * (1 - self.residue**2)))
        self.v += x * SCALE - transfer / C
        self.u = (self.u + transfer / D) * self.dump
        self.peak = max(self.peak, float(np.max(np.abs(self.v))))

    def currents(self, w):
        gm = w[:16] * 1e-6 / SCALE
        return (
            (4 + w[16]) * 1e-6
            + self.held @ np.maximum(gm, 0)
            - self.held @ np.maximum(-gm, 0)
        )


def voltage(current, ticks):
    return current * 1e5 * (-np.expm1(-ticks * TICK / (1e5 * 800e-12)))


def observe(currents):
    if not np.all((currents >= 1e-6) & (currents <= 9e-6)):
        return -1, [-1] * 4
    low = np.zeros(4, dtype=int)
    high = np.full(4, 1786)
    while np.any(low < high):
        m = (low + high) // 2
        v = voltage(currents, m + 0.5)
        crossed = (v > 0.02) | ((v == 0.02) & (m % 2 == 0))
        low = np.where(crossed, low, m + 1)
        high = np.where(crossed, m, high)
    times = low.tolist()
    a, b = sorted(times)[:2]
    return (times.index(a) if b - a >= 10 else -1), times


def deck(weights, held, initial, aux, on):
    # Two isolated subtests. The readout sees the actual logged held voltages.
    out = [
        "PD39 first sharing phase and first four-channel race",
        "* Independent benches. Readout uses recorded voltages, no feedback.",
        "* m0..m15 and d0..d15 are the two capacitor plates per channel.",
    ]
    for i in range(16):
        out.extend(
            [
                f"Cm{i} m{i} 0 {C:.14g} ic={initial[i]:.14g}",
                f"Cd{i} d{i} 0 {D[i]:.14g} ic={aux[i]:.14g}",
                f"Ron{i} m{i} d{i} {on}",
                f"Vh{i} h{i} 0 {held[i]:.14g}",
                f".measure tran share{i} FIND v(m{i}) AT=40n",
            ]
        )
    for k in range(4):
        out.extend(
            [
                f"I{k} 0 o{k} {(4+weights[16,k])*1e-6:.14g}",
                f"R{k} o{k} 0 100k",
                f"C{k} o{k} 0 800p ic=0",
            ]
        )
        for i in range(16):
            g = weights[i, k] * 1e-6 / SCALE
            nodes = f"0 o{k}" if g >= 0 else f"o{k} 0"
            out.append(f"G{k}_{i} {nodes} h{i} 0 {abs(g):.14g}")
        out.append(f".measure tran arrival{k} WHEN v(o{k})=0.02 RISE=1")
    out.extend([".tran 0.1n 18u 0 0.1n uic", ".end"])
    return "\n".join(out) + "\n"
