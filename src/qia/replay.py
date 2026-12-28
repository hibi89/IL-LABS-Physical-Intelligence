import argparse, csv, hashlib, json
from pathlib import Path
from statistics import median
import numpy as np
from . import data, evaluate as ev


def digest(b):
    return hashlib.sha256(b).hexdigest()


def checksum(path):
    return digest(path.read_bytes().replace(b"\r\n", b"\n"))


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def metrics(out, regenerate):
    meta = json.loads((out / "manifest.json").read_text())
    require(meta["config"] == ev.CFG, "config")
    cfg = ev.CFG[meta["preset"]]
    e = cfg["sizes"][-1]
    hits = {}
    costs = {}
    episodes = {}
    for seed in cfg["seeds"]:
        ids, x = data.sample(seed, cfg["sizes"])
        require(meta["inputs"][str(seed)] == digest(x.tobytes()), "input")
        episodes[seed] = (ids[-e:], data.labels(x[-e:]))
    with (out / "predictions.csv").open(newline="") as f, (out / "costs.csv").open(
        newline=""
    ) as g:
        rows = csv.reader(f)
        next(rows)
        table = csv.DictReader(g)
        for name, s in ev.jobs():
            for seed, (ids, y) in episodes.items():
                key = (name, s, seed)
                prefix = [str(seed), name, json.dumps(s)]
                c = next(table, None)
                require(
                    c and [c[k] for k in ("seed", "method", "shots")] == prefix,
                    "cost key",
                )
                raw = json.loads(c["raw_ns"])
                require(
                    len(raw) == 5
                    and all(
                        len(r) == 6 and sum(r[:5]) == r[-1] and min(r) >= 0 for r in raw
                    ),
                    "times",
                )
                require(
                    list(map(median, zip(*raw)))
                    == [int(c[k + "_ns"]) for k in ev.STAGES],
                    "median",
                )
                require(
                    [int(c[k]) for k in ("preparations", "inputs")]
                    == [s or 0, 16 * (s or 0)],
                    "shots",
                )
                costs[key] = [
                    int(c[k]) if c[k] != "NA" else None
                    for k in ("total_ns", "array_bytes", "method_peak_bytes")
                ]
                pred = np.empty_like(y)
                for i, id_ in enumerate(ids):
                    for j, task in enumerate(data.TASKS):
                        row = next(rows, None)
                        expected = [
                            str(seed),
                            "test",
                            str(id_),
                            task,
                            name,
                            json.dumps(s),
                            str(y[i, j]),
                        ]
                        require(
                            row and row[:-1] == expected and row[-1] in ("0", "1"),
                            f"key/truth {expected}",
                        )
                        pred[i, j] = int(row[-1])
                if regenerate:
                    ref, _, size, pen = ev.once(seed, cfg["sizes"], name, s)
                    require(
                        np.array_equal(pred, ref)
                        and size == costs[key][1]
                        and pen == json.loads(c["ridge"]),
                        str(key),
                    )
                hits[key] = pred == y
                if name == "fifo":
                    require(hits[key].all(), "fifo")
        require(next(rows, None) is None and next(table, None) is None, "extra rows")
    for filename in ("predictions.csv", "costs.csv"):
        require(checksum(out / filename) == meta["files"][filename], filename)
    return cfg, hits, costs, episodes


def report(out, regenerate=False):
    cfg, h, c, episodes = metrics(out, regenerate)
    seeds = cfg["seeds"]
    e = cfg["sizes"][-1]
    smoke = len(seeds) == 1
    lines = [
        "# QIA-01 · " + out.name,
        "",
        "## d4 주 비교 · 중첩 γ=0.2, 128회",
        "",
        f"각 시드 평가 {e}행. 차이는 상태 유지 − 매번 초기화. 단독은 해당 쪽만 정답인 행 수.",
        "",
        "|시드|유지 정답|초기화 정답|유지 단독|초기화 단독|차이 %p|",
        "|---|---|---|---|---|---|",
    ]
    delta = []
    examples = []

    def dominates(k):
        a = c["fifo", None, k]
        b = c[ev.PRIMARY, 128, k]
        return None not in a + b and all(i <= j for i, j in zip(a, b)) and a != b

    for k in seeds:
        a, b = [h[m, 128, k][:, 2] for m in (ev.PRIMARY, ev.RESET)]
        delta.append(100 * (a.mean() - b.mean()))
        lines.append(
            f"|{k}|{a.sum()}|{b.sum()}|{(a&~b).sum()}|{(b&~a).sum()}|{delta[-1]:+.4f}|"
        )
        for mask, label in ((a & ~b, "유지만 정답"), (~a & b, "초기화만 정답")):
            if mask.any():
                i = np.flatnonzero(mask)[0]
                ids, y = episodes[k]
                examples.append(f"- {k} · {ids[i]:016b} · d4={y[i,2]} · {label}")
    pos = sum(d > 0 for d in delta)
    verdict = "후속 후보" if pos >= 4 and median(delta) >= 2 else "선별 미달"
    use = "기각" if all(map(dominates, seeds)) else "보류"
    lines += [
        "",
        f"양수 {pos}/{len(seeds)}, 중앙값 {median(delta):+.4f}%p, 범위 {min(delta):+.4f} ~ {max(delta):+.4f}%p.",
        (
            "소규모 기능 검사만 수행."
            if smoke
            else f"기억 효과 {verdict}. 주 모사 방식 도입 {use}."
        ),
        "",
        "## 같은 입력에서 판정이 갈린 사례",
        "",
        *examples,
        "",
        "## 방법별 평가 정확도 중앙값 (%) 및 비용",
        "",
        "시간은 시드별 5회 중앙값의 중앙값. 배열은 보유량, 최대 메모리는 방법별 프로세스 전체. 세부 정의는 docs/MEASUREMENT.md 참조.",
        "",
        "|방법|shots|d1|d2|d4|d8|XOR|d4 범위|ms|배열 B|최대 B|",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    detail = []
    for m, s in ev.jobs():
        scores = np.array([h[m, s, k].sum(0) for k in seeds])
        acc = scores * 100 / e
        cols = "|".join(f"{x:.3f}" for x in np.median(acc, axis=0))
        time = median(c[m, s, k][0] for k in seeds) / 1e6
        _, size, peak = c[m, s, seeds[0]]
        lines.append(
            f"|{m}|{json.dumps(s)}|{cols}|{acc[:,2].min():.3f}–{acc[:,2].max():.3f}|{time:.4f}|{size}|{peak or 'NA'}|"
        )
        for k, row in zip(seeds, scores):
            detail.append(f"|{m}|{json.dumps(s)}|{k}|" + "|".join(map(str, row)) + "|")
    lines += [
        "",
        "오답 행은 predictions.csv에서 truth와 pred가 다른 행이다. 입력은 row_id의 16비트 이진 표기다.",
        "FIFO·상태 검산 통과. 독립 검수·장치·실모델은 NOT_RUN. 누출이나 검산 오류 발견 시 무효화하고 새 경로로 재실행한다.",
        "",
        "## 시드별 정답 수",
        "",
        "|방법|shots|시드|d1|d2|d4|d8|XOR|",
        "|---|---|---|---|---|---|---|---|",
        *detail,
    ]
    return "\n".join(lines) + "\n"


def replay(out):
    require(
        report(out, True) == (out / "summary.md").read_text(encoding="utf8"), "summary"
    )
    print("PASS", out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    replay(parser.parse_args().run)
