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
    assert "46.25%" in page.inner_text("#metrics")
    assert "47.41%" in page.inner_text("#recheck")
    with page.expect_download() as d:
        page.click("#auditDownload")
    d.value.save_as(out / "Audit.csv")
    audit = (out / "Audit.csv").read_text(encoding="utf-8-sig").splitlines()
    assert len([x for x in audit if x.startswith("current,")]) == 8
    assert audit[-1].split(",")[2] == "12"
    page.click("#balance")
    assert page.input_value("#force") == "24.3"
    page.click("#reset")
    page.fill("#force", "1")
    page.click("form button")
    page.locator("#progress").evaluate(
        "(e)=>{e.value=1000;e.dispatchEvent(new Event('input'))}"
    )
    assert "이탈" in page.inner_text("#state")
    page.click("#reset")
    page.click("#play")
    page.wait_for_function("document.querySelector('#progress').value=='1000'")
    with page.expect_download() as d:
        page.click("#csv")
    assert len(d.value.path().read_text(encoding="utf-8-sig").splitlines()) == 107
    page.fill("#offset", "41")
    assert page.is_disabled("#save")
    page.fill("#offset", "15")
    assert "1.375" in page.inner_text("#loads")
    page.click("#cert")
    assert "10 / 10" in page.inner_text("#checks")
    page.click("#closeCheck")
    page.click("#pin")
    with page.expect_download() as d:
        page.click("#save")
    project = d.value.path()
    assert page.is_disabled("#apply")
    page.fill("#offset", "0")
    page.click("#apply")
    assert "15" in page.inner_text("#table")
    page.fill("#offset", "0")
    page.set_input_files("#file", project)
    page.wait_for_function("document.getElementById('force').value==='15'")
    assert page.input_value("#offset") == "15"
    page.set_input_files("#log", "src/ilgrip/example-synthetic.csv")
    page.wait_for_selector("#ev", state="visible")
    assert "1/2" in page.inner_text("#ev")
    with page.expect_download() as d:
        page.click("#export")
    assert len(d.value.path().read_text().splitlines()) == 4
    page.pdf(
        path=out / "Validation.pdf", prefer_css_page_size=True, print_background=True
    )
    validation = pymupdf.open(out / "Validation.pdf")
    assert "1/2" in validation[0].get_text()
    assert len(validation) == 1
    page.click("#use")
    assert abs(float(page.input_value("#du")) - 15) < 1e-8
    page.click("#restore")
    assert float(page.input_value("#du")) == 20
    page.set_input_files(
        "#file", {"name": "bad.json", "mimeType": "application/json", "buffer": b"{}"}
    )
    page.wait_for_function(
        "document.getElementById('status').innerText.includes('IL-GRIP-02')"
    )
    assert page.input_value("#force") == "15"
    with page.expect_download() as d:
        page.click("#sample")
    sample_file = d.value.path()
    page.set_input_files("#items", sample_file)
    page.wait_for_selector("#grid button")
    assert (
        "4/6" in page.inner_text("#summary")
        and "G2" in page.inner_text("#summary")
        and "G3" not in page.inner_text("#summary")
    )
    page.screenshot(path=out / "batch.png", full_page=True)
    (out / "Items.csv").write_bytes(Path(sample_file).read_bytes())
    with page.expect_download() as d:
        page.click("#batchExport")
    assert len(d.value.path().read_text().splitlines()) == 7
    d.value.save_as(out / "Groups.csv")
    page.locator("#grid button").first.click()
    assert 21 <= float(page.input_value("#force")) <= 28.9
    page.click("#restore")
    page.set_input_files("#items", sample_file)
    page.wait_for_selector("#grid button")
    page.locator("#grid button").nth(4).click()
    assert page.is_disabled("#apply")
    page.click("#restore")
    page.fill("#offset", "0")
    page.click("#apply")
    assert "20.4" in page.inner_text("#forceVal")
    page.select_option("#preset", "2")
    assert page.is_disabled("#apply")
    page.fill("#force", "100")
    page.click("form button")
    assert page.is_disabled("#pdf") and page.inner_text("#warn")
    page.click("#reset")
    assert page.input_value("#offset") == "0"
    page.click("#lang")
    assert page.inner_text("h1") == "Vertical lift study"
    page.pdf(path=out / "English.pdf", prefer_css_page_size=True, print_background=True)
    assert len(pymupdf.open(out / "English.pdf")) == 1
    page.click("#help")
    page.click("#close")
    for width in [390, 1024, 1152, 1366]:
        page.set_viewport_size({"width": width, "height": 768})
        assert page.evaluate("document.body.scrollWidth<=innerWidth"), width
    assert not errors, errors
    b.close()
    print("offline UI OK")
