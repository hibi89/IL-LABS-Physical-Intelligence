"""Offline buyer walkthrough using only files extracted from the delivery ZIP."""

from pathlib import Path
from tempfile import TemporaryDirectory
import csv, hashlib, json, sys, zipfile
import pymupdf
from playwright.sync_api import sync_playwright

out = Path(sys.argv[1]).resolve()
archive = out / "IL-GRIP-1.0-R3.zip"


def check_pdf(file, words, pages):
    with pymupdf.open(file) as doc:
        assert len(doc) == pages, (file, len(doc))
        text = "".join(p.get_text() for p in doc)
        assert all(w in text for w in words), (file, words, text[:300])
        for pg in doc:
            for block in pg.get_text("blocks"):
                assert (
                    -1 <= block[0]
                    and block[2] <= pg.rect.width + 1
                    and block[3] <= pg.rect.height + 1
                )
        return text


def items(n):
    return (
        "id,mass_kg,mu,area_mm2,limit_kPa,acc_m_s2\r\n"
        + "\r\n".join(
            f"포장 상자-{i:04d},"
            + ("0.5,0.4,400,38,2" if i % 2 else "3,0.18,800,200,2")
            for i in range(1, n + 1)
        )
    ).encode("utf-8-sig")


def upload(p, data):
    p.set_input_files(
        "#items", dict(name="한글 목록.csv", mimeType="text/csv", buffer=data)
    )


