"""Build PD76 from a fresh acquisition, with no external timing profile in the app."""

import argparse, json, tempfile, zipfile
from pathlib import Path
from .pack_replay import modules
from .receipt_arm import run_device, setup, load, layout, delays, EMPTY, check
from .session_arm import digest


def package(build, dest, lanes=False):
    files = modules("lane_app" if lanes else "device_app")
    timing = json.loads(Path("reports/pd57-v1/timing.json").read_text())
    report = "pd81-v1" if lanes else "pd75-v1"
    baseline = json.loads((Path("reports") / report / "run.json").read_text())["cold"]
    fw = layout(build / ("pd81.elf" if lanes else "pd71.elf"))
    images = (load(build / "pd65-240.elf"), load(build / "pd74.elf"))
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        folder = Path(tmp)
        _, sources, _, _ = setup(build, folder)
        path = folder / "cold.pi"
        r, _, _ = run_device(
            path, fw, images, EMPTY, sources, delays(timing, True, 3, 2), 0
        )
        check(all(v == baseline[k] for k, v in r.items()))
        files["cold.pi"] = path.read_bytes()
    (rom, *addresses), symbols = fw
    cfg = dict(
        model=r["model"],
        media=r["media"],
        finish=r["finish"] - delays(timing, True, 3, 2)[1][-1],
        layout=addresses,
        symbols=symbols,
    )
    files["reader.bin"] = rom
    for key, (pc, code) in zip(("input", "output"), images):
        files[key + ".bin"] = code
        cfg[key] = pc
    files["board.json"] = json.dumps(cfg, sort_keys=True).encode()
    with zipfile.ZipFile(dest, "x") as z:
        for key in sorted(files):
            z.writestr(
                zipfile.ZipInfo(key),
                files[key],
                compress_type=zipfile.ZIP_DEFLATED,
                compresslevel=9,
            )
    print(dest.stat().st_size, digest(dest.read_bytes()))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("build", type=Path)
    p.add_argument("dest", type=Path)
    a = p.parse_args()
    package(a.build, a.dest)
