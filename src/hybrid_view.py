"""Offline PD110 viewer. Embed only the panel counters used for comparison."""

from pathlib import Path
import json
from .hybrid_echo import ALL
from .phase_memory import MODES, LONG
from .ring_tables import valid


def summarize(data):
    result = {}
    for panel in data["panels"].values():
        for tag, rows in panel.items():
            m = ALL[tag][0] if tag in ALL else MODES.get(tag, LONG.get(tag, 0))
            for gap, b in rows.items():
                a = b["a"]
                for key, v in b["grid"].items():
                    speed, w = key.split("/")
                    t = (
                        result.setdefault(key, {})
                        .setdefault(tag, {})
                        .setdefault(gap, [0] * 10)
                    )
                    values = [
                        v["ok"],
                        a["wrong"],
                        a["false"],
                        v["lost"],
                        v["late"],
                        int(valid(b, w)),
                        v["active"] + v["idle"] + v["front"] + v["extra"],
                        v["calls"],
                        v["ms"] * m,
                        a["pair"],
                    ]
                    for i, j in enumerate(values):
                        t[i] += j
    return result


if __name__ == "__main__":
    import sys

    number = sys.argv[1] if len(sys.argv) > 1 else "110"
    root = Path(f"reports/pd{number}-v1")
    data = json.loads((root / "run.json").read_text())
    page = Path("src/hybrid_view.html").read_text(encoding="utf8")
    page = page.replace("PD110", "PD" + number).replace(
        "__PANELS__", str(len(data["panels"]))
    )
    (root / "compare.html").write_text(
        page.replace(
            "__RESULTS__", json.dumps(summarize(data), separators=(",", ":"))
        ).replace("__PICK__", data["selected"]),
        encoding="utf8",
    )
