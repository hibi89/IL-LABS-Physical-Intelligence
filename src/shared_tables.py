"""Offline aggregation of archived PD96 runs."""

import json, sys
from pathlib import Path
from statistics import mean
from .shared_trial import energy, ft

folder = Path("reports/pd97-v1" if "--alternate" in sys.argv else "reports/pd96-v2")
report, cost = [
    json.loads((folder / (f + ".json")).read_text()) for f in ("run", "timing")
]
data = report["test"]
timing = cost["test"]
names = sorted(set(k.split("/", 3)[3] for k in data))
lines = [
    "# " + folder.name[:4].upper() + " · 검증 선택과 별도 시험",
    "",
    "통합 및 직렬 각 행은 정답 최다, 오류 제한 내 정답 최다, 오류 제한 및 정답률 95% 이상 최저 비용 순이다.",
    "",
]
for k in ("linked", "serial"):
    lines.append("- " + k + " — " + ", ".join(a or "없음" for a in report[k]))


def row(cols):
    lines.append(
        "|"
        + "|".join(str(round(x, 4)) if isinstance(x, float) else str(x) for x in cols)
        + "|"
    )


lines += [
    "",
    "## 검증",
    "",
    "|망:이득:교환각:마진|정답|오판|단일 오수락|µJ|",
    "|---|---:|---:|---:|---:|",
]
for good, e, label, bad, false in sorted(report["ranking"], reverse=True):
    row([label, good, bad, false, e])
lines += [
    "",
    "## 시험",
    "",
    "쌍 15360건과 단일 3840건. CPU와 모사 µs, 직렬 교정 ms, 에너지 µJ는 512쌍 평균이다. 계산 비용은 CPU 활성 1 W 기본, × 표기는 공진기망과 지속 모드 및 교환 연결 전력 변화다. 기존 대조의 회로 에너지 규칙은 유지한다. 보조 센서 없는 단일 입력은 raw/ 및 g로 시작하는 경로와 adaptive 계열이다. 교정 펌웨어 이름은 PD95와 같다.",
    "",
    "|방법|정답|%|오판|보류|누락|중복|단일 오수락|CPU|모사|직렬 교정|ADC|전송 B|0.1 W|1 W|10 W|0.1×|10×|정답당|",
    "|---|" + "---:|" * 18,
]


def keys(name, s):
    return [k for k in data if k.split("/", 3)[2:] == [str(s), name]]


for name in names:
    ks = keys(name, 0)

    def total(field):
        return sum(data[k].get(field, 0) for k in ks)

    def e(p=1, a=1):
        return mean(energy(data[k], timing[k], p, a) for k in ks)

    v = data[ks[0]]
    cpu = v.get("method") == "cpu"
    firm = "firmware" in v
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
            mean(timing[k] if cpu else timing[k][int(firm)] for k in ks) / 1000,
            0 if cpu or firm else mean(timing[k][1] for k in ks) / 1000,
            total("probes") * 0.64 / 30,
            total("adc") / 30 if firm else (24576 if cpu else 0),
            total("io") / 30 if firm else total("records") / 30 + 49152 * cpu,
            e(0.1),
            e(),
            e(10),
            e(1, 0.1),
            e(1, 10),
            30 * e() / good if good else "—",
        ]
    )
lines += [
    "",
    "## 조건별 정답 / 오판 / 단일 오수락",
    "",
    "각 조건은 쌍 2560건과 단일 640건이다.",
    "",
    "|방법|깨끗함|백색|고정|동기|변동|중단|",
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
lines += [
    "",
    "## 같은 주 센서에 추가한 방해의 RMS 오차 V",
    "",
    "|방법|깨끗함|백색|고정|동기|변동|중단|",
    "|---|" + "---:|" * 6,
]
for name in ["before"] + names:
    ks = keys("adaptiveCPU" if name == "before" else name, 0)
    if "rms" not in data[ks[0]]:
        continue
    row(
        [name]
        + [
            mean(
                data[k]["before" if name == "before" else "rms"]
                for k in ks
                if k.startswith(c + "/")
            )
            for c in ft.CASES
        ]
    )
(folder / "tables.md").write_text("\n".join(lines) + "\n", encoding="utf8")
