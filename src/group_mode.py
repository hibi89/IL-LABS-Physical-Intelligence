"""PD78. Matched optimized firmware under PD75 capture and restoration."""

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest.mock import patch
from . import receipt_arm as device
from .profile_reader import Profile, check, main


def exercise(build, mode):
    fw = device.layout(build / ("pd78-direct.elf" if mode == "direct" else "pd78.elf"))

    def select(path):
        check(path.name == ("pd67-direct.elf" if mode == "direct" else "pd71.elf"))
        return fw

    with patch.object(device, "Board", Profile), patch.object(device, "layout", select):
        r, t = device.exercise(build, mode)
    old = json.loads(Path("reports/pd75-v1/run.json").read_text())[mode]
    r["rom"] = len(fw[0][0])
    r["static"] = fw[0][3]
    r["changes"] = {
        k: r[k] - old[k]
        for k in ("arm", "all_cpu", "finish", "observations", "published", "stack")
    }
    r["unchanged"] = {
        k: r[k] == old[k]
        for k in (
            "grade",
            "published",
            "observations",
            "model",
            "digest",
            "end",
            "error",
            "duplicates",
        )
    }
    r["accepted"] = (
        all(r["unchanged"].values())
        and all(r["match"].values())
        and r["static"] + r["stack"] <= 16384
    )
    print(mode, r["accepted"], r["changes"], r["functions"], flush=True)
    return r, t


def study(build):
    result, times = {}, {}
    with ProcessPoolExecutor(3) as pool:
        jobs = {k: pool.submit(exercise, build, k) for k in ("cell", "direct", "cold")}
        for k, j in jobs.items():
            result[k], times[k] = j.result()
    return result, times


if __name__ == "__main__":
    main(study)
