"""Seller companion check, independent of the packaged application."""

from pathlib import Path
from playwright.sync_api import sync_playwright
import sys, pymupdf

path = Path(sys.argv[1]).resolve()
out = Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
with sync_playwright() as w:
    for name in ("chrome", "msedge"):
        b = w.chromium.launch(channel=name)
        p = b.new_page(offline=True, viewport={"width": 1280, "height": 1120})
        errors = []
        p.on("pageerror", lambda x: errors.append(str(x)))
        p.on(
            "request",
            lambda r: (
                errors.append(r.url) if r.url.startswith(("https:", "http:")) else None
            ),
        )
        p.goto(path.as_uri())
        el = lambda k: p.locator("#" + k)
        text = lambda k: el(k).text_content()
        fill = lambda k, x: el(k).fill(str(x))
        assert text("need") == "—" and text("sample") == ""
        el("example").click()
        assert (
            text("need") == "21.8시간"
            and text("delta") == "35"
            and text("break") == "9.34개월"
            and "가정" in text("sample")
        )
        p.screenshot(path=out / (name + ".png"), full_page=True)
        dest = out / (name + ".pdf")
        p.pdf(path=dest, print_background=True, prefer_css_page_size=True)
        with pymupdf.open(dest) as pdf:
            assert len(pdf) == 1, (len(pdf), pdf[-1].get_text()[:120])
            assert "9.34개월" in pdf[0].get_text() and "가정 예시" in pdf[0].get_text()
        fill("runs", 0)
        assert text("break") == "—" and "수 없" in text("reading")
        fill("runs", 4)
        fill("b1", 60)
        assert text("delta") == "0" and text("break") == "—"
        fill("b1", 65)
        assert text("delta") == "-5" and text("break") == "—"
        fill("cost", -1)
        assert "범위" in text("reading")
        el("reset").click()
        assert text("sample") == "" and text("delta") == "—"
        for k, x in zip(
            ["cost", "runs", "setup", "a0", "b0", "a1", "b1", "a2", "b2", "a3", "b3"],
            [50000, 4, 0, 60, 30, 0, 0, 0, 0, 0, 0],
            strict=True,
        ):
            fill(k, x)
        assert (
            text("need") == "19.8시간"
            and text("net") == "2시간"
            and text("break") == "9.9개월"
        )
        for k in ["q1", "q2", "q3"]:
            el(k).check()
        assert "세 항목" in text("gate")
        for width in [320, 390, 768, 1440]:
            p.set_viewport_size({"width": width, "height": 900})
            assert p.evaluate(
                "document.documentElement.scrollWidth<=innerWidth+1"
            ), width
        assert not errors, errors
        print(
            "PASS",
            name,
            "blank, setup, nonpositive, invalid, manual entry, mobile and one-page print",
        )
        b.close()
