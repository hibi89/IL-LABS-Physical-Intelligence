"""Bundle the self-contained, offline IL TOUCH app. Standard library only."""

from pathlib import Path
import base64, gzip, hashlib
import re
import sys

HERE = Path(__file__).resolve().parent
CORE = (
    "settings",
    "physics",
    "reader",
    "io",
    "study",
    "analysis",
    "windows",
    "retest",
    "batch",
)


def bundle(folder):
    folder = Path(folder)
    folder.mkdir(exist_ok=True, parents=True)
    page = (HERE / "index.html").read_text("utf-8-sig")
    sample = (
        HERE.parents[1] / "tests/data/touch/IntelliMan-windows.csv.gz"
    ).read_bytes()
    if (
        hashlib.sha256(gzip.decompress(sample)).hexdigest()
        != "67a7e1575237ac528800aba6a69c81558f8b56b130e758de079d288b1053eaae"
    ):
        raise ValueError("Unexpected IntelliMan sample. See tests/data/touch/README.md")
    if page.count("<!--windows-data-->") != 1:
        raise ValueError("No sample placeholder")
    page = page.replace(
        "<!--windows-data-->",
        '<script id="windowData" type="application/octet-stream">'
        + base64.b64encode(sample).decode("ascii")
        + "</script>",
    )
    css = "\n".join(
        (HERE / part).read_text("utf-8-sig") for part in ("theme.css", "paper.css")
    )
    page = re.sub(r'<link rel="stylesheet" href="paper.css"\s*/?>', "", page)
    page = re.sub(
        r'<link rel="stylesheet" href="theme.css"\s*/?>',
        lambda m: "<style>\n" + css + "</style>",
        page,
    )

    def inline(match):
        stem = match[1]
        s = (HERE / (stem + ".js")).read_text("utf-8-sig")
        if "</script" in s.lower():
            raise ValueError(stem)
        return (
            "<script"
            + (" data-core" if stem in CORE else "")
            + ">\n"
            + s
            + "\n</script>"
        )

    page = re.sub(r'<script src="(\w+)\.js"></script>', inline, page)
    if (
        re.search(r"<script[^>]* src=", page)
        or 'href="theme.css"' in page
        or page.count("<script data-core>") != len(CORE)
    ):
        raise ValueError("External dependency or incomplete bundle")
    f = folder / "IL-TOUCH.html"
    f.write_text(page, encoding="utf-8", newline="\n")
    return f


if __name__ == "__main__":
    print(bundle(Path(sys.argv[1])))
