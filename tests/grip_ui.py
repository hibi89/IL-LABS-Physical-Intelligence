from playwright.sync_api import sync_playwright
from pathlib import Path
import sys, pymupdf

out = Path(sys.argv[1]).resolve()
with sync_playwright() as api:
    b = api.chromium.launch(channel="chrome")
    page = b.new_page(viewport={"width": 1400, "height": 940}, offline=True)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(3500)
    page.goto((out / "IL-GRIP.html").as_uri())
    print(errors, page.inner_text("#candidate"))
    assert "20.4" in page.inner_text("#candidate")
    page.screenshot(path=out / "preview.png", full_page=True)
    page.pdf(path=out / "Example.pdf", prefer_css_page_size=True, print_background=True)
    doc = pymupdf.open(out / "Example.pdf")
    print("PDF pages", len(doc))
    assert len(doc) == 1 and "20.4" in doc[0].get_text()
    page.click("#play")
    page.wait_for_function("document.querySelector('#progress').value=='1000'")
    with page.expect_download() as d:
        page.click("#csv")
    assert len(d.value.path().read_text(encoding="utf-8-sig").splitlines()) == 106
    page.click("#apply")
    assert "20.4" in page.inner_text("#forceVal")
    page.select_option("#preset", "2")
    assert page.is_disabled("#apply")
    page.fill("#force", "100")
    page.click("form button")
    assert page.is_disabled("#pdf") and page.inner_text("#warn")
    page.click("#reset")
    page.click("#lang")
    assert page.inner_text("h1") == "Vertical lift study"
    page.click("#help")
    page.click("#close")
    for width in [390, 1024, 1152, 1366]:
        page.set_viewport_size({"width": width, "height": 768})
        assert page.evaluate("document.body.scrollWidth<=innerWidth"), width
    assert not errors, errors
    b.close()
    print("offline UI OK")
