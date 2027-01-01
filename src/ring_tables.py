"""Regenerate interval and power tables for PD106."""

import json
from pathlib import Path
from .field_queue import WAKE


def energy(v, wake=0.5, power=0.1):
    return (
        v["front"]
        + v["active"]
        + v["idle"]
        + wake * v["calls"]
        + v.get("gate", 0.0)
        + (power * v["ms"] + 0.09 if v["replica"] else 0.0)
    )


def valid(b, w):
    a = b["a"]
    return (
        a["wrong"] <= 38
        and a["false"] <= 9
        and all(
            v["ok"] >= 3648 and v["lost"] == v["late"] == 0
            for v in [b["grid"][s + "/" + w] for s in ("base", "slow")]
        )
    )


def stats(bs, w):
    def n(key):
        return sum(b["a"][key] for b in bs)

    def grid(s):
        return [b["grid"][s + "/" + w] for b in bs]

    def e(wake=0.5, power=0.1):
        return sum(energy(v, wake, power) for v in grid("base")) / n("pair")

    good = sum(v["ok"] for v in grid("base"))
    assert not n("diff")
    return [
        100 * good / n("pair"),
        100 * n("wrong") / n("pair"),
        100 * n("false") / n("single"),
        n("missing"),
        n("extra"),
        n("held"),
        sum(v["lost"] for v in grid("slow")),
        sum(v["late"] for v in grid("slow")),
        e(),
        e() * n("pair") / good,
        sum(valid(b, w) for b in bs),
        *[e(x) for x in WAKE],
        e(power=0.02),
        e(power=0.5),
    ]


def render(data):
    waits = ["520", "300", "150", "0"] if "early" in data else ["520", "300", "0"]
    panels = list(data["panels"].values())
    lines = [
        "# PD106 · 두 패널 합계",
        "",
        "시간은 µs, 에너지는 µJ. 정답률은 기본 속도 기한 내 기준. 오판 및 오수락은 시간 필터 전. 유실과 지각은 느린 속도의 단일 포함 건수. 통과는 두 속도 모두 만족한 패널 수다.",
    ]

    def row(*vals):
        lines.append(
            "|"
            + "|".join(f"{v:.4f}" if isinstance(v, float) else str(v) for v in vals)
            + "|"
        )

    def head(*cols):
        lines.append("")
        row(*cols)
        row(*["---"] * len(cols))

    cols = [
        "정답%",
        "오판%",
        "단일 오수락%",
        "미검출",
        "중복 등",
        "보류",
        "유실",
        "지각",
        "쌍당",
        "정답당",
        "통과",
    ]
    head("입력-방법", "대기", *cols)
    summary = {}
    for tag in panels[0]:
        for w in waits:
            x = stats([b for p in panels for b in p[tag].values()], w)
            summary[tag, w] = x
            row(tag, w, *x[:11])
    lines.append("\n## 쌍당 에너지 · 기상당 µJ와 상쇄 전력 mW\n")
    head("입력-방법", "대기", *WAKE, "0.02 mW @0.5", "0.50 mW @0.5")
    for (tag, w), x in summary.items():
        row(tag, w, *x[11:])
    for tag in panels[0]:
        lines.append("\n## " + tag)
        head("간격", "대기", *cols)
        for gap in panels[0][tag]:
            for w in waits:
                row(gap, w, *stats([p[tag][gap] for p in panels], w)[:11])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    import sys

    number = sys.argv[1] if len(sys.argv) > 1 else "106"
    root = Path(f"reports/pd{number}-v1")
    (root / "tables.md").write_text(
        render(json.loads((root / "run.json").read_text())).replace(
            "PD106", "PD" + number
        ),
        encoding="utf8",
    )
