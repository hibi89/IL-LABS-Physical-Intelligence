import numpy as np
from .data import check

TOL = 1e-10
I = np.eye(2)
X = I[::-1]
CNOT = np.eye(4)[[0, 1, 3, 2]]


def ry(a):
    c, s = np.cos(a / 2), np.sin(a / 2)
    return np.array([[c, -s], [s, c]])


def kraus(g):
    if not 0 <= g <= 1:
        raise ValueError("gamma")
    return np.diag([1, np.sqrt(1 - g)]), np.array([[0, np.sqrt(g)], [0, 0]])


def apply(u, r):
    return u @ r @ u.conj().swapaxes(-1, -2)


def audit(r):
    p = r.diagonal(axis1=-2, axis2=-1)
    if (
        not np.isfinite(r).all()
        or np.max(abs(p.sum(1) - 1)) > TOL
        or np.max(abs(r - r.conj().transpose(0, 2, 1))) > TOL
        or np.linalg.eigvalsh(r).min() < -TOL
        or p.real.min() < -TOL
        or np.max(abs(p.real.sum(1) - 1)) > TOL
    ):
        raise ValueError("unphysical state")


def blocks(x, g, cnot=True, reset=False):
    """Classical first bit. Store two unnormalized real target states."""
    x = check(x)
    k, l = kraus(g)
    a = np.zeros((len(x), 2, 2))
    b = a.copy()
    a[:, 0, 0] = 1
    for bit in x.T:
        if reset:
            a.fill(0)
            b.fill(0)
            a[:, 0, 0] = 1
        mask = bit.astype(bool)
        a[mask], b[mask] = b[mask], a[mask]
        a, b = (apply(ry(np.pi / 4), v) for v in (a, b))
        if cnot:
            b = apply(X, b)
        a, b = (apply(k, v) + apply(l, v) for v in (a + g * b, (1 - g) * b))
        yield np.hstack([v.diagonal(axis1=1, axis2=2) for v in (a, b)])


def encode(x, kind, g, variant="full", verify=False):
    x = check(x)
    if kind not in ("base", "super") or variant not in (
        "full",
        "reset",
        "noCX",
        "noRZ",
    ):
        raise ValueError("circuit")
    gates = np.stack(
        [
            np.kron(ry(a), I)
            for a in ([0, np.pi] if kind == "base" else [np.pi / 4, 3 * np.pi / 4])
        ]
    )
    target = np.kron(I, ry(np.pi / 4))
    phase = np.kron(np.diag(np.exp(1j * np.array([-1, 1]) * np.pi / 6)), I)
    k, l = kraus(g)
    damping = [(np.kron(k, I), np.kron(l, I)), (np.kron(I, k), np.kron(I, l))]
    r = np.zeros((len(x), 4, 4), complex)
    r[:, 0, 0] = 1
    ref = (
        blocks(x, g, variant != "noCX", variant == "reset")
        if verify and kind == "base"
        else None
    )
    for bit in x.T:
        if variant == "reset":
            r.fill(0)
            r[:, 0, 0] = 1
        for u in (
            gates[bit],
            target,
            None if variant == "noCX" else CNOT,
            None if variant == "noRZ" else phase,
        ):
            if u is not None:
                r = apply(u, r)
                if verify:
                    audit(r)
        for u, v in damping:
            r = apply(u, r) + apply(v, r)
            if verify:
                audit(r)
        p = r.diagonal(axis1=1, axis2=2).real
        if ref is not None and np.max(abs(p - next(ref))) > TOL:
            raise ValueError("block mismatch")
    return p.copy()
