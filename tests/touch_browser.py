"""Offline acceptance tests for a built IL TOUCH file. Drivers are developer tools only."""

import argparse, hashlib, io, json, sys, time, zipfile, csv
from pathlib import Path
import pymupdf
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
HAMMER = ROOT / "tests/data/touch/hammer-force.csv"


def verify_bundle(path):
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        names = set()
        for line in z.read("SHA256SUMS.txt").decode().splitlines():
            h, k = line.split("  ")
            names.add(k)
            assert hashlib.sha256(z.read(k)).hexdigest() == h, k
        assert set(z.namelist()) == names | {"SHA256SUMS.txt"}
        return {k: z.read(k) for k in names}


def test(browser, app, out, full):
    out.mkdir(parents=True, exist_ok=True)
    errors = []
    network = []
    passed = []
    times = {}

    def fresh(viewport=1440):
        p = browser.new_page(
            offline=True,
            viewport={"width": viewport, "height": 970},
            accept_downloads=True,
        )
        p.set_default_timeout(10000)
        p.on("pageerror", lambda e: errors.append(e.stack))
        p.on(
            "request",
            lambda req: (
                network.append(req.url)
                if req.url.startswith(("http:", "https:"))
                else None
            ),
        )
        p.on(
            "console",
            lambda msg: errors.append(msg.text) if msg.type == "error" else None,
        )
        p.on("dialog", lambda box: box.accept())
        p.goto(app.as_uri())
        p.wait_for_selector("#record option", state="attached")
        return p

    p = fresh()
    el = lambda selector: p.locator("#" + selector)
    click = lambda selector: el(selector).click()
    val = lambda expr: p.evaluate("()=>(" + expr + ")")
    fill = lambda k, v: el(k).fill(str(v))
    tab = lambda k: p.locator(f'[data-tab="{k}"]').click()

    def wait(expr, timeout=13):
        t = time.monotonic()
        while not val(expr):
            if time.monotonic() - t > timeout:
                raise AssertionError(
                    [
                        expr,
                        errors,
                        el("banner").text_content(),
                        el("dError").text_content(),
                    ]
                )
            p.wait_for_timeout(35)

    def download(action, name):
        with p.expect_download() as got:
            action()
        item = got.value
        assert not item.failure()
        target = out / name
        item.save_as(target)
        assert target.stat().st_size > 0
        return target

    def print_test(name, expected=2):
        click("pdf")
        p.wait_for_selector("#doPrint")
        digest = val(
            'document.querySelector("#previewReport .digest").textContent.split("　").pop()'
        )
        assert len(digest) == 64
        click("close")
        f = out / (name + ".pdf")
        p.pdf(
            path=f,
            prefer_css_page_size=True,
            print_background=False,
            display_header_footer=False,
        )
        with pymupdf.open(f) as pdf:
            assert len(pdf) == expected, (name, len(pdf))
            assert all(digest in page.get_text().replace("\n", "") for page in pdf)
            assert pdf[0].get_images()
            assert "µs" in pdf[0].get_text() and "ΜS" not in pdf[0].get_text()
            for page in pdf:
                for block in page.get_text("blocks"):
                    assert (
                        block[0] >= 0
                        and block[2] <= page.rect.width + 1
                        and block[3] <= page.rect.height + 1
                    ), (name, block[:4])
            if name == "impact-ko":
                pdf[0].get_pixmap(matrix=pymupdf.Matrix(1.32, 1.32)).save(
                    out / "page-1.png"
                )

    def back():
        p.evaluate("window.scrollTo(0,0)")
        p.wait_for_timeout(100)

    def shot(name):
        p.screenshot(path=out / (name + ".png"), animations="disabled")

    def ok(name):
        assert not errors, errors
        assert not network, network
        passed.append(name)
        print("PASS", name, flush=True)

    def project(data):
        el("project").set_input_files(
            {"name": "review.json", "mimeType": "application/json", "buffer": data}
        )

    def file(key, raw):
        el(key).set_input_files(
            {"name": key + ".csv", "mimeType": "text/csv", "buffer": raw}
        )

    def pack():
        click("csv")
        z = download(lambda: click("bundle"), "dossier.zip")
        click("done")
        entries = verify_bundle(z)
        assert set(entries) >= {
            "project.json",
            "costs.csv",
            "decisions.csv",
            "signal.csv",
            "measurement.csv",
        }
        for k in [n for n in entries if n.endswith(".csv")]:
            reader = csv.reader(io.StringIO(entries[k].decode("utf-8-sig")))
            keys = next(reader)
            assert all(len(r) == len(keys) for r in reader), k
        return entries

    try:
        assert val("TouchUI.s.a.exact===16&&TouchUI.s.b.exact===18")
        assert val(
            'document.querySelectorAll("script[src],link[rel=stylesheet]").length===0'
        )
        assert el("preset").input_value() == ""
        times["initial_ms"] = val("TouchUI.runTime")
        back()
        shot("desktop")
        click("self")
        assert p.locator("#dBody .ok").count() == 8
        click("done")
        click("help")
        assert p.locator(".guide .chapter").count() >= 8
        click("done")
        print_test("impact-ko")
        click("lang")
        print_test("impact-en")
        back()
        shot("desktop-en")
        click("lang")
        ok("offline boot, self-check, two languages, A4 text, hash and chart")
        click("details")
        assert "212.25" in el("dBody").text_content()
        p.locator('tr[data-go="184"]').first.click()
        wait("TouchUI.view.cursor===184")
        click("expand")
        assert "expanded" in el("app").get_attribute("class")
        p.keyboard.press("Escape")
        wait('!document.querySelector("#app").classList.contains("expanded")')
        el("chart").focus()
        p.keyboard.press("ArrowRight")
        wait("TouchUI.view.cursor===185")
        click("truth")
        assert not val("TouchUI.showTruth")
        click("play")
        p.wait_for_timeout(160)
        click("play")
        assert val("TouchUI.view.cursor>185")
        click("truth")
        click("fit")
        click("measure")
        assert el("freq").is_visible()
        fill("mStart", 52)
        fill("mEnd", 80)
        click("mGo")
        assert "29" in el("meterBody").text_content()
        w = download(lambda: click("mCSV"), "window.csv")
        assert b"peakAt" in w.read_bytes()
        d = download(lambda: click("mFFT"), "fft.csv")
        assert len(d.read_text().splitlines()) == 18
        click("mNote")
        wait("TouchUI.c.notes.length>0")
        tab("note")
        assert "FFT" in el("notes").input_value()
        fill("notes", "")
        tab("all")
        el("record").select_option("6")
        click("measure")
        assert "0 nm" in el("meterBody").text_content()
        click("done")
        tab("all")
        el("filter").select_option("false")
        fill("search", "twinE")
        assert p.locator("[data-row]").count() == 4
        click("worst")
        assert val('TouchUI.focus.id==="twinE-1"')
        click("plus")
        click("truth")
        ok("case inspection, playback, measurement CSV, FFT, counterexample, filters")
        view = val("TouchUI.view")
        counts = val("[TouchUI.s.a.exact,TouchUI.s.b.exact]")
        entries = pack()
        assert len(entries["record-metrics.csv"].decode().strip().splitlines()) == 65
        js = download(lambda: click("save"), "impact.json").read_bytes()
        assert js == entries["project.json"]
        p.close()
        p = fresh()
        project(js)
        wait('TouchUI.focus.id==="twinE-1"')
        assert not val("TouchUI.showTruth")
        for key, v in view.items():
            assert val("TouchUI.view")[key] == v, key
        bad = js.replace(b'"seed":7', b'"seed":8')
        project(bad)
        wait('!document.getElementById("banner").hidden')
        assert val("TouchUI.c.source.seed===7")
        click("hideBanner")
        click("truth")
        click("csv")
        image = download(lambda: click("chartPNG"), "graph.png")
        assert image.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
        click("done")
        ok("ZIP integrity, new window recomputation, damaged JSON rejection, chart PNG")
        fill("source-gap", "12")
        assert (
            el("save").is_disabled()
            and el("pdf").is_disabled()
            and el("csv").is_disabled()
        )
        click("run")
        assert val("TouchUI.c.source.gap===150")
        click("undo")
        assert el("source-gap").input_value() == "150"
        fill("source-gap", "125")
        click("run")
        wait("TouchUI.c.source.gap===125")
        click("editReaders")
        click("copyA")
        click("confirmEdit")
        wait('TouchUI.c.b.method==="edge"')
        assert val("TouchUI.s.a.energy===TouchUI.s.b.energy")
        p.locator("#sensorGroup summary").click()
        el("separate").check()
        fill("sensorB-leak", 0)
        click("run")
        wait("TouchUI.c.changeSensor")
        assert val("TouchUI.s.a.energy!==TouchUI.s.b.energy")
        tab("retest")
        assert not el("compareProject").count()
        click("reset")
        wait("TouchUI.c.source.gap===150&&!TouchUI.c.changeSensor")
        tab("cost")
        click("costEdit")
        fill("cost-wakeTime", "10000")
        click("confirmEdit")
        wait("TouchUI.s.a.late>0")
        assert val("TouchUI.s.a.stats.peakQueue>1")
        click("reset")
        wait("!TouchUI.s.a.late")
        ok("dirty guard, invalid input, independent sensor controls, CPU wake queue")

        tab("lot")
        click("lotDemo")
        wait("document.querySelectorAll('#lotTable .lotA').length===3")
        assert val("TouchUI.batch.held===3&&TouchUI.batch.records===96")
        assert val(
            "TouchUI.batch.rows[1].gained===4&&TouchUI.batch.rows.every(x=>x.internal===4)"
        )
        p.evaluate(
            "window.scrollTo(0,document.querySelector('.tabs').getBoundingClientRect().top+window.scrollY-12)"
        )
        shot("batch")
        group = verify_bundle(download(lambda: click("lotZIP"), "batch.zip"))
        sample = download(lambda: click("lotReport"), "batch.html")
        assert group["anonymous.html"] == sample.read_bytes()
        assert (
            b"trial-0" not in sample.read_bytes()
            and b"twinE" not in sample.read_bytes()
        )
        assert b"trial-0" in group["report.html"]
        bpage = browser.new_page(offline=True)
        bpage.goto(sample.resolve().as_uri())
        bpage.pdf(path=out / "batch.pdf", prefer_css_page_size=True)
        with pymupdf.open(out / "batch.pdf") as pdf:
            assert len(pdf) == 1 and "62.5%" in pdf[0].get_text()
        bpage.close()

        def lotfile(name, raw, mime="text/csv"):
            return {"name": name, "mimeType": mime, "buffer": raw}

        stuff = [
            lotfile(k, group[k], "application/json")
            for k in sorted(group)
            if k.startswith("study-")
        ]
        el("lotFiles").set_input_files(stuff)
        assert el("lotOut").is_hidden()
        click("lotRun")
        wait("TouchUI.batch?.records===96")
        assert val("TouchUI.batch.rows[1].b.rate===0.625")
        p.locator(".lotConfig summary").last.click()
        fill("lot-maxExtra", 0)
        click("lotRun")
        wait("TouchUI.batch?.rows[1].issues.includes('maxExtra')")
        p.locator(".lotConfig summary").first.click()
        fill("lot-band", 180000)
        fill("lot-uncertainty", 0)
        single = b"record_id,t_us,channel,value,unit\n" + b"".join(
            f"r,{i},x,{int(i==10)},nm\n".encode() for i in range(50)
        )
        truth = b"record_id,event_id,onset_us,kind\nr,e,10,direct\n"
        broken = b"\xff\xff\xee"
        el("lotFiles").set_input_files(
            [
                lotfile("case.csv", single),
                lotfile("case.events.csv", truth),
                lotfile("bad.csv", broken),
                lotfile("twin.csv", single),
                lotfile("wrong.csv", b"id,t,z\n1,0,1"),
            ]
        )
        click("lotRun")
        wait("TouchUI.batch?.rows.length===4")
        assert val(
            "TouchUI.batch.complete===2&&TouchUI.batch.unscored===1&&TouchUI.batch.rows.filter(x=>x.peer).length===2"
        )
        assert val(
            "TouchUI.batch.rows[0].error.code==='encoding'&&TouchUI.batch.rows[1].b.count===1"
        )
        el("lotScope").select_option("errors")
        assert p.locator("#lotTable .lotA").count() == 2
        export = verify_bundle(download(lambda: click("lotZIP"), "mixed.zip"))
        assert (
            b"case.csv" not in export["anonymous.html"]
            and b"wrong.csv" not in export["anonymous.html"]
        )
        assert (
            b"wrong.csv" in export["summary.csv"]
            and len([k for k in export if k.startswith("study-")]) == 2
        )
        el("lotFiles").set_input_files([lotfile("test.events.csv", truth)])
        click("lotRun")
        wait(
            "!document.querySelector('#banner').hidden&&document.querySelector('#banner').textContent.includes('test.events.csv')"
        )
        click("hideBanner")
        tab("all")
        ok(
            "batch review, anonymous report, repeat detection, partial errors, orphan and fixed settings"
        )
        tab("scan")
        fill("lo", 120)
        fill("hi", 121)
        click("explore")
        p.wait_for_selector("#priority")
        el("guard").check()
        assert not p.locator("[data-adopt]").count()
        fill("lo", 0.105)
        fill("hi", 0.63)
        assert el("downScan").is_disabled() and val("TouchUI.scanned===null")
        click("explore")
        p.wait_for_selector("#priority")
        el("guard").uncheck()
        assert p.locator("[data-adopt]").count() == 33
        el("priority").select_option("mean")
        assert el("guard").is_checked()
        p.locator("#bench").scroll_into_view_if_needed()
        shot("scan")
        first = p.locator("[data-adopt]").first
        first.click()
        wait('TouchUI.tab==="all"')
        assert val(
            "TouchUI.s.b.fp<=TouchUI.s.a.fp&&TouchUI.s.b.miss<=TouchUI.s.a.miss&&TouchUI.s.b.held<=TouchUI.s.a.held"
        )
        tab("matrix")
        click("runMap")
        p.wait_for_selector("[data-cell]")
        assert p.locator("[data-cell]").count() == 45
        p.locator("#bench").scroll_into_view_if_needed()
        shot("map")
        p.locator('[data-cell="1"]').click()
        click("applyCell")
        wait("TouchUI.c.source.gap===120")
        click("reset")
        wait("TouchUI.c.source.gap===150")
        tab("retest")
        fill("altSeed", 7)
        click("otherSeed")
        wait("TouchUI.retest!==null")
        assert val("TouchUI.retest.dups.overlap.every(x=>x)")
        fill("altSeed", 162)
        click("otherSeed")
        wait("TouchUI.retest.c.source.seed===162")
        assert val("TouchUI.retest.dups.overlap.every(x=>!x)")
        p.locator("#bench").scroll_into_view_if_needed()
        shot("retest")
        other = verify_bundle(download(lambda: click("testBundle"), "retest.zip"))
        assert (
            json.loads(other["retest.json"])["payload"]["config"]["source"]["seed"]
            == 162
        )
        el("challenge").set_input_files(
            {"name": "current.json", "mimeType": "application/json", "buffer": js}
        )
        wait("TouchUI.retest.c.source.seed===7")
        assert val("TouchUI.retest.dups.overlap.filter(Boolean).length===32")
        ok(
            "guarded threshold scan, 45 conditions, separate retest, duplicate detection"
        )
        click("import")
        file("signal", entries["signal.csv"])
        click("parse")
        wait("!!TouchUI.c.data")
        assert val("TouchUI.s.b.rate===null")
        click("metadata")
        file("ref", entries["events-reference.csv"])
        click("setMeta")
        wait("!!TouchUI.c.data.traces[0].labels")
        assert val("TouchUI.focus.b.result.status==='limited'")
        click("metadata")
        fill("band", 180000)
        fill("clip", 3)
        fill("uncertainty", 0)
        click("setMeta")
        wait("TouchUI.s.b.count===32")
        assert val("[TouchUI.s.a.exact,TouchUI.s.b.exact]") == counts
        assert val("TouchUI.s.b.saturation===4")
        bad = entries["signal.csv"].replace(b"pair-1,2,", b"pair-1,1,", 1)
        click("import")
        file("signal", bad)
        click("parse")
        wait('!document.querySelector("#dError").hidden')
        assert val("TouchUI.s.b.exact===18")
        click("close")
        click("import")
        el("signal").set_input_files(HAMMER)
        fill("initial", 10)
        click("parse")
        wait('TouchUI.c.data.traces[0].unit==="N"')
        assert val("TouchUI.s.a.rate===null")
        click("measure")
        text = el("meterBody").text_content()
        assert "365.529086" in text and "0.233055" in text
        shot("force-window")
        click("done")
        back()
        shot("force")
        print_test("force")
        click("import")
        file(
            "signal",
            b"time;disp\n"
            + b"\n".join(
                f"{i/1000};{0.001 if i>14 else 0}".encode() for i in range(40)
            ),
        )
        p.wait_for_selector("#tcol")
        el("mult").select_option("1000")
        fill("scale", 1000)
        click("parse")
        wait("TouchUI.c.data.traces[0].channel==='mapped'")
        assert val("TouchUI.focus.ta.dt===1&&TouchUI.focus.ta.values[39]===1")
        ok("blind, incomplete, labelled, damaged, force and mapped sensor CSV")
        p.locator('[data-mode="slip"]').click()
        wait('TouchUI.c.mode==="slip"')
        assert val("TouchUI.s.b.exact===16")
        tab("note")
        click("grip")
        file(
            "items",
            b"id,mass_kg,mu,area_mm2,limit_kPa,acc_m_s2\nbox-7,0.3,0.4,100,50,1\n",
        )
        p.wait_for_selector("#item")
        click("link")
        assert val("TouchUI.c.grip.id==='box-7'")
        fill("title", '<svg onload="window.injection=1">')
        fill("notes", "<b id='danger'>TEST</b>\n한글 OK")
        print_test("review-notes", 3)
        assert not val("!!window.injection||!!document.querySelector('#danger')")
        click("lang")
        tab("all")
        back()
        shot("slip")
        ok("slip, GRIP context, memo appendix and literal user input")
        click("reset")
        wait("!TouchUI.c.title")
        for w in [320, 390, 768, 1024, 1100, 1280, 1920]:
            p.set_viewport_size({"width": w, "height": 890})
            for i in range(2):
                click("lang")
                back()
                assert val("document.documentElement.scrollWidth<=innerWidth+1"), w
                assert val("document.querySelector('#chart').clientWidth>250"), w
                if w == 390:
                    shot("mobile-" + val("TouchUI.lang"))
            if w == 390:
                click("import")
                assert val(
                    "document.querySelector('#dialog').getBoundingClientRect().width<=innerWidth"
                )
                click("close")
        ok("seven viewport sizes 320–1920 in both languages")
        p.set_viewport_size({"width": 1440, "height": 1080})
        click("wOpen")
        sample = download(lambda: click("wTemplate"), "demo-w.csv")
        click("wExample")
        wait("document.querySelectorAll('#wTrace option').length===420")
        assert [x.text_content() for x in p.locator(".wChoice strong").all()] == [
            "51.43%",
            "44.52%",
            "55.71%",
        ]
        p.locator('[data-method="2"]').click()
        p.locator('[data-j="2"][data-k="1"]').click()
        assert p.locator("#wTrace option").count() == 54
        assert (
            "slip" in el("wDetails").text_content()
            and "release" in el("wDetails").text_content()
        )
        shot("intelliman")
        el("wChart").click()
        el("wChart").press("End")
        assert "19,500" in el("wRaw").text_content()
        for n, s in enumerate(["35.46%", "58.33%", "72.79%"]):
            p.locator(f'[data-fold="{n}"]').click()
            assert s in p.locator(".wChoice.active strong").text_content()
        for w in (320, 390, 768, 1024):
            p.set_viewport_size({"width": w, "height": 870})
            assert val(
                "document.getElementById('dBody').scrollWidth<=document.getElementById('dBody').clientWidth+1"
            ), w
        p.set_viewport_size({"width": 1440, "height": 1050})
        click("done")
        click("lang")
        click("wOpen")
        p.locator('[data-fold="-1"]').click()
        p.locator('[data-j="2"][data-k="1"]').click()
        shot("intelliman-other")
        packw = download(lambda: click("wDownload"), "intelliman.zip")
        files = verify_bundle(packw)
        rows = lambda key: list(csv.DictReader(io.StringIO(files[key].decode())))
        evals = rows("predictions.csv")
        assert len(evals) == 1260
        with (ROOT / "reports/touch02/predictions.csv").open(encoding="utf-8") as f:
            expected = {
                (a["window"], a["method"]): (
                    a["predicted"],
                    a["truth"],
                    "fold" + a["block"],
                )
                for a in csv.DictReader(f)
                if a["region"] == "middle"
            }
        assert expected == {
            (a["window_id"], a["method"]): (a["prediction"], a["label"], a["split"])
            for a in evals
        }
        assert "10.5281/zenodo.23949914" in files["README.txt"].decode()
        report = out / "windows-report.html"
        report.write_bytes(files["report.html"])
        new = browser.new_page(offline=True)
        new.on("pageerror", lambda e: errors.append(e.stack))
        new.goto(report.resolve().as_uri())
        assert new.locator("table").count() == 4
        assert "55.71%" in new.locator("body").text_content()
        new.pdf(path=out / "windows-report.pdf", prefer_css_page_size=True)
        with pymupdf.open(out / "windows-report.pdf") as pdf:
            assert len(pdf) == 1 and "55.71%" in pdf[0].get_text()
        new.close()
        click("wHoldout")
        wait("document.querySelectorAll('#wTrace option').length===147")
        model = download(lambda: click("wModelSave"), "fixed.json")
        example_model = model.read_bytes()
        assert example_model == files["fold3-model.json"]
        click("wClear")

        def model_in(data):
            el("wModel").set_input_files(
                {"name": "model.json", "mimeType": "application/json", "buffer": data}
            )

        file("wInput", files["fold3-test.csv"])
        model_in(example_model)
        click("wRun")
        wait("document.querySelectorAll('#wTrace option').length===147")
        assert "72.79%" in el("wResult").text_content()
        held = download(lambda: click("wDownload"), "block3.zip")
        held_rows = list(
            csv.DictReader(io.StringIO(verify_bundle(held)["predictions.csv"].decode()))
        )
        for row in held_rows:
            assert expected[row["window_id"], row["method"]] == (
                row["prediction"],
                row["label"],
                "fold3",
            )
        test = files["fold3-test.csv"]
        for cls in [b"contact", b"release", b"slip"]:
            test = test.replace(b"," + cls + b",", b",,")
        file("wInput", test)
        assert el("wDownload").is_disabled()
        model_in(example_model)
        click("wRun")
        wait("document.querySelector('#wView')&&!document.querySelector('[data-j]')")
        assert all(x.text_content() == "—" for x in p.locator(".wChoice strong").all())
        model_in(example_model.replace(b'"n":40', b'"n":43'))
        file("wInput", test)
        click("wRun")
        wait(
            "!document.querySelector('#dError').hidden&&/integrity|다릅니다/.test(document.querySelector('#dError').textContent)"
        )
        click("wClear")
        raw = sample.read_bytes()
        file("wInput", raw.replace(b",set6,test,", b",set1,test,"))
        click("wRun")
        wait(
            "!document.querySelector('#dError').hidden&&document.querySelector('#dError').textContent.includes('set1')"
        )
        file("wInput", raw)
        click("wRun")
        wait("document.querySelectorAll('#wTrace option').length===12")
        click("wClear")
        click("done")
        click("lang")
        ok(
            "420 real windows, 1,260 out-of-fold answers, fixed replay, blind, reports, group overlap and tampering"
        )
        if full:
            p.set_viewport_size({"width": 1440, "height": 960})
            p.locator('[data-mode="impact"]').click()
            wait("TouchUI.c.mode==='impact'")
            click("import")
            data = "record_id,t_us,channel,value,unit\n" + "".join(
                f"x{i//250},{i%250},x,{int(i%250==120)},nm\n" for i in range(500000)
            )
            file("signal", data.encode())
            start = time.monotonic()
            click("parse")
            wait("TouchUI.s.list.length===2000", 40)
            times["max_csv_ms"] = round((time.monotonic() - start) * 1000)
            assert val("TouchUI.s.b.stats.samples===500000")
            tab("scan")
            fill("steps", 31)
            click("explore")
            el("stop").wait_for(state="visible")
            click("stop")
            wait("!document.querySelector('#dialog').open")
            assert val("TouchUI.s.list.length===2000&&!TouchUI.scanned")
            copy = download(lambda: click("save"), "bulk.json")
            p.close()
            p = fresh()
            project(copy.read_bytes())
            wait("TouchUI.s.list.length===2000", 35)
            assert val("TouchUI.s.a.alarms===2000")
            ok("500,000 samples in 2,000 records, computation abort, bulk restoration")
    finally:
        if errors:
            print("BROWSER ERRORS", errors)
        if not p.is_closed():
            p.close()
    return {
        "browser": browser.version,
        "groups": passed,
        "errors": errors,
        "network_requests": network,
        "illustrative_host_times": times,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("app", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--channel", choices=["chrome", "msedge"], default="chrome")
    ap.add_argument("--full", action="store_true")
    args = ap.parse_args()
    with sync_playwright() as playwright:
        b = playwright.chromium.launch(channel=args.channel, headless=True)
        try:
            result = test(b, args.app.resolve(), args.output, args.full)
        finally:
            b.close()
    (args.output / "results.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf8"
    )
    print(result["illustrative_host_times"])
