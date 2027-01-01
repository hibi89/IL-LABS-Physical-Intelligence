"""Replay the PD112 rounded threshold discrepancy in C accumulation order."""

import sys
from .mech_trial import capture, pm, Path, ft, np, json


def pick(x, w, n, margin):
    u = w[22 * n : 23 * n].copy()
    for i in range(22):
        u += np.float32(x[i] / 4096) * w[i * n : (i + 1) * n]
    s = w[28 * n :].copy()
    for i in range(n):
        s += max(u[i], np.float32(0)) * w[23 * n + 5 * i : 23 * n + 5 * i + 5]
    gap = s.max() - np.sort(s)[-2]
    return (
        (
            -1
            if gap < np.float32(margin) or s.max() < np.float32(0.4225)
            else int(s.argmax())
        ),
        float(s.max()),
        float(gap),
    )


def verify(elf, adapt=False):
    reader = pm.Reader(elf, 2)
    gate = json.loads(Path("reports/pd109-v1/run.json").read_text())["models"][
        "delay64"
    ]
    if adapt:
        from .field_arm import RAM

        model = json.loads(Path("reports/pd113-v1/run.json").read_text())["models"][
            "wave-coupled"
        ]
        reader.weights = [np.asarray(a, "<f4") for a in model["cpu"]]
        reader.vm.mem_write(RAM, b"".join(a.tobytes() for a in reader.weights))
        gate = dict(weights=model["gate"], threshold=model["threshold"])
    w = [np.array(a) for a in gate["weights"]]
    found = []
    for seed in (range(14101, 14106) if adapt else range(13801, 13806)):
        for case in ft.CASES:
            for single in (False, True):
                _, _, at, x, _, _, _, s, *_ = capture(
                    seed,
                    175 if adapt else 140,
                    case,
                    single,
                    "error-coupled" if adapt else "same-free",
                )
                kept = pm.score(pm.features(s, at, "delay64"), w) >= gate["threshold"]
                x = x[kept]
                out = (
                    np.concatenate(
                        [reader.execute(x[i : i + 256]) for i in range(0, len(x), 256)]
                    )
                    if len(x)
                    else np.array([], np.uint8)
                )
                ref = reader.reference(x)
                for i in np.flatnonzero(out != ref):
                    results = []
                    for j, (n, m) in enumerate(((12, 0.25), (32, 0.2))):
                        weights = reader.weights[j]
                        val, top, gap = pick(x[i], weights, n, m)
                        from .wake_model import scores

                        z = np.sort(
                            scores(x[i : i + 1] / 4096.0, weights.astype(float))[0]
                        )
                        results.append(
                            dict(
                                n=n,
                                pick=val,
                                top=top,
                                gap=gap,
                                top64=float(z[-1]),
                                gap64=float(z[-1] - z[-2]),
                            )
                        )
                    v = results[0]["pick"]
                    if v < 0:
                        v = 8 + (results[1]["pick"] if results[1]["pick"] >= 0 else 4)
                    assert v == out[i]
                    found.append(
                        dict(
                            seed=seed,
                            case=case,
                            single=single,
                            peak=int(at[kept][i]),
                            arm=int(out[i]),
                            reference=int(ref[i]),
                            results=results,
                        )
                    )
    assert len(found) == (2 if adapt else 1)
    return found


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1]), "--adapt" in sys.argv), indent=2))
