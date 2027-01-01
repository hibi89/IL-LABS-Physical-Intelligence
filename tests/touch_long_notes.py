"""Run on the isolated installation copy from touch_install.ps1."""

from pathlib import Path
from playwright.sync_api import sync_playwright
import sys, pymupdf

url, project, out = sys.argv[1:]
with sync_playwright() as w:
    for channel in ["chrome", "msedge"]:
        b = w.chromium.launch(channel=channel)
        p = b.new_page(offline=True)
        p.on("dialog", lambda d: d.accept())
        p.goto(url)
        p.wait_for_selector("#record option", state="attached")
        p.locator("#project").set_input_files(project)
        p.wait_for_selector("#metadata")
        assert p.evaluate(
            "TouchUI.c.data.traces[0].values.length===243&&TouchUI.s.a.rate===null"
        )
        p.fill("#title", "검토시료" * 22)
        p.locator('[data-tab="note"]').click()
        p.fill("#notes", "기록 유지 확인\n" * 190 + "END OF NOTES")
        p.click("#pdf")
        p.wait_for_selector("#previewReport img")
        p.evaluate(
            "async()=>Promise.all([...document.querySelectorAll('#printRoot img')].map(x=>x.decode()))"
        )
        p.click("#done")
        dest = Path(out) / ("long-notes-" + channel + ".pdf")
        p.pdf(path=dest, prefer_css_page_size=True)
        with pymupdf.open(dest) as doc:
            text = "".join(x.get_text() for x in doc)
            assert text.count("기록 유지 확인") == 190 and "END OF NOTES" in text
            assert all(x.get_text().strip() for x in doc)
            assert all(
                0 <= block[0]
                and block[2] <= x.rect.width + 1
                and block[3] <= x.rect.height + 1
                for x in doc
                for block in x.get_text("blocks")
            )
            print(
                "PASS",
                channel,
                "Unicode URI, saved force project and",
                len(doc),
                "page long review",
            )
        b.close()
