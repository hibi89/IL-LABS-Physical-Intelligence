"""Measure whole runs, including startup and end-of-stream work."""

import argparse, json, tempfile
from pathlib import Path
from .capture_arm import Buffered, Compact, study, load, inputs, material, save, check


def measure(build, versions):
    results = {}
    direct = load(build / "pd29.elf")
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        src = Path(tmp) / "streams"
        material(src)
        streams = inputs(src, direct)[0]
        for v in versions:
            image = load(build / f"pd{v}.elf")
            r = study(
                image,
                direct,
                streams,
                Buffered if v in (31, "33table") else Compact,
                True,
            )
            if v == 31:
                check(
                    {k: x for k, x in r.items() if k != "totals"}
                    == json.loads(Path("reports/pd31-v1/run.json").read_text())
                )
            r["text"] = len(image[1])
            r["sum"] = sum(r["totals"].values())
            print(
                v,
                r["static"],
                r["stack_mark"],
                r["text"],
                r["sum"],
                r["peaks"],
                r["totals"],
                [x["32"]["peak"] for x in r["timings"].values()],
                flush=True,
            )
            results[str(v)] = r
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("build", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = p.parse_args()
    results = measure(a.build, [31, 32])
    if a.out:
        save(a.out, results, {})
    else:
        check(results == json.loads((a.replay / "run.json").read_text()))
