"""Aggregate the archived PD93/94 runs without retraining."""

from pathlib import Path
from statistics import mean
import json
from .coupled_trial import energy
from .competition import ft


def report(version):
    folder = Path(f"reports/pd{version}-v1")
    r, t = [json.loads((folder / (f + ".json")).read_text()) for f in ("run", "timing")]
    lines = [
        f"# PD{version} · 검증과 시험",
        "",
        "검증 선택 순서 — 최고 정답, 두 오류율 1% 이하에서 최고 정답, 두 오류율 1% 이하와 정답률 95% 이상에서 최소 비용.",
        "",
        " / ".join(x or "없음" for x in r["selected"]),
        "",
        "|검증 후보|정답|오판|단일 오수락|µJ|",
        "|---|---:|---:|---:|---:|",
    ]

    def row(a):
        lines.append(
            "|"
            + "|".join(str(round(x, 3)) if isinstance(x, float) else str(x) for x in a)
            + "|"
        )

    for a, b, c, d, e in sorted(r["ranking"], reverse=True):
        row([c, a, d, e, b])
    lines += [
        "",
        "학습과 입력 생성 시간(초) — "
        + ", ".join(f"{k} {v/1e9:.2f}" for k, v in t.items() if isinstance(v, int)),
        "",
        "시험은 쌍 15360건과 단일 3840건이다. 정확도 분모는 보류와 누락을 포함한 쌍 전체다. CPU와 모사는 µs, 에너지는 µJ이며 512쌍 평균이다. CPU는 C 전체 또는 결과 복사다. 경쟁 모사는 탭 준비를 제외한다. 0.1×·10×는 결합망 노드 및 링크 활성 전력만 바꾼다. CPU는 기본 1 W다.",
    ]
    for start, data in r.items():
        if not start.isnumeric():
            continue
        names = sorted(set(k.split("/", 3)[3] for k in data))
        lines += [
            "",
            f"## {start}",
            "",
            "|경로|정답|%|오판|보류|누락|중복|단일 오수락|CPU|모사|0.1×|기본|10×|CPU 0.1 W|CPU 10 W|정답당|",
            "|---|" + "---:|" * 15,
        ]

        def keys(name, s):
            return [k for k in data if k.split("/", 3)[2:] == [str(s), name]]

        for name in names:
            ks = keys(name, 0)

            def total(a):
                return sum(data[k][a] for k in ks)

            def cost(scale, power):
                return mean(energy(data[k], t[start][k], scale, power) for k in ks)

            cpu = name.endswith("/cpu")
            good = total("correct")
            row(
                [
                    name,
                    good,
                    good / 153.6,
                    total("wrong"),
                    total("held"),
                    total("missing"),
                    total("extra"),
                    sum(data[k]["wrong"] for k in keys(name, 1)),
                    mean(t[start][k] if cpu else t[start][k][0] for k in ks) / 1000,
                    0 if cpu else mean(t[start][k][1] for k in ks) / 1000,
                    cost(0.1, 1),
                    cost(1, 1),
                    cost(10, 1),
                    cost(1, 0.1),
                    cost(1, 10),
                    cost(1, 1) * len(ks) / good if good else "—",
                ]
            )
        lines += [
            "",
            "조건별 정답 / 오판 / 단일 오수락. 각 조건의 분모는 쌍 2560건과 단일 640건이다.",
            "",
            "|경로|깨끗함|백색|고정|동기|변동|중단|",
            "|---|" + "---:|" * 6,
        ]
        for name in names:

            def metric(c, s, k):
                return sum(data[j][k] for j in keys(name, s) if j.startswith(c + "/"))

            row(
                [name]
                + [
                    " / ".join(
                        str(metric(c, s, k))
                        for s, k in [(0, "correct"), (0, "wrong"), (1, "wrong")]
                    )
                    for c in ft.CASES
                ]
            )
    (folder / "tables.md").write_text("\n".join(lines) + "\n", encoding="utf8")


if __name__ == "__main__":
    for version in (93, 94):
        report(version)
