"""PD112/113 aggregation, independent cost check and offline comparison."""

import json
from pathlib import Path
from .mech_trial import price, WAKE, valid, selected
from .mech_sensor import probes, motion, np


def summarize(data):
    out = {}
    for panel in data["panels"].values():
        for tag, gaps in panel.items():
            for gap, b in gaps.items():
                a = b["a"]
                for key, v in b["grid"].items():
                    assert abs(price(tag, v, b["candidates"]) - v["extra"]) < 1e-6
                    t = (
                        out.setdefault(key, {})
                        .setdefault(tag, {})
                        .setdefault(gap, [0] * 14)
                    )
                    counts = [
                        v["ok"],
                        a["wrong"],
                        a["false"],
                        v["lost"],
                        v["late"],
                        int(valid(b, key.split("/")[1])),
                        v["active"] + v["idle"] + v["front"] + v["extra"],
                        v["calls"],
                        (
                            v["ms"]
                            if not tag.startswith("mode_")
                            and tag not in ("original", "single", "frozen")
                            else 0
                        ),
                        a["pair"],
                        a["missing"],
                        a["held"],
                        a["extra"],
                        a["diff"],
                    ]
                    for j, n in enumerate(counts):
                        t[j] += n
    return out


def aggregate(table, tag, w, gaps=None):
    def values(s):
        items = table[f"{s}/{w}"][tag]
        return np.sum(
            [v for g, v in items.items() if gaps is None or g in gaps], axis=0
        )

    ok, err, false, lost, late, passed, e, calls, ms, n, miss, held, dup, diff = values(
        "base"
    )
    slow = values("slow")

    def cost(wake=0.5, p=0.05):
        return (e + wake * calls + ms * (p - 0.05)) / n

    return [
        100 * ok / n,
        100 * err / n,
        400 * false / n,
        int(miss),
        int(held),
        int(dup),
        int(lost),
        int(late),
        int(slow[3]),
        int(slow[4]),
        cost(),
        cost() * n / ok if ok else "—",
        int(passed),
        int(diff),
        *[cost(k) for k in WAKE],
        cost(p=0),
        cost(p=0.2),
    ]


def tables(table, num):
    out = [
        f"# PD{num} · 간격 및 비용",
        "",
        "기본 속도에서 기한 내 정답과 입력 쌍당·정답당 에너지(µJ). 오판·단일 오수락은 시간 필터 전 입력 100건당 횟수로 중복 시 100을 넘을 수 있다. 유실·지각은 단일 포함, 통과는 두 속도 모두 만족한 패널 수. 대기 520/300/0은 4건/3건/즉시 기상과 짝지은 µs다.",
    ]

    def row(*vals):
        out.append(
            "|"
            + "|".join(f"{x:.4f}" if isinstance(x, float) else str(x) for x in vals)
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
        "보류",
        "중복 등",
        "유실",
        "지각",
        "느린 유실",
        "느린 지각",
        "쌍당",
        "정답당",
        "통과",
        "ARM 차이",
    ]
    tags = table["base/300"]
    waits = (300, 520, 0)
    head("구조", "대기", *cols)
    for t in tags:
        for w in waits:
            row(t, w, *aggregate(table, t, w)[:14])
    out.append("\n## 쌍당 비용 · 기상당 µJ와 차동 읽기 전력")
    head("구조", "대기", *WAKE, "0 mW", "0.2 mW")
    for t in tags:
        for w in waits:
            row(t, w, *aggregate(table, t, w)[14:])
    for t in tags:
        out.append("\n## " + t)
        head("간격", "대기", *cols)
        for g in tags[t]:
            for w in waits:
                row(g, w, *aggregate(table, t, w, [g])[:14])
    return "\n".join(out) + "\n"


def demo():
    d = probes()[1]
    z = np.zeros_like(d)
    results = {}
    for tag, row in selected().items():
        q = tuple(row["q"])
        path = tag.split("-")[0]
        results[tag] = dict(
            d=motion(q, d, z, path)[:36].round(6).tolist(),
            e=motion(q, z, d, path)[:36].round(6).tolist(),
            **row,
        )
    return dict(input=d[:36].round(6).tolist(), rows=results)


if __name__ == "__main__":
    reports = {}
    for num in (112, 113, 114):
        root = Path(f"reports/pd{num}-v1")
        t = summarize(json.loads((root / "run.json").read_text()))
        reports[str(num)] = t
        (root / "tables.md").write_text(tables(t, num), encoding="utf8")
    template = Path("src/mech_view.html").read_text(encoding="utf8")
    (Path("reports/pd113-v1") / "compare.html").write_text(
        template.replace(
            "__DATA__", json.dumps(reports, separators=(",", ":"))
        ).replace("__DEMO__", json.dumps(demo())),
        encoding="utf8",
    )
