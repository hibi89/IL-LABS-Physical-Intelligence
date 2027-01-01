"""Open an extracted customer package offline and reconcile every shipped example."""

from pathlib import Path, PurePosixPath
from importlib.metadata import version
import argparse, csv, hashlib, json, io, math, zipfile, time, re
import pymupdf
from playwright.sync_api import sync_playwright
from touch_browser import verify_bundle, test


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def unpack(archive, dest):
    origin = archive.with_suffix(".zip.sha256")
    assert digest(archive) == origin.read_text(encoding="utf8").strip().split()[0]
    dest = dest.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    name = archive.stem
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        assert z.testzip() is None
        assert len(set(k.casefold() for k in names)) == len(names)
        assert sum(f.file_size for f in z.infolist()) < (150 << 20)
        for k in names:
            item = PurePosixPath(k)
            assert not item.is_absolute() and ".." not in item.parts
            assert (
                item.parts[0] == name
                and len(item.parts) <= 3
                and all(re.fullmatch(r"[a-zA-Z_0-9.-]+", a) for a in item.parts)
            )
            target = (dest / Path(*item.parts)).resolve()
            assert dest in target.parents
            target.parent.mkdir(exist_ok=True, parents=True)
            if target.exists():
                assert target.read_bytes() == z.read(k)
            else:
                target.write_bytes(z.read(k))
    folder = dest / name
    files = {
        p.relative_to(folder).as_posix(): p for p in folder.rglob("*") if p.is_file()
    }
    sums = files.pop("SHA256SUMS.txt").read_text(encoding="utf8")
    assert dict(
        (k, h) for h, k in (line.split("  ") for line in sums.splitlines())
    ) == {k: digest(v) for k, v in files.items()}
    for key, v in files.items():
        if v.suffix == ".zip":
            verify_bundle(v)
        if v.suffix in [".txt", ".csv", ".json", ".html"]:
            raw = v.read_text(encoding="utf-8-sig")
            assert (
                "file:///" not in raw.lower()
                and ":\\Users\\" not in raw
                and "Codex-Results" not in raw
            )
        if v.suffix == ".pdf":
            with pymupdf.open(v) as pdf:
                count = 30 if v.name == "IL-TOUCH-Guide.pdf" else 2
                assert len(pdf) == count, (v.name, len(pdf))
                for sheet in pdf:
                    assert sheet.get_text().strip()
                    for link in sheet.get_links():
                        assert not link.get("file") and "file://" not in link.get(
                            "uri", ""
                        )
                    for block in sheet.get_text("blocks"):
                        assert (
                            block[0] >= 0
                            and block[2] <= sheet.rect.width + 1
                            and block[3] <= sheet.rect.height + 1
                        )
    print(
        "PASS entire ZIP, all file and nested digests, PDF extents and link targets",
        flush=True,
    )
    return folder, len(files) + 1


