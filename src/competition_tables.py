"""Rebuild PD91/92 aggregate accuracy and sensitivity tables."""

import json
from pathlib import Path
from statistics import mean
from .competition import ft, energy


def report(version, start):
    folder = Path(f"reports/pd{version}-v1")
    r, t = [json.loads((folder / (f + ".json")).read_text()) for f in ("run", "timing")]
    lines = [
        f"# PD{version} · {start}–{start+4}",
        "",
        "쌍 15360, 단일 3840. 조건별 쌍 2560. 오판은 쌍 오분류, 오수락은 단일 신호에 분류가 나온 횟수다. 시간은 µs, 에너지는 µJ, 512쌍 스트림 평균이다. CPU는 C 실행 또는 래치 결과 수신이다. 모사 시간은 공통 입력 준비와 참조 RLC 해석을 제외한다. 문턱 대기는 검출당 평균이며 미달은 10 µs다.",
        "",
    ]

    def keys(f, m, cases, s=0):
        return [f"{c}/{i}/{s}/{f}/{m}" for c in cases for i in range(start, start + 5)]

    def total(ks, k):
        return sum(r[i].get(k, 0) for i in ks)

    for title, cases in [("all", ft.CASES)] + [(c, [c]) for c in ft.CASES]:
        lines.extend(
            [
                f"## {title}",
                "",
                "|입력|방식|정답|오판|보류|누락|중복|미달|동시|오수락|CPU|모사|문턱 대기|0.1 W|1 W|10 W|정답당 1 W|",
                "|---|---|" + "---:|" * 15,
            ]
        )
        for f in ("raw", "ref"):
            for m in ("cpu", "max", "race", "free", "fine", "error"):
                ks = keys(f, m, cases)
                costs = [
                    mean(
                        energy(m, r[k], t[k], p, 1 if version == 91 else 3) for k in ks
                    )
                    for p in (0.1, 1, 10)
                ]
                metrics = [
                    total(ks, a)
                    for a in (
                        "correct",
                        "wrong",
                        "held",
                        "missing",
                        "extra",
                        "timeout",
                        "ties",
                    )
                ]
                metrics.append(total(keys(f, m, cases, 1), "wrong"))
                timing = [
                    mean(t[k] if m == "cpu" else t[k][0] for k in ks) / 1000,
                    0 if m == "cpu" else mean(t[k][1] for k in ks) / 1000,
                    total(ks, "wait_ns") / total(ks, "records") / 1000,
                ]
                row = (
                    [f, m]
                    + metrics
                    + [
                        round(x, 3)
                        for x in timing + costs + [costs[1] * len(ks) / metrics[0]]
                    ]
                )
                lines.append("|" + "|".join(map(str, row)) + "|")
        lines.append("")
    lines.append(
        "훈련 데이터 구성 포함 한 번의 학습 시간 %.4f s." % (t["train_ns"] / 1e9)
    )
    for f in ("raw", "ref"):
        flips = sum(total(keys(f, "fine", ft.CASES, s), "flips") for s in (0, 1))
        lines.append(f" {f} 절반 간격 래치 변화 {flips}건.")
    (folder / f"tables-{start}.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    for v, start in [(91, 8701), (92, 8701), (92, 9201)]:
        report(v, start)
