"""Build a deterministic replay package without shipping third-party libraries."""

import argparse, ast, json, tempfile, zipfile
from pathlib import Path
from .early_arm import observe
from .session_arm import check, load, setup, digest


def modules(entry="replay_app"):
    paths = {}
    todo = [entry]
    while todo:
        name = todo.pop()
        path = "src/" + name + ".py"
        if path in paths:
            continue
        code = Path(path).read_text(encoding="utf8").replace("\r\n", "\n")
        paths[path] = code.encode()
        for node in ast.walk(ast.parse(code)):
            if isinstance(node, ast.ImportFrom) and node.level == 1:
                if node.module:
                    todo.append(node.module)
                else:
                    todo.extend(alias.name for alias in node.names)
    paths["src/__init__.py"] = b""
    paths["__main__.py"] = (
        f"from src.{entry} import main\nraise SystemExit(main())\n".encode()
    )
    paths["src/embedded/basis.h"] = (
        Path("src/embedded/basis.h").read_text(encoding="utf8").encode()
    )
    return paths


def package(build, dest):
    files = modules()
    timing = json.loads(Path("reports/pd57-v1/timing.json").read_text())
    image = load(build / "pd65-240.elf")
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        folder = Path(tmp)
        _, sources, base, truth = setup(build, folder)
        path, fw, r, _, _ = observe(
            build, folder, sources, base, truth, timing, image, "cold"
        )
        check(
            r
            == {
                k: v
                for k, v in json.loads(Path("reports/pd71-v1/run.json").read_text())[
                    "cold"
                ].items()
                if k not in ("fixed", "timed")
            }
        )
        files["cold.pi"] = path.read_bytes()
        (rom, *layout), symbols = fw
        files["rom.bin"] = rom
        files["board.json"] = json.dumps(
            dict(layout=layout, symbols=symbols, model=r["model"], media=r["media"]),
            sort_keys=True,
        ).encode()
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
