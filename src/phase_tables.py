"""PD108 interval reports; all energies are model supply microjoules."""

from .phase_memory import Path, json
from .hybrid_echo import extra
from .ring_tables import valid
from .field_queue import WAKE


def calc(bs, w, tag):
    name = "iq24" if tag == "shift" else tag

    def n(k):
        return sum(b["a"][k] for b in bs)

    def tot(k, s="base"):
        return sum(b["grid"][s + "/" + w][k] for b in bs)

    def energy(power=0.1, wake=0.5):
        x = tot("front") + tot("active") + tot("idle") + wake * tot("calls")
        return (
            x
            + sum(
                extra(name, b["grid"]["base/" + w], b["candidates"], power) for b in bs
            )
        ) / n("pair")

    for b in bs:
        v = b["grid"]["base/" + w]
        assert abs(extra(name, v, b["candidates"]) - v["extra"]) < 1e-6
    ok = tot("ok")
    return [
        100 * ok / n("pair"),
        100 * n("wrong") / n("pair"),
        100 * n("false") / n("single"),
        n("missing"),
        n("extra"),
        tot("lost"),
        tot("late"),
        tot("lost", "slow"),
        tot("late", "slow"),
        energy(),
        energy() * n("pair") / ok if ok else "-",
        sum(valid(b, w) for b in bs),
        *[energy(wake=x) for x in WAKE],
        energy(0.01),
        energy(0.2),
    ]


def render(data):
    panels = list(data["panels"].values())
    tags = panels[0].keys()
    out = [
        "# PD108 · 에너지 및 분리 성능",
        "",
        "대기는 µs, 비용은 µJ. 정답은 기본 속도에서 1 ms 이내, 오판 및 오수락은 시간 필터 전. 유실 및 지각은 단일 포함. 통과는 양쪽 속도 기준을 만족한 패널 수다.",
    ]

    def row(*vals):
        out.append(
            "|"
            + "|".join(f"{v:.4f}" if isinstance(v, float) else str(v) for v in vals)
            + "|"
        )

    def head(*cols):
        out.append("")
        row(*cols)
        row(*["---"] * len(cols))

    cols = [
        "정답%",
        "오판%",
        "단일 오수락%",
        "미검출",
        "중복 등",
        "유실",
        "지각",
        "느린 유실",
        "느린 지각",
        "쌍당",
        "정답당",
        "통과",
    ]
    summary = {}
    waits = ["520", "300", "0"]
    head("방식", "대기", *cols)
    for tag in tags:
        bs = [b for p in panels for b in p[tag].values()]
        for w in waits:
            x = calc(bs, w, tag)
            summary[tag, w] = x
            row(tag, w, *x[:12])
    out.append("\n## 쌍당 비용 · 기상당 µJ 및 기억 모드당 mW")
    head("방식", "대기", *WAKE, "0.01 mW", "0.20 mW")
    for (tag, w), x in summary.items():
        row(tag, w, *x[12:])
    out.append("\n## 관측한 후보 중 CPU로 전달한 비율 · 단일 포함")
    head(
        "방식",
        "첫 봉우리 수",
        "통과%",
        "둘째 수",
        "통과%",
        "반사 수",
        "통과%",
        "기타 수",
        "통과%",
        "ARM 차이",
    )
    for tag in tags:
        bs = [b for p in panels for b in p[tag].values()]
        vals = []
        for j in range(4):
            a, c = [sum(b["types"][k][j] for b in bs) for k in range(2)]
            vals.extend([a, 100 * c / a if a else "-"])
        row(tag, *vals, sum(b["a"]["diff"] for b in bs))
    for tag in tags:
        out.append("\n## " + tag)
        head("간격", "대기", *cols)
        for gap in panels[0][tag]:
            for w in waits:
                row(gap, w, *calc([p[tag][gap] for p in panels], w, tag)[:12])
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    import sys

    num = sys.argv[1] if len(sys.argv) > 1 else "108"
    root = Path(f"reports/pd{num}-v1")
    (root / "tables.md").write_text(
        render(json.loads((root / "run.json").read_text())).replace(
            "PD108", "PD" + num
        ),
        encoding="utf8",
    )
