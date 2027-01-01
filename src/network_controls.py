"""Generate calibrated baseline costs and reciprocal parameter files."""

from pathlib import Path
import json
from statistics import mean
import numpy as np
from .resonator_cost import energy, methods

base = Path("reports/pd95-v1")
r, t = [json.loads((base / (f + ".json")).read_text()) for f in ("run", "timing")]
lines = [
    "# PD95 · 기존 교정 펌웨어",
    "",
    "여섯 조건, 9601~9605. 쌍 15360건, 단일 3840건. CPU µs, 교정 직렬 ms와 에너지 µJ는 512쌍 평균이다. 에너지 가정은 PD90과 같다.",
    "",
    "|방법|정답|%|오판|보류|누락|중복|단일 오수락|CPU|교정|ADC|B|0.1 W|1 W|10 W|정답당 1 W|",
    "|---|" + "---:|" * 15,
]
for m in methods:
    keys = [k for k in r if k.endswith("/0/" + m)]

    def total(field):
        return sum(r[k][field] for k in keys)

    good = total("correct")
    costs = [mean(energy(m, r[k], t[k], p) for k in keys) for p in (0.1, 1, 10)]
    row = [
        m,
        good,
        good / 153.6,
        total("wrong"),
        total("held"),
        total("missing"),
        total("extra"),
        sum(r[k]["wrong"] for k in r if k.endswith("/1/" + m)),
        mean(t[k][1] for k in keys) / 1000,
        total("probes") * 0.64 / 30,
        total("adc") / 30,
        total("io") / 30,
        *costs,
        costs[1] * 30 / good,
    ]
    lines.append(
        "|"
        + "|".join(str(round(v, 3)) if isinstance(v, float) else str(v) for v in row)
        + "|"
    )
(base / "tables.md").write_text("\n".join(lines) + "\n", encoding="utf8")
models = json.loads(Path("reports/pd94-v1/run.json").read_text())["models"]
for name in ("gate20", "gate14"):
    a = np.asarray(models[name]) * 200000 / (2 * np.pi)
    freq = 200000 + np.diag(a)
    print(name, freq.min(), freq.max(), abs(np.triu(a, 1)).max())
    content = ["i,j,type,hz"]
    for i in range(len(a)):
        content.append(f"{i},{i},natural,{freq[i]:.9f}")
        for j in range(i + 1, len(a)):
            content.append(f"{i},{j},coupling,{a[i,j]:.9f}")
    (base / (name + ".csv")).write_text("\n".join(content) + "\n")
