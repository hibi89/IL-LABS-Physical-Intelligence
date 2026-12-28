import json
from pathlib import Path
from time import perf_counter_ns as tick
import numpy as np

CFG = json.loads(Path("configs/qia02.json").read_text())
STAGES = ["score", "rates", "prepare", "measure", "decide", "total"]


def jobs():
    for case in ("known", "evidence"):
        yield case, "argmax", 0
        if case == "evidence":
            yield case, "softmax_max", 0
        yield case, "threshold", 1
        for method in ("cdf", "qubit", "race"):
            for s in CFG["shots"]:
                yield case, method, s


def dataset(case, seed):
    rng = np.random.Generator(np.random.PCG64(seed))
    n = CFG["contexts"]
    if case == "known":
        x = np.array(CFG["known"] * 2)
        w = None
    elif case == "evidence":
        x = rng.integers(-2, 3, (n, 16)).astype(float)
        w = rng.integers(-2, 3, (4, 16)).astype(float)
    else:
        raise ValueError(case)
    return x.repeat(CFG["repeats"], 0), w


def normalize(a):
    return a / a.sum(axis=1, keepdims=True)


def softmax(z):
    return normalize(np.exp(z - z.max(axis=1, keepdims=True)))


def rotate(p):
    # Half angles for Ry on the first bit and Ry controlled on 0 and 1.
    a, b, c, d = np.sqrt(p).T
    h = np.arctan2(np.hypot(c, d), np.hypot(a, b))
    left, right = np.arctan2(b, a), np.arctan2(d, c)
    l, r = np.cos(h), np.sin(h)
    amp = np.column_stack(
        (l * np.cos(left), l * np.sin(left), r * np.cos(right), r * np.sin(right))
    )
    q = amp**2
    q[p == 0] = 0
    return normalize(q)


def wait(e, rates):
    return np.divide(
        e,
        rates,
        out=np.full(np.broadcast_shapes(np.shape(e), rates.shape), np.inf),
        where=rates > 0,
    )


def draw(p, s, rng):
    c = p.cumsum(axis=1)
    c /= c[:, -1:]
    u = rng.random((s, len(p)))
    return sum((u >= v).astype(np.uint8) for v in c[:, :3].T)


def compute(x, w, seed, method, s):
    if method not in ("argmax", "softmax_max", "threshold", "cdf", "qubit", "race"):
        raise ValueError(method)
    allowed = (
        [0]
        if method in ("argmax", "softmax_max")
        else [1] if method == "threshold" else CFG["shots"]
    )
    if type(s) != int or s not in allowed:
        raise ValueError("shots")
    t = [tick()]
    z = x if w is None else x @ w.T / 8
    t.append(tick())
    rates = z
    if w is not None:
        if method == "race":
            rates = np.exp(z)
        elif method == "threshold":
            rates = z + 9
        elif method != "argmax":
            rates = softmax(z)
    t.append(tick())
    state = rotate(rates) if method == "qubit" else rates
    if method == "threshold":
        state = wait(1.0, rates)
    t.append(tick())
    if method == "threshold":
        draws = state.argmin(axis=1)[None, :]
    elif method in ("argmax", "softmax_max"):
        draws = None
    else:
        rng = np.random.Generator(np.random.PCG64([seed, 2]))
        if method == "race":
            draws = wait(rng.standard_exponential((s, len(z), 4)), rates).argmin(axis=2)
        else:
            draws = draw(state, s, rng)
    t.append(tick())
    votes = None
    if draws is None:
        winner = state.argmax(axis=1)
    elif s == 1:
        winner = draws[0]
    else:
        votes = np.column_stack([(draws == i).sum(axis=0) for i in range(4)])
        winner = votes.argmax(axis=1)
    winner = winner.astype(np.uint8, copy=True)
    t.append(tick())
    arrays = {
        id(a): a.nbytes
        for a in (x, w, z, rates, state, draws, votes, winner)
        if a is not None
    }
    if votes is None:
        votes = np.eye(4, dtype=np.uint8)[winner]
    times = np.diff(t).tolist() + [t[-1] - t[0]]
    return winner, votes.astype(np.uint8), times, sum(arrays.values())
