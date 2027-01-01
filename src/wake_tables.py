"""Generate routing and energy reports from archived paired trials."""

import json
from pathlib import Path
from statistics import mean
from .shared_trial import energy


def report(v, seeds):
    folder = Path(f"reports/pd{v}-v1")
    r, t = [
        json.loads((folder / (name + ".json")).read_text())
        for name in ("run", "timing")
    ]
    lines = [
        f"# PD{v} · 선택적 판독과 호출 비용",
        "",
        "각 묶음은 쌍 15360건, 단일 3840건이다. 호출·CPU에 보낸 사건·재평가·ADC·에너지는 쌍 512건 스트림 평균이다. 호출은 논리적 기상 요청 수이며 실측 기상 전류는 없다. 최장 지연은 모델 µs, 에너지는 µJ다. noise는 보관 오차 5 mV다. 경로 명칭은 [종합 설명](../pd100-v1/README.md)에 있다.",
        "",
    ]

    def row(x):
        lines.append(
            "|"
            + "|".join(str(round(a, 4)) if isinstance(a, float) else str(a) for a in x)
            + "|"
        )

    if "selected" in r:
        for key, value in r["selected"].items():
            lines.append(f"- {key} → {value}")
    for seed in seeds:
        rr = r[seed]["results"] if v == 98 else r[seed]
        tt = t[seed]["costs"] if v == 98 else t[seed]
        lines += [
            "",
            f"## {seed}",
            "",
            "|경로|정답률 %|오판|보류|단일 오수락|CPU 사건|기상|재평가|ADC|최장 지연|에너지|정답당|",
            "|---|" + "---:|" * 11,
        ]
        for name, d in sorted(rr.items()):
            m = tt[name]
            row(
                [
                    name,
                    d["good"] / 153.6,
                    d["wrong"],
                    d["held"],
                    d["false"],
                    m["used"] / 30,
                    m["calls"] / 30,
                    d.get("again", 0) / 30,
                    m["adc"] / 30,
                    m["latency"],
                    m["energy"],
                    30 * m["energy"] / d["good"],
                ]
            )
        lines += [
            "",
            "|경로|전단|물리 판정|문턱|변환|저장·이동|가중치 유지|CPU 계산|기상|대기|출력|FIFO B|",
            "|---|" + "---:|" * 11,
        ]
        for name, m in sorted(tt.items()):
            row(
                [
                    name,
                    m["front"],
                    m["decision"],
                    m["gate"],
                    m["adc"] / 30000,
                    m["storage"],
                    m.get("weights", 0),
                    m["cpu"],
                    m["calls"] / 300,
                    m["sleep"],
                    m["output"],
                    m["fifo"],
                ]
            )
        lines += [
            "",
            "기본값에서 한 변수씩 변경한 에너지다. 공진기는 모드와 연결 활성 전력, 보관은 아날로그 기록과 유지에 적용한다.",
            "",
            "|경로|기상 0 nJ|10 nJ|1000 nJ|CPU 0.1 W|10 W|공진기 ×0.1|×10|보관 ×5|",
            "|---|" + "---:|" * 8,
        ]
        for name, m in sorted(tt.items()):
            row([name] + m["sensitivity"])
        if v == 98:
            lines += [
                "",
                "기존 연속 입력 대조는 PD96 비용 경계다. 마지막 열은 같은 100 nJ 기상 1회와 신호 16비트 기록을 추가한 하한 예다.",
                "",
                "|기존|정답률 %|오판|단일 오수락|CPU µs|기본 µJ|추가 포함 µJ|",
                "|---|" + "---:|" * 6,
            ]
            for label in ("adaptiveCPU", "adaptiveCal"):
                a = r[seed]["legacy"]
                b = t[seed]["legacy"]
                ks = [k for k in a if k.endswith("/0/" + label)]
                e = mean(energy(a[k], b[k]) for k in ks)
                row(
                    [
                        label,
                        sum(a[k]["correct"] for k in ks) / 153.6,
                        sum(a[k]["wrong"] for k in ks),
                        sum(a[k]["wrong"] for k in a if k.endswith("/1/" + label)),
                        mean(b[k] if label == "adaptiveCPU" else b[k][1] for k in ks)
                        / 1000,
                        e,
                        e + 0.1 + 49152 * 0.0001,
                    ]
                )
            lines += [
                "",
                "|판단망|차이 하한|쌍 수|정답|오판|단일 수|오수락|",
                "|---|" + "---:|" * 6,
            ]
            for name, bins in r[seed]["confidence"].items():
                for lo, values in zip(
                    ["−∞", 0, 0.02, 0.04, 0.06, 0.08, 0.1, 0.12, 0.15, 0.2, 0.3], bins
                ):
                    row([name, lo] + values)
    (folder / "tables.md").write_text("\n".join(lines) + "\n", encoding="utf8")


if __name__ == "__main__":
    report(98, ["10201", "10301"])
    report(99, ["10401", "10501", "10601"])
    report(100, ["10701", "10801"])
