"""Offline PD-21 station demonstration and reproducible Python zipapp."""

import sys, tempfile, runpy, json, zipfile
from pathlib import Path


def demo(root):
    from .change_test import trial, record
    from .station import open_db, results, ingest, train, version, restore
    from .wide import labels, check
    from .reflection import score
    import numpy as np

    dbpath = root / "station.db"
    db = open_db(dbpath)

    def create(name, seed, kind, single):
        raw, y, measure = trial(seed, single, kind)
        _, info, log = record(raw, measure)
        path = root / (name + ".q12")
        probe = root / (name + ".probes")
        path.write_bytes(np.asarray(raw, dtype="<i2").tobytes())
        probe.write_bytes(log)
        return path, probe, y, info

    try:
        data = []
        for name, seed in [("fit", 1701), ("check", 1702)]:
            path, probe, y, _ = create(name, seed, "known", False)
            ingest(db, name, path, adaptive=True, probe_log=probe)
            truth = labels(results(db, name), y)
            (root / (name + ".json")).write_text(json.dumps(truth))
            data.append(truth)
        v = train(db, "fit", "check", *data)
        print("PD-21  |  합성 진동  |  현장 학습 모델", v)
        output = []
        for name, kind, single in [
            ("known", "known", False),
            ("new", "unknown", False),
            ("single", "unknown", True),
        ]:
            path, probe, y, info = create(name, 2704, kind, single)
            ingest(db, name, path, adaptive=True, probe_log=probe)
            rows = results(db, name)
            stats = score(rows, y, single)
            if name == "new":
                ingest(
                    db, "resume", path, info["changes"][1][0] - 1, True, probe_log=probe
                )
                restore(db, 0)
                db.close()
                db = open_db(dbpath)
                check(version(db) == 0)
                ingest(db, "resume", path, adaptive=True, probe_log=probe)
                check(stats == score(results(db, "resume"), y, single))
                restore(db, v)
            output.append(dict(name=name, requests=len(info["changes"]), **stats))
            print(
                name,
                len(y),
                "건  |  오판",
                len(stats["wrong"]),
                "  보류",
                len(stats["review"]),
                "  누락",
                stats["missing"],
                "  중복",
                stats["extra"],
                "  교정",
                len(info["changes"]),
            )
        (root / "summary.json").write_text(json.dumps(output))
        print("이전 모델 복원 및 중단 재개 검증 통과")
        return output
    finally:
        db.close()


def package(target):
    root = Path(__file__).parent
    modules = "accelerate adapt calibration change_test charge device drift echo live lookup mount on_demand overlap portable profiles pulse reflection station stream sweep transition trigger wide".split()
    with zipfile.ZipFile(target, "x") as z:

        def add(name, text):
            z.writestr(
                zipfile.ZipInfo(name),
                text.encode("utf8"),
                compress_type=zipfile.ZIP_DEFLATED,
            )

        add("__main__.py", "from src.portable import main\nmain()\n")
        add("src/__init__.py", "")
        for name in sorted(modules):
            add(
                "src/" + name + ".py",
                (root / (name + ".py")).read_text(encoding="utf8"),
            )


def main():
    if len(sys.argv) == 1:
        with tempfile.TemporaryDirectory() as tmp:
            demo(Path(tmp))
    elif sys.argv[1] == "demo" and len(sys.argv) == 3:
        root = Path(sys.argv[2])
        root.mkdir(parents=True, exist_ok=False)
        demo(root)
    elif sys.argv[1] == "build" and len(sys.argv) == 3 and Path(__file__).is_file():
        package(Path(sys.argv[2]))
    else:
        runpy.run_module("src.station", run_name="__main__")


if __name__ == "__main__":
    main()
