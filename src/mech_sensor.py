"""PD112. Passive grounded masses, differential displacement and path controls."""

import itertools, json
from functools import lru_cache
from pathlib import Path
import numpy as np
from scipy.linalg import expm
from numba import njit

DT = 5e-6
XREF = 1e-11
FREF = 1e-9


def matrices(q, offset=(1.0,) * 7):
    m, ratio, k, kr, zeta, coupling, beta = q
    u = np.asarray(offset)
    mass = m * 1e-9 * np.array([1, ratio])
    ground = k * np.array([1, kr])
    damping = 2 * zeta * np.sqrt(mass * ground) * u[4:6]
    M = np.diag(mass * u[:2])
    C = np.diag(damping)
    K = np.diag(ground * u[2:4]) + coupling * k * u[6] * np.array(
        [[1.0, -1.0], [-1.0, 1.0]]
    )
    return M, C, K


@lru_cache(maxsize=512)
def step(q, offset=(1.0,) * 7):
    M, C, K = matrices(q, offset)
    # State in units of XREF, XREF/DT. Last two coordinates hold applied force.
    A = np.zeros((6, 6))
    A[:2, 2:4] = np.eye(2)
    inv = np.linalg.inv(M)
    A[2:4, :2] = -(DT**2) * inv @ K
    A[2:4, 2:4] = -DT * inv @ C
    A[2:4, 4:] = DT**2 * FREF / XREF * inv
    return np.ascontiguousarray(expm(A)[:4])


@njit
def integrate(A, f, g):
    out = np.empty((len(f), 4))
    state = np.zeros(6)
    for i in range(len(f)):
        state[4] = f[i]
        state[5] = g[i]
        for j in range(4):
            out[i, j] = sum6(A[j], state)
        for j in range(4):
            state[j] = out[i, j]
    return out


@njit
def sum6(a, s):
    z = 0.0
    for j in range(6):
        z += a[j] * s[j]
    return z


def ports(d, e, path):
    lag = np.r_[0.0, d[:-1]]
    early = np.r_[e[1:], 0.0]
    if path == "wave":
        g = lag + early
    elif path == "same":
        g = np.r_[0.0, (d + e)[:-1]]
    elif path == "common":
        g = e
    elif path == "leak":
        g = 0.2 * d + 0.8 * e
    elif path == "parallel":
        g = d + e
    elif path == "error":
        g = lag + 0.4 * (e + early)
    else:
        raise ValueError(path)
    return d + e, g


def motion(q, d, e, path, offset=(1.0,) * 7):
    f, g = ports(d, e, path)
    x = integrate(step(q, offset), f, g)
    return x[:, 0] - q[-1] * x[:, 1]


def probes():
    t = np.arange(100) - 10
    return np.array([np.exp(-0.5 * (t / w) ** 2) for w in (0.65, 0.9, 1.15)])


def work(q, path):
    d = probes()[1]
    f, g = ports(d, np.zeros_like(d), path)
    states = integrate(step(q), f, g)
    x = states[:, :2] * XREF
    v = states[:, 2:] * XREF / DT
    increments = np.sum(
        np.diff(x, axis=0, prepend=np.zeros((1, 2))) * np.c_[f, g] * FREF, axis=1
    )
    M, C, K = matrices(q)
    energy = 0.5 * np.sum(x * (x @ K) + v * (v @ M), axis=1)
    diss = increments - np.diff(energy, prepend=0.0)
    assert diss.min() > -1e-30
    return dict(
        work_J=float(increments.sum()),
        dissipation_J=float(diss.sum()),
        remaining_J=float(energy[-1]),
    )


def scan():
    x = probes()
    z = np.zeros(x.size)
    flat = x.ravel()
    norm = np.sum(x * x)
    goals = np.array([1.10 * np.roll(x, j, axis=1) for j in range(3)])
    best = {}
    records = []
    for args in itertools.product(
        (0.5, 1.0, 2.0),
        (0.5, 1.0, 2.0, 4.0),
        (60.0, 100.0, 140.0),
        (0.5, 1.0, 2.0),
        (0.35, 0.65, 1.0),
        (0.0, 0.1, 0.4),
    ):
        A = step(args + (1.0,))
        for path in ("wave", "common"):
            direct = integrate(A, *ports(flat, z, path))[:, :2].reshape(3, -1, 2)
            echo = integrate(A, *ports(z, flat, path))[:, :2].reshape(3, -1, 2)
            for beta in (0.5, 0.75, 1.0, 1.25):
                q = args + (beta,)
                dx = direct[:, :, 0] - beta * direct[:, :, 1]
                ex = echo[:, :, 0] - beta * echo[:, :, 1]
                gain = float(dx.max(1).mean())
                form = np.sum((goals - dx) ** 2, axis=(1, 2)) / norm
                shape = float(form.min())
                echo2 = float(np.sum(ex**2) / norm)
                den = float(np.sum(dx**2))
                metrics = dict(
                    q=q,
                    gain=gain,
                    shape=shape,
                    lag=int(form.argmin()),
                    echo_rms=echo2**0.5,
                    ratio=float(np.sqrt(echo2 * norm / den)),
                    tail=float(np.sum(dx[:, 15:] ** 2) / den),
                    loss=shape + echo2,
                )
                records.append(
                    [
                        path,
                        *q,
                        gain,
                        shape,
                        echo2**0.5,
                        metrics["ratio"],
                        metrics["tail"],
                        metrics["loss"],
                    ]
                )
                for label, objective in [
                    (path + "-peak", -gain),
                    (
                        path + ("-coupled" if args[-1] else "-free"),
                        metrics["loss"] if gain >= 1.05 else np.inf,
                    ),
                ]:
                    if objective < best.get(label, (np.inf,))[0]:
                        best[label] = (objective, metrics)
    chosen = {
        label: dict(row, **work(row["q"], label.split("-")[0]))
        for label, (_, row) in best.items()
    }
    return chosen, records


if __name__ == "__main__":
    import csv, argparse

    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    opt = p.parse_args()
    root = Path("reports/pd112-v1")
    chosen, records = scan()
    print(len(records), json.dumps(chosen))
    model = json.dumps(chosen, sort_keys=True, indent=2) + "\n"
    if opt.check:
        assert model == (root / "sensors.json").read_text()
        with (root / "sweep.csv").open() as f:
            rows = list(csv.reader(f))[1:]
        assert rows == [list(map(str, row)) for row in records]
    else:
        root.mkdir(exist_ok=True)
        (root / "sensors.json").open("x").write(model)
        with (root / "sweep.csv").open("x", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(
                "path,m1_ug,m_ratio,k1_N_m,k_ratio,zeta,coupling,beta,gain,shape_loss,echo_rms,ratio,tail_fraction,loss".split(
                    ","
                )
            )
            w.writerows(records)
