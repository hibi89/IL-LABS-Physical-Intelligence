import argparse, csv, io, json
from pathlib import Path
from statistics import median
from .run import inputs, digest, key
from .model import CFG, STAGES, compute, dataset, jobs, normalize, rotate
import numpy as np


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def reference(case, seed):
    x, w = dataset(case, seed)
    if w is None:
        z = p = x
    else:
        z = np.einsum("ij,kj->ik", x, w) / 8
        p = normalize(np.exp(z))
    require(
        np.isfinite(p).all() and np.min(p) >= 0 and np.max(abs(p.sum(1) - 1)) < 1e-12,
        "probability",
    )
    require(np.max(abs(rotate(p) - p)) < 1e-12, "rotation")
    return x, w, z, p


def inspect(a, z, p, m, s):
    require(a.dtype == np.uint8 and a.shape == (len(p), 5), "shape")
    y, v = a[:, 0], a[:, 1:]
    require((v.sum(1) == max(s, 1)).all() and (y == v.argmax(1)).all(), "vote")
    require(not v[p == 0].any(), "impossible outcome")
    n = CFG["repeats"]
    freq = v.reshape(-1, n, 4).mean(1) / max(1, s)
    tv = abs(freq - p[::n]).sum(1) / 2
    strict = y == z.argmax(1)
    tied = z[np.arange(len(z)), y] == z.max(1)
    return (
        int(strict.sum()),
        int(tied.sum()),
        float(tv.mean()) if m in ("cdf", "race", "qubit") else None,
    )


def build(out, verify=True):
    meta = json.loads((out / "manifest.json").read_text())
    require(meta["config"] == CFG and meta["stages_ns"] == STAGES, "config")
    require(set(meta["jobs"]) == {key(*j) for j in jobs()}, "jobs")
    table = io.StringIO()
    writer = csv.writer(table, lineterminator="\n")
    writer.writerow(
        [
            "case",
            "method",
            "shots",
            "seed",
            "strict_hits",
            "any_max_hits",
            "tv",
            "arrays_B",
            "peak_B",
            "device_preps",
            "device_readouts",
        ]
        + [k + "_ns" for k in STAGES]
    )
    stats = {}
    for case, m, s in jobs():
        name = key(case, m, s)
        job = meta["jobs"][name]
        path = out / (name + ".npz")
        require(digest(path.read_bytes()) == job["sha256"], name)
        require([r["seed"] for r in job["records"]] == CFG["seeds"], "seeds")
        results = []
        with np.load(path, allow_pickle=False) as data:
            require(data.files == list(map(str, CFG["seeds"])), "array keys")
            for row in job["records"]:
                seed = row["seed"]
                require(inputs(case, seed) == meta["inputs"][f"{case}-{seed}"], "input")
                x, w, z, p = reference(case, seed)
                a = data[str(seed)]
                hits, shared, tv = inspect(a, z, p, m, s)
                if verify:
                    y, v, _, size = compute(x, w, seed, m, s)
                    require(
                        np.array_equal(np.column_stack((y, v)), a)
                        and size == row["bytes"],
                        name,
                    )
                times = row["times"]
                require(
                    len(times) == CFG["timings"]
                    and all(
                        len(t) == 6 and min(t) >= 0 and sum(t[:5]) == t[5]
                        for t in times
                    ),
                    "times",
                )
                med = list(map(median, zip(*times)))
                device = s if m in ("race", "qubit", "threshold") else 0
                writer.writerow(
                    [
                        case,
                        m,
                        s,
                        seed,
                        hits,
                        shared,
                        tv,
                        row["bytes"],
                        job["peak"],
                        device,
                        device,
                        *med,
                    ]
                )
                results.append(
                    (
                        hits / len(x) * 100,
                        shared / len(x) * 100,
                        tv,
                        med[-1] / 1e6,
                        job["peak"],
                    )
                )
        stats[case, m, s] = list(zip(*results))
    lines = [
        "# QIA-02 · 시드별 결과의 중앙값",
        "",
        "최빈 적중률은 작은 번호 우선 / 공동 최댓값 허용 순이다. TV는 개별 입력에서 나온 표본 빈도의 평균 오차다. 시간은 4,096행 전체 기준이다. 판정은 CPU 채택 기준이다.",
        "",
        "|입력|경로|횟수|최빈 %|공동 %|TV|ms|시드 범위 ms|최대 B|표본|최빈|",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for (case, m, s), (acc, anymax, tv, t, peak) in stats.items():

        def decide(base, shots, valid):
            if m == base and s == shots:
                return "기준"
            _, _, _, bt, bp = stats[case, base, shots]
            if None in peak + bp:
                return "보류"
            return (
                "후보"
                if valid
                and all(a < b and c <= d for a, b, c, d in zip(t, bt, peak, bp))
                else "기각"
            )

        sample = (
            decide("cdf", 1, max(tv) <= 0.1) if s == 1 and tv[0] is not None else "—"
        )
        mode = decide("argmax", 0, min(acc) == 100)
        dist = "—" if tv[0] is None else f"{median(tv):.5f}"
        lines.append(
            f"|{case}|{m}|{s}|{median(acc):.3f}|{median(anymax):.3f}|{dist}|{median(t):.4f}|{min(t):.4f}–{max(t):.4f}|{peak[0]}|{sample}|{mode}|"
        )
    lines += [
        "",
        "16·128회 TV는 집계 전 원표본 기준이다. 최종 다수결의 분포와 구별한다. 장치 실측·외부 검수는 NOT_RUN. [규약](../../docs/QIA02.md) · [시드별 수치](metrics.csv)",
    ]
    return {"metrics.csv": table.getvalue(), "summary.md": "\n".join(lines) + "\n"}


def replay(out):
    for name, text in build(out).items():
        require((out / name).read_text(encoding="utf8") == text, name)
    print("PASS", out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    replay(parser.parse_args().run)