def walkthrough(browser, dest, channel):
    page = browser.new_page(viewport={"width": 1280, "height": 720}, offline=True)
    page.set_default_timeout(6000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "request",
        lambda r: (
            errors.append(r.url) if r.url.startswith(("http:", "https:")) else None
        ),
    )
    page.goto((dest / "IL-GRIP.html").as_uri())
    assert "1.0 R3" in page.title()
    assert page.is_visible("#windowGauge")
    assert "하한 미만" in page.inner_text("#gaugeCaption")
    # Approved Picasso layout and gauge for the 15 N carton study.
    assert page.evaluate("""() => {
        const bar = document.querySelector("#windowGauge .rail");
        const band = bar.firstElementChild;
        const style = getComputedStyle(bar);
        const control = document.querySelector("#form").getBoundingClientRect();
        const stage = document.querySelector(".stage").getBoundingClientRect();
        return control.right <= stage.left && stage.right <= bar.getBoundingClientRect().left
            && getComputedStyle(band).backgroundColor === "rgb(255, 131, 63)"
            && getComputedStyle(bar, "::after").backgroundColor === "rgb(23, 32, 42)"
            && Math.abs(parseFloat(style.getPropertyValue("--start")) - 40.8) < 1e-6
            && Math.abs(parseFloat(style.getPropertyValue("--size")) - 17) < 1e-6
            && Math.abs(parseFloat(style.getPropertyValue("--current")) - 30) < 1e-6
            && document.querySelectorAll("#metrics > div").length === 3;
    }""")
    for lang in ("ko", "en"):
        for w in (320, 390, 768, 1024, 1280, 1600):
            page.set_viewport_size({"width": w, "height": 860})
            assert page.evaluate("document.body.scrollWidth <= innerWidth"), (lang,w)
            if w == 390 and lang == "ko":
                page.screenshot(path=out / (channel + "-mobile.png"), full_page=True)
        page.click("#lang")
    page.set_viewport_size({"width": 1280, "height": 720})
    for value, state in (("24.35","설정 간격 불일치"), ("24.3","구간 내"), ("30","상한 초과"), ("15","하한 미만")):
        page.fill("#force",value)
        page.click("#form button[type=submit], #form button.go")
        assert state in page.inner_text("#gaugeCaption"), value
    page.click("#cert")
    assert "10 / 10" in page.inner_text("#checks")
    page.click("#closeCheck")
    page.click("#help")
    assert "24.3" in page.inner_text("#quick")
    page.click("#close")
    page.fill("#force", "999")
    assert all(
        page.is_disabled("#" + k)
        for k in ("play", "apply", "pdf", "save", "csv", "auditDownload")
    )
    page.click("#reset")
    page.fill("#offset", "40")
    assert (
        page.is_visible("#offsetWarn")
        and page.is_disabled("#balance")
        and page.is_disabled("#apply")
    )
    page.fill("#offset", "41")
    assert page.is_disabled("#pdf")
    page.fill("#offset", "0")
    assert page.is_enabled("#apply")
    page.fill("#job", "검토 071 - 가공 공정")
    upload(page, items(5000))
    page.wait_for_function(
        "document.querySelector('#summary').textContent.includes('2500/5000')"
    )
    page.click("#next")
    assert "0021" in page.inner_text("#grid")
    page.fill("#filter", "4999")
    page.locator("#grid button").click()
    assert "4999" in page.inner_text("#sku") and page.is_visible("#batchResult")
    for broken in (
        items(2).replace(b"0002", b"0001"),
        items(2).replace(b"0.5", b"abc"),
        items(2).replace("포장".encode(), b"=test"),
        items(5001),
    ):
        page.evaluate("document.getElementById('status').textContent=''")
        upload(page, broken)
        page.wait_for_function(
            "document.querySelector('#status').innerText.includes('실패')"
        )
        assert "4999" in page.inner_text("#grid")
    with page.expect_download() as dl:
        page.click("#saveBatch")
    project = dl.value.path()
    page.reload()
    page.set_input_files("#file", project)
    page.wait_for_function(
        "document.querySelector('#sku').textContent.includes('4999')"
    )
    assert page.input_value("#job") == "검토 071 - 가공 공정"
    page.select_option("#reason", "blocked")
    assert page.locator("#grid button").count() == 20 and "2500" in page.inner_text(
        "#pageInfo"
    )
    with page.expect_download() as dl:
        page.click("#batchExport")
    raw = dl.value.path().read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(raw.decode("utf-8-sig").splitlines()))
    assert len(rows) == 5001 and rows[-1][0] == "포장 상자-5000"
    # Capture native print requests as PDF rather than opening the OS dialog.
    page.evaluate("window.print=()=>{window.requested=true}")
    page.click("#pdf")
    assert page.evaluate("window.requested")
    page.pdf(
        path=out / (channel + "-study.pdf"),
        prefer_css_page_size=True,
        print_background=True,
    )
    check_pdf(out / (channel + "-study.pdf"), ["포장 상자-4999", "검토 071", "20.4"], 1)
    upload(page, items(31))
    page.wait_for_function(
        "document.querySelector('#summary').innerText.includes('16/31')"
    )
    page.click("#batchPdf")
    page.pdf(
        path=out / (channel + "-list.pdf"),
        prefer_css_page_size=True,
        print_background=True,
    )
    text = check_pdf(
        out / (channel + "-list.pdf"), ["검토 071", "포장 상자-0031", "구동 한도"], 3
    )
    assert all(text.count(f"포장 상자-{i:04d}") == 1 for i in range(1, 32))
    page.select_option("#reason", "ok")
    page.click("#batchPdf")
    page.pdf(path=out / (channel + "-subset.pdf"), prefer_css_page_size=True)
    assert "상자-0002" not in check_pdf(
        out / (channel + "-subset.pdf"), ["16/31", "상자-0031"], 2
    )
    page.click("#lang")
    page.click("#reset")
    assert page.locator("#batchResult").is_hidden()
    page.set_input_files("#log", dest / "01_입력양식" / "example-synthetic.csv")
    page.wait_for_selector("#ev")
    assert "1/2" in page.inner_text("#ev")
    for width in [390, 768, 1024, 1280, 1536]:
        page.set_viewport_size({"width": width, "height": 800})
        assert page.evaluate("document.body.scrollWidth<=innerWidth"), width
    assert not errors, errors
    print(channel, browser.version, "buyer checks OK", flush=True)


with TemporaryDirectory(dir=out, prefix="구매자 검수 ") as temp, zipfile.ZipFile(
    archive
) as z, sync_playwright() as api:
    dest = Path(temp)
    assert z.testzip() is None
    z.extractall(dest)
    for channel in ["chrome", "msedge"]:
        b = api.chromium.launch(channel=channel)
        walkthrough(b, dest, channel)
        b.close()
print("ZIP SHA256", hashlib.sha256(archive.read_bytes()).hexdigest())
