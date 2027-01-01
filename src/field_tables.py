"""Render PD103-105 model summaries from saved runs."""

import json
from pathlib import Path
from .field_queue import WAKE, cost


def render(panels, wait):
    out = []

    def row(*items):
        out.append(
            "|"
            + "|".join(f"{i:.4f}" if isinstance(i, float) else str(i) for i in items)
            + "|"
        )

    def header(*cols):
        out.append("")
        row(*cols)
        row(*(["---"] * len(cols)))

    for seed, panel in panels.items():
        out.append(f"\n### {seed} · 판정과 시간\n")
        header(
            "간격 µs",
            "정답/3840",
            "오판",
            "보류",
            "미검출",
            "단일 오수락/960",
            "정밀",
            "ARM 차이",
            "느린 최대 µs",
            "유실",
            "지각",
            "통과",
        )
        for p, b in panel.items():
            a = b["accuracy"]
            n, s = [b["grid"][f"{m}/{wait}/4"] for m in ("base", "slow")]
            valid = (
                all(
                    v["ok"] >= 0.95 * a["pair"] and not (v["lost"] or v["late"])
                    for v in [n, s]
                )
                and a["wrong"] <= 0.01 * a["pair"]
                and a["false"] <= 0.01 * a["single"]
            )
            row(
                p,
                a["correct"],
                a["wrong"],
                a["held"],
                a["missing"],
                a["false"],
                a["second"],
                a["diff"],
                s["max"],
                s["lost"],
                s["late"],
                "O" if valid else "X",
            )
    for mode in ("base", "slow"):
        out.append(f"\n### {mode} · 쌍당 µJ\n")
        header("간격 µs", "즉시 Stop2 @0.5", "즉시 Sleep", "손익분기 µJ/회", *WAKE)
        for p in panel:
            rows = [b[p]["grid"] for b in panels.values()]

            def val(k, key):
                return sum(g[f"{mode}/{k}"][key] for g in rows)

            def energy(k, w):
                return (
                    sum(
                        cost(g[f"{mode}/{k}"], "L" if k == "0/0" else "D", w)
                        for g in rows
                    )
                    / len(rows)
                )

            k = f"{wait}/4"
            light = energy("0/0", 0.03)
            row(
                p,
                energy("0/1", 0.5),
                light,
                (light - energy(k, 0)) * 7680 / val(k, "calls"),
                *[energy(k, w) for w in WAKE],
            )
    return "\n".join(out)


for num in (103, 104, 105):
    root = Path(f"reports/pd{num}-v1")
    data = json.loads((root / "run.json").read_text())
    runs = {"base": data} if num == 103 else {k: v["panels"] for k, v in data.items()}
    wait = 520 if num == 105 else 550
    text = f"# PD{num} · {wait} µs 또는 4건\n\n정답은 시간 필터 전, 통과는 두 속도의 기한 내 정답 기준 포함. 유실·지각은 느린 조건에서 단일 포함. 비용은 두 패널의 쌍 입력만 합산. 마지막 7열은 기상당 µJ별 묶음 처리 비용.\n"
    for name, panels in runs.items():
        text += f"\n## {name}\n" + render(panels, wait) + "\n"
    (root / "tables.md").write_text(text, encoding="utf8")