def fixtures(browser, folder):
    p = browser.new_page(
        offline=True, viewport={"width": 1440, "height": 950}, accept_downloads=True
    )
    p.set_default_timeout(18000)
    errors = []
    p.on("pageerror", lambda e: errors.append(e.stack))
    p.on("dialog", lambda d: d.accept())
    p.on(
        "console", lambda m: errors.append(m.text[:200]) if m.type == "error" else None
    )
    p.on(
        "request",
        lambda req: (
            errors.append(req.url) if req.url.startswith(("https:", "http:")) else None
        ),
    )

    def calc(expr):
        return p.evaluate("()=>(" + expr + ")")

    def wait(expr):
        before = time.monotonic()
        while not calc(expr):
            if time.monotonic() - before > 18:
                raise AssertionError(
                    [
                        expr,
                        errors,
                        p.locator("#banner").inner_text(),
                        p.locator("#dError").inner_text(),
                    ]
                )
            p.wait_for_timeout(25)

    def click(k):
        p.click("#" + k)

    def open_project(name):
        f = folder / "01_Projects" / (name + ".json")
        p.evaluate("window.prevStudy=TouchUI.s")
        p.locator("#project").set_input_files(f)
        wait("window.prevStudy!==TouchUI.s")
        obj = json.loads(calc("TouchUI.snapshot()"))
        assert json.loads(f.read_bytes()) == obj, name
        return obj["sha256"]

    p.goto((folder / "IL-TOUCH.html").as_uri())
    p.wait_for_selector("#record option", state="attached")
    expected = list(
        csv.DictReader(
            (folder / "05_Results/expected.csv")
            .read_text(encoding="utf-8")
            .splitlines()
        )
    )
    assert len(expected) == 14
    times = {}
    for k in range(0, len(expected), 2):
        name = expected[k]["project"]
        sig = open_project(name)
        for i, which in enumerate("ab"):
            row = expected[k + i]
            assert row["reader"] == which.upper() and sig == row["sha256"]
            metrics = calc(
                "((x)=>[x.all,x.count,x.count?x.exact:null,x.count?x.fp:null,x.count?x.miss:null,x.held,x.stats.wakes,x.mean])(TouchUI.s."
                + which
                + ")"
            )
            for actual, raw in zip(metrics, list(row.values())[3:], strict=True):
                if raw == "":
                    assert actual is None
                else:
                    assert math.isclose(actual, float(raw), abs_tol=1e-10)
    assert len(list((folder / "01_Projects").glob("*.json"))) == 7
    open_project("impact")
    p.locator('[data-tab="lot"]').click()
    p.locator("#lotFiles").set_input_files(sorted((folder / "04_Batch").glob("*.json")))
    t = time.perf_counter()
    click("lotRun")
    wait("TouchUI.batch?.records===96")
    times["batch_3files_96records_ms"] = round(1000 * (time.perf_counter() - t))
    assert calc("TouchUI.batch.rows.every(x=>x.internal===4)&&TouchUI.batch.held===3")
    base = folder / "02_CSV"
    for stem, meta, n, exact in [
        ("impact", ["180000", "0", "3"], 8, [4, 4]),
        ("slip", ["79.57747154594767", "0", ""], 5, [3, 4]),
    ]:
        click("import")
        p.locator("#signal").set_input_files(base / (stem + ".csv"))
        p.locator("#ref").set_input_files(base / (stem + ".events.csv"))
        for key, value in zip(["band", "uncertainty", "clip"], meta, strict=True):
            p.fill("#" + key, value)
        click("parse")
        wait("TouchUI.c.data?.name==='" + stem + ".csv'")
        assert calc("TouchUI.s.a.count") == n
        assert calc("[TouchUI.s.a.exact,TouchUI.s.b.exact]") == exact
    click("wOpen")
    win = folder / "03_Windows"
    for key, n, fit in [
        ("IntelliMan-folds.csv", 420, True),
        ("IntelliMan-windows.csv", 147, True),
        ("IntelliMan-blind.csv", 147, False),
        ("practice.csv", 12, True),
    ]:
        p.locator("#wInput").set_input_files(win / key)
        if not fit:
            p.locator("#wModel").set_input_files(win / "IntelliMan-model.json")
        t = time.perf_counter()
        click("wRun")
        wait(f"document.querySelectorAll('#wTrace option').length==={n}")
        times[key] = round(1000 * (time.perf_counter() - t))
        if n == 420:
            assert "55.71%" in p.locator("#wResult").text_content()
        if n == 147 and fit:
            assert "72.79%" in p.locator("#wResult").text_content()
        if not fit:
            assert not p.locator("[data-j]").count()
        click("wClear")
    click("done")
    p.goto((folder / "IL-TOUCH-Guide.html").as_uri())
    assert p.locator(".page").count() == 30
    assert calc("[...document.images].every(x=>x.complete&&x.naturalWidth>100)")
    p.locator("#ko1 header a").click()
    assert p.url.endswith("#en1")
    for name in ["classification", "batch-without-ids"]:
        p.goto((folder / ("05_Results/" + name + ".html")).as_uri())
        assert p.locator("table").count()
    assert not errors, errors
    p.close()
    print(
        "PASS shipped sessions, signal pairs, model, blind inference, batch, HTML guides and reports",
        flush=True,
    )
    return times


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("archive", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--channel", choices=["chrome", "msedge"], required=True)
    p.add_argument("--fixtures-only", action="store_true")
    a = p.parse_args()
    folder, n = unpack(a.archive.resolve(), a.out / "unpacked")
    out = a.out / "browser"
    out.mkdir(parents=True, exist_ok=True)
    result = {
        "channel": a.channel,
        "app_sha256": digest(folder / "IL-TOUCH.html"),
        "archive_sha256": digest(a.archive),
        "package_files": n,
        "driver": version("playwright"),
    }
    with sync_playwright() as pw:
        b = pw.chromium.launch(channel=a.channel, headless=True)
        try:
            result["example_times_ms"] = fixtures(b, folder)
            if not a.fixtures_only:
                result.update(test(b, folder / "IL-TOUCH.html", out, True))
        finally:
            b.close()
    (a.out / "result.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf8", newline="\n"
    )
    print(json.dumps(result, indent=2))
