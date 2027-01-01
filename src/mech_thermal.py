"""PD114. Sample equilibrium and exactly discretized process covariance."""

import argparse, json
from pathlib import Path
from functools import lru_cache
import numpy as np
from numba import njit
from .mech_sensor import DT, XREF, matrices, step


@lru_cache
def factors(q):
    M, _, K = matrices(q)
    P = np.zeros((4, 4))
    P[:2, :2] = np.linalg.inv(K)
    P[2:, 2:] = np.linalg.inv(M) * DT**2
    P *= 1.380649e-23 * 300 / XREF**2
    A = step(q)[:, :4].copy()
    return A, np.linalg.cholesky(P), np.linalg.cholesky(P - A @ P @ A.T)


@njit
def update(A, x, noise, beta):
    u = np.empty(len(noise))
    for j in range(len(noise)):
        x = A @ x + noise[j]
        u[j] = x[0] - beta * x[1]
    return u


def thermal(q, seed, n):
    A, L, R = factors(q)
    rng = np.random.default_rng(445000 + seed)
    return update(
        A,
        L @ rng.normal(size=4),
        np.ascontiguousarray(rng.normal(size=(n, 4)) @ R.T),
        q[-1],
    )


def run(elf):
    from .mech_trial import pm, check
    from .field_arm import RAM

    reader = pm.Reader(elf, 2)
    prior = json.loads(Path("reports/pd105-v1/run.json").read_text())["safe"]
    assert reader.meta == prior["arm"]
    steps = np.array([max(a) for a in prior["counts"]])
    models = json.loads(Path("reports/pd113-v1/run.json").read_text())["models"]
    original = json.loads(Path("reports/pd109-v1/run.json").read_text())["models"][
        "delay64"
    ]
    panel = {}
    for tag in ("original", "common-free", "wave-coupled"):
        if tag == "original":
            gate = ([np.array(a) for a in original["weights"]], original["threshold"])
        else:
            model = models[tag]
            reader.weights = [np.asarray(a, "<f4") for a in model["cpu"]]
            reader.vm.mem_write(RAM, b"".join(a.tobytes() for a in reader.weights))
            gate = ([np.array(a) for a in model["gate"]], model["threshold"])
        for f in ((0,) if tag == "original" else (0, 1, 10, 100)):
            label = tag if not f else tag + "@" + str(f)
            panel[label] = {
                str(g): check(reader, steps, gate, 14201, g, label) for g in pm.GAPS
            }
            print(
                label, sum(b["a"]["correct"] for b in panel[label].values()), flush=True
            )
    return dict(panels={"14201": panel})


if __name__ == "__main__":
    from .mech_trial import ft

    parser = argparse.ArgumentParser()
    parser.add_argument("elf", type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--replay", type=Path)
    a = parser.parse_args()
    data = run(a.elf)
    if a.out:
        ft.save(a.out, data, {})
    else:
        assert data == json.loads((a.replay / "run.json").read_text())
