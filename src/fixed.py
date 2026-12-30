"""Fixed-point firmware oracle. All protocol thresholds are in docs/PD06.md."""

import argparse, json, subprocess, platform
from pathlib import Path
import numpy as np
from .pulse import make, hardware, oracle, groups, K


def parameters(model):
    w, g = model
    net = np.maximum(w[:-1], 0) * g[0] - np.maximum(-w[:-1], 0) * g[1]
    p = np.rint(np.vstack([K @ net, 4 + w[-1]]) * 2**20)
    if not np.isfinite(p).all() or np.max(abs(p)) >= 2**31:
        raise ValueError("model overflow")
    return p.astype(np.int64)


def read(window, p, q):
    if q not in (1, 4, 16):
        raise ValueError(q)
    a = (window.astype(np.int64) @ p[:-1] + 4096 * p[-1] + 8192) // 16384
    if min(a) < 262144 or max(a) > 9 * 262144:
        return None
    ticks = []
    for den in (a * q).tolist():
        t, r = divmod(419430400, den)
        ticks.append(t + int(2 * r > den or (2 * r == den and t % 2)))
    return ticks


def predict(x, p, q):
    padded = np.pad(x, (23, 0))
    events = []
    for l, r, emit, reason in groups(x):
        event = [l, r, emit, reason] + [-1] * 6
        if reason == 0:
            ticks = read(padded[r : r + 24], p, q)
            if ticks is None:
                event[3] = 5
            else:
                gap = sorted(ticks)[1] - min(ticks)
                first = (
                    ticks.index(min(ticks)) if gap * q / 4 > 2 + q / 4 + 0.017 else -1
                )
                cpu = 2 * int(r - l >= 8) + int(x[l] > x[r])
                event[4:] = [first, first if first >= 0 else cpu, *ticks]
        events.append(event)
    return events


def host(path, x, p, q):
    data = " ".join(map(str, [q, *p.ravel().tolist(), *x.tolist()]))
    r = subprocess.run(
        [str(path.resolve())],
        input=data,
        text=True,
        capture_output=True,
        check=True,
        timeout=20,
    )
    return [
        list(map(int, line.split())) for line in r.stdout.splitlines()
    ], r.stderr.strip()


def score(events, ref, y):
    first, final = np.array([e[4:6] for e in events]).T
    before = np.array([e[4] for e in ref])
    return dict(
        accepted_after_hold=int(((first >= 0) & (before < 0)).sum()),
        wrong=int(((first >= 0) & (first != y)).sum()),
        review=int((final < 0).sum()),
        cpu=int(((first < 0) & (final >= 0)).sum()),
        final_wrong=int(((final >= 0) & (final != y)).sum()),
    )


def trial(seed, exe):
    model = hardware(seed)
    p = parameters(model)
    out = dict(seed=seed, clean={}, damaged={})
    for damage in (False, True):
        x, y, kind, _ = make(seed, damage)
        ref = oracle(x, model, 0)
        if len(ref) != len(y):
            raise ValueError("groups")
        for q in (1, 4, 16):
            new = predict(x, p, q)
            if exe:
                actual, sz = host(exe, x, p, q)
                if actual != new:
                    raise ValueError((seed, q, damage, "host mismatch"))
            if damage:
                if any((k != 0) != (r[3] != 0) for k, r in zip(kind, new, strict=True)):
                    raise ValueError("damage")
                out["damaged"][str(q)] = new
            else:
                old = oracle(x, model, q)
                out["clean"][str(q)] = dict(
                    old=score(old, ref, y), new=score(new, ref, y), rows=new
                )
                out["truth"] = y.tolist()
    return out


def summarize(rows):
    result = {}
    passed = []
    for q in ("1", "4", "16"):
        metrics = [r["clean"][q] for r in rows]
        result[q] = {
            m: {k: sum(i[m][k] for i in metrics) for k in metrics[0][m]}
            for m in ("old", "new")
        }
        if all(
            i["new"]["cpu"] <= 0.15 * 512
            and not any(
                i["new"][k]
                for k in ("wrong", "accepted_after_hold", "review", "final_wrong")
            )
            for i in metrics
        ):
            passed.append(int(q) / 4)
    result["coarsest"] = max(passed, default=None)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--replay", type=Path)
    parser.add_argument("--host", type=Path)
    args = parser.parse_args()
    if args.out and not args.host:
        parser.error("host required to record")
    rows = [trial(seed, args.host) for seed in range(1201, 1206)]
    summary = summarize(rows)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        meta = dict(
            source=subprocess.check_output(
                ["git", "rev-parse", "HEAD"], text=True
            ).strip(),
            python=platform.python_version(),
            numpy=np.__version__,
            native=host(
                args.host, np.zeros(4, dtype=np.int16), parameters(hardware(1201)), 4
            )[1],
        )
        for k, data in [("manifest", meta), ("rows", rows), ("summary", summary)]:
            (args.out / (k + ".json")).write_text(json.dumps(data) + "\n")
    else:
        for k, data in [("rows", rows), ("summary", summary)]:
            if json.loads((args.replay / (k + ".json")).read_text()) != data:
                raise ValueError(k)
    print(summary, "PASS", "Python+C" if args.host else "Python only")
