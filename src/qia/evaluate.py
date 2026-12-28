import json, sys
from pathlib import Path
from time import perf_counter_ns as clock
from statistics import median
import numpy as np
import psutil
from . import data, classical, quantum, readout

CFG = json.loads(Path("configs/v1.json").read_text())
PRIMARY = "super-0.2-full"
RESET = "super-0.2-reset"
STAGES = ["prep", "evolve", "sample", "fit", "predict", "total"]


def jobs():
    for name in ("fifo", "majority", "last", "ema", "ring"):
        yield name, None
    for kind in ("base", "super"):
        for g in CFG["gamma"]:
            for s in CFG["shots"]:
                yield f"{kind}-{g}-full", s
        for v in CFG["ablations"]:
            for s in (None, 128):
                yield f"{kind}-0.2-{v}", s


def circuit(x, name, verify=False):
    kind, g, v = name.split("-")
    return quantum.encode(x, kind, float(g), v, verify)


def once(seed, sizes, name, s):
    n, v, e = sizes
    h = n + v
    t = [clock()]
    ids, x = data.sample(seed, sizes)
    y = data.labels(x[:h])
    t.append(clock())
    p = f = m = None
    if "-" in name:
        p = circuit(x, name)
    elif name != "majority":
        f = classical.encode(x, name)
    t.append(clock())
    if p is not None:
        f = readout.features(p, s, seed)
    t.append(clock())
    if name == "majority":
        m = (y[:n].mean(0) >= 0.5).astype(np.int8)
    elif f.shape[1] == 3:
        m = readout.fit(f[:h], y, n)
    t.append(clock())
    if name == "majority":
        pred = np.tile(m, (e, 1))
    elif m is None:
        pred = f[h:].copy()
    else:
        pred = readout.predict(f[h:], m)
    t.append(clock())
    arrays = [ids, x, y, p, f, pred] + (list(m) if isinstance(m, tuple) else [m])
    size = sum(a.nbytes for a in arrays if a is not None)
    times = [b - a for a, b in zip(t, t[1:])] + [t[-1] - t[0]]
    pen = [readout.PENALTIES[i] for i in m[-1]] if isinstance(m, tuple) else []
    if name == "fifo" and not np.array_equal(f, data.labels(x)):
        raise ValueError("FIFO mismatch")
    return pred, times, size, pen


def worker(preset, name, s):
    cfg = CFG[preset]
    out = []
    for seed in cfg["seeds"]:
        baseline = once(seed, cfg["sizes"], name, s)[0]
        raw = []
        for _ in range(CFG["repeats"]):
            pred, times, size, pen = once(seed, cfg["sizes"], name, s)
            if not np.array_equal(pred, baseline):
                raise ValueError("unstable prediction")
            raw.append(times)
        out.append([seed, pred.tolist(), list(map(median, zip(*raw))), size, pen, raw])
    print(json.dumps([getattr(psutil.Process().memory_info(), "peak_wset", "NA"), out]))


if __name__ == "__main__":
    worker(*json.loads(sys.argv[1]))
