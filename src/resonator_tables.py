"""Regenerate tables from archived measurements. Run from repo root."""

from statistics import mean
from pathlib import Path
import json
from .resonator_cost import ft, energy, methods

folder = Path("reports/pd90-v1")
r, t = [
    json.loads((folder / (name + ".json")).read_text()) for name in ("run", "timing")
]
old = json.loads(Path("reports/pd89-v1/run.json").read_text())
assert all(v["delta"] == 0 for v in r.values())
lines = [
    "# PD90 · C 판독기 결과와 비용",
    "",
    "각 조건의 쌍 정답 분모는 2560. 마지막 두 열은 여섯 조건을 합친 오분류와 단일 신호 오수락 횟수.",
    "",
    "|방식|깨끗함|백색|고정|동기|변동|중단|오분류|오수락|",
    "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
]


def keys(m, c, s=0):
    return [f"{c}/{i}/{s}/{m}" for i in range(8701, 8706)]


def row(items):
    lines.append("|" + "|".join(map(str, items)) + "|")


for m in methods:
    row(
        [m]
        + [sum(r[k]["correct"] for k in keys(m, c)) for c in ft.CASES]
        + [sum(r[k]["wrong"] for c in ft.CASES for k in keys(m, c, s)) for s in (0, 1)]
    )
lines += [
    "",
    "전처리와 전체 CPU는 µs, 준비와 교정 직렬 대기는 ms, 전송은 B, 에너지는 µJ. 512쌍 스트림 5개 평균이며 성공당은 1 W 가정 합산 에너지를 정답 수로 나눈 값이다.",
]
for c in ft.CASES:
    lines += [
        "",
        f"## {c}",
        "",
        "|방식|전처리|전체 CPU|준비|교정 대기|ADC 수|전송|발열+잔류|0.1 W|1 W|10 W|성공당|",
        "|---|" + "---:|" * 11,
    ]
    for m in methods:
        data = []
        for k in keys(m, c):
            v = r[k]
            data.append(
                [
                    t[k][0] / 1000,
                    t[k][1] / 1000,
                    v["warm"] / 200,
                    v["probes"] * 0.64,
                    v["adc"],
                    v["io"],
                    (v.get("heat_nj", 0) + v.get("stored_nj", 0)) / 1000,
                ]
                + [energy(m, v, t[k], p) for p in (0.1, 1, 10)]
            )
        a = [mean(x) for x in zip(*data)]
        row(
            [m]
            + [round(x, 2) for x in a]
            + [round(a[-2] * 5 / sum(r[k]["correct"] for k in keys(m, c)), 3)]
        )
lines += [
    "",
    "## PD89 · Python 판독기 대조",
    "",
    "|방식|깨끗함|백색|고정|동기|변동|중단|",
    "|---|" + "---:|" * 6,
]
for m in methods[:10]:
    row([m] + [sum(old[k]["correct"] for k in keys(m, c)) for c in ft.CASES])
(folder / "tables.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
