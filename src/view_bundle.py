"""Export a local, self-contained comparison of two complete PD59 acquisitions."""

import argparse, json, struct, tempfile
from pathlib import Path
from .bundle import Replay, require

KEY = bytes.fromhex("57000000000000000000000000000001")


def compare(folder):
    expected = json.loads(Path("reports/pd59-v1/run.json").read_text())
    with (folder / "cell.pi").open("rb") as a, (folder / "direct.pi").open("rb") as b:
        cell = Replay(a, KEY)
        ref = Replay(b, KEY)
        require(
            cell.complete
            and ref.complete
            and cell.first == ref.first == 2
            and ref.meta == cell.meta
        )
        require(
            len(cell.rows) == 640
            and cell.rows.keys() == ref.rows.keys()
            and not ref.raw
        )
        signals = {}
        for s in (2, 3):
            values = []
            for i in range(cell.saved[s]):
                frame = cell.fetch(s, i)
                require(frame == ref.fetch(s, i))
                values.extend(struct.unpack("<64h", frame[:128]))
            signals[s] = values
        rows = []
        for key, row in sorted(cell.rows.items()):
            direct = ref.rows[key]
            require(row[:3] == direct[:3])
            if row[8] >= 0:
                require(
                    struct.pack("<5i", row[5], *row[8:])
                    == cell.raw[(key[0], row[1] + 1)]
                )
            rows.append([key[0], *row, direct[6]])
        for mode in ("cell", "direct"):
            require(
                json.loads((folder / (mode + ".json")).read_text())
                == expected["joint_" + mode + "_48"]
            )
        return dict(rows=rows, signals=signals)


def export(folder, path):
    payload = compare(folder)
    html = Path(__file__).with_name("bundle_view.html").read_text(encoding="utf8")
    with path.open("x", encoding="utf8") as f:
        f.write(html.replace("__PAYLOAD__", json.dumps(payload, separators=(",", ":"))))


def generate(build, folder):
    from .bundle_arm import setup, run
    from .bundle_cost import clock

    _, sources, base, truth = setup(build, folder)
    timing = json.loads(Path("reports/pd57-v1/timing.json").read_text())
    sample, trace, opening = clock(timing["cell"]["joint"], False, False)
    for name in ("cell", "direct"):
        r, _ = run(folder, build, sources, base, truth, name, sample, trace)
        r.update(opening=opening, finish=r["elapsed"] + opening)
        (folder / (name + ".json")).write_text(json.dumps(r))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--build", type=Path)
    g.add_argument("--folder", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.build:
        with tempfile.TemporaryDirectory(dir="..") as tmp:
            generate(args.build, Path(tmp))
            export(Path(tmp), args.out)
    else:
        export(args.folder, args.out)
