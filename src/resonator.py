"""PD89. Parallel lossy series RLC branches behind a common source resistor."""

from functools import lru_cache
import numpy as np
from scipy.linalg import expm
from scipy.signal import lfilter, iirnotch

FS = 200000.0
R = 10.0
SCALE = 4096.0


def system(p, q, detune=0.0):
    w = 2 * np.pi * FS * np.arange(1, 4) * (1 + detune) / p
    L = q * R / w
    C = 1 / (w * w * L)
    r = w * L / 100
    # State is [branch current in A, capacitor voltage in V].
    a = np.block(
        [
            [-(np.diag(r) + R) / L[:, None], -np.diag(1 / L)],
            [np.diag(1 / C), np.zeros((3, 3))],
        ]
    )
    b = np.r_[1 / L, np.zeros(3)]
    return a, b, L, C, r


@lru_cache(None)
def modes(p, q, detune, sub):
    a, b, L, C, r = system(p, q, detune)
    h = 1 / (FS * sub)
    # State augmented with voltage and voltage change per step.
    m = np.zeros((8, 8))
    m[:6, :6] = h * a
    m[:6, 6] = h * b
    m[6, 7] = 1
    d = expm(m)
    eig, v = np.linalg.eig(a)
    coeff = np.linalg.solve(v, np.column_stack((d[:6, 6] - d[:6, 7], d[:6, 7])))
    return np.exp(h * eig), v, coeff, L, C, r


def trajectory(x, p, q, detune=0.0, sub=4):
    poles, v, coeff, L, C, r = modes(p, q, detune, sub)
    u = np.interp(np.arange((len(x) - 1) * sub + 1) / sub, np.arange(len(x)), x)
    # Conjugate modes give a real response. y[0] is exactly the zero state.
    state = np.zeros((6, len(u)))
    for pole, column, (prev, now) in zip(poles, v.T, coeff):
        if pole.imag > 0:
            z = lfilter([now, prev], [1, -pole], u, zi=[-now * u[0]])[0]
            for row, k in zip(state, column):
                row += 2 * (k.real * z.real - k.imag * z.imag)
    return state, u


def array(x, p, q, detune=0.0, sub=4):
    state, u = trajectory(x, p, q, detune, sub)
    _, _, _, L, C, r = modes(p, q, detune, sub)
    i, v = state[:3], state[3:]
    current = i.sum(axis=0)
    loss = R * current**2 + r @ (i**2)
    heat = (loss.sum() - 0.5 * (loss[0] + loss[-1])) / (FS * sub)
    stored = 0.5 * (L @ i[:, -1] ** 2 + C @ v[:, -1] ** 2)
    return (u - R * current)[::sub], dict(
        heat_nj=round(float(heat * 1e9), 4),
        stored_nj=round(float(stored * 1e9), 4),
        peak_ma=round(float(abs(current).max() * 1000), 5),
        peak_v=round(float(abs(v).max()), 5),
    )


def digital(x, p):
    for k in range(1, 4):
        b, a = iirnotch(k * FS / p, 10, fs=FS)
        x = lfilter(b, a, x)
    return x
