"""Offline acceptance. Args: directory with Holmes fixtures, GRIP zip, TOUCH zip, output, browser."""
from pathlib import Path
import csv, io, sys, zipfile, json, time
import pymupdf
from playwright.sync_api import sync_playwright

fixtures, grip, touch, out = map(Path,sys.argv[1:5])
out.mkdir(exist_ok=True,parents=True)
errors=[]
def start(b,z,app):
    with zipfile.ZipFile(z) as kit:
        assert kit.testzip() is None
        kit.extractall(out)
    p=b.new_page(offline=True,viewport=dict(width=1440,height=1030))
    p.on("pageerror",lambda e: errors.append(e.stack))
    p.on("dialog",lambda d:d.accept())
    p.set_default_timeout(9000)
    p.goto(next(out.rglob(app+".html")).resolve().as_uri())
    p.evaluate("window.print=()=>{}")
    return p

def save(p,btn,file):
    with p.expect_download() as d: p.click("#"+btn)
    d.value.save_as(out/file)
    return (out/file).read_bytes()

def paper(p,btn,file):
    p.click("#"+btn)
    p.pdf(path=out/file,prefer_css_page_size=True,print_background=True)
    with pymupdf.open(out/file) as doc:
        assert len(doc)==1,(file,len(doc))
        return doc[0].get_text().replace(" ","").replace("\n","")

def inp(p,sel,raw):
    p.set_input_files("#"+sel,dict(name="input.csv",mimeType="text/csv",buffer=raw.encode()))

def bench(b):
    p=start(b,grip,"IL-GRIP")
    p.set_input_files("#file",fixtures/"boundary.json")
    p.wait_for_function("p.force===11.81")
    text=(fixtures/"test-boundary.csv").read_text(encoding="utf-8-sig")
    for val,inside in [("11.81",True),("11.80",False),("11.82",True),("30.39",True),("30.40",True),("30.41",False),("11.815",False)]:
        p.evaluate("document.getElementById('ev').textContent=''")
        inp(p,"log",text.replace("11.81",val))
        p.wait_for_function("document.querySelector('#ev').textContent.length>0")
        expected="1/3" if inside else "(0건)"
        t=p.inner_text("#ev")
        assert expected in t,(val,t)
        rows=list(csv.DictReader(io.StringIO(save(p,"export",val+".csv").decode("utf-8-sig"))))
        assert len(rows)==3 and all(int(x["inside_window"])==inside for x in rows)
        if val=="11.81": assert sum(int(x["miss_slip"]) for x in rows)==1
        if val in ("11.81","11.80"):
            result=paper(p,"pdf",val+".pdf")
            assert expected in result,(val,result[-400:])
    inp(p,"log",(out/"01_입력양식/example-synthetic.csv").read_text(encoding="utf-8-sig").replace("example","renamed"))
    p.wait_for_function("document.querySelector('#ev').textContent.includes('합성 예시')")
    print("G1 boundaries and G3 renamed evidence pass")
    p.set_input_files("#file",out/"01_입력양식/changeover.json")
    p.wait_for_function("p.force===18")
    for file,n,groups in [("common",2,1),("split",3,2),("blocked",4,2)]:
        p.set_input_files("#items",out/("01_입력양식/"+file+".csv"))
        p.wait_for_function(f"batchData?.rows.length==={n}")
        t=p.inner_text("#decision")
        print(t[:120])
        assert ("공통 가능" in t.splitlines()[0])==(n==2)
        assert p.evaluate("batchData.groups.length")==groups
        if n==3:
            p.locator("#decision").screenshot(path=out/"decision.png")
        rows=list(csv.DictReader(io.StringIO(save(p,"batchExport",file+"-results.csv").decode("utf-8-sig"))))
        assert len(rows)==n and sum(row["result"]=="ok" for row in rows)==min(n,3)
        if n==2: assert "17.72" in t and "20 N" in t
        result=paper(p,"decisionPdf",file+".pdf")
        assert "Carton" in result and ("Bulk" in result)==(n==4)
    for count in [2,3]:
        lines=["id,mass_kg,mu,area_mm2,limit_kPa,acc_m_s2","Film,0.25,0.5,500,13,2","Foam,0.5,0.5,500,19,2","Glass,0.8,0.5,500,28,2"]
        raw="\n".join(lines[:count+1])
        (out/f"fresh{count}.csv").write_text(raw)
        inp(p,"items",raw)
        p.wait_for_function(f"batchData.rows[0].id==='Film' && batchData.rows.length==={count}")
        assert p.evaluate("batchData.groups.length")==count-1
        report=paper(p,"decisionPdf",f"fresh{count}.pdf")
        assert "Film" in report and (("Glass" in report)==(count==3))
        assert ("11.81" in report if count==2 else "18.9" in report)
    p.close()

def signal(b):
    p=start(b,touch,"IL-TOUCH")
    p.wait_for_selector("#record option",state="attached")
    p.click("#wOpen")
    p.set_input_files("#wInput",fixtures/"offset.csv")
    p.click("#wRun")
    p.wait_for_selector("#wView")
    assert "centered_match" in p.inner_text("#wResult")
    with zipfile.ZipFile(io.BytesIO(save(p,"wDownload","offset.zip"))) as kit:
        rows=list(csv.DictReader(io.StringIO(kit.read("review.csv").decode("utf-8-sig"))))
        assert len(rows)==18 and all(r["status"]=="centered_match" for r in rows)
        assert all(r["total_scored"]=="0" for r in csv.DictReader(io.StringIO(kit.read("confusion.csv").decode("utf-8-sig"))))
        assert "centered_match" in kit.read("report.html").decode()
    p.click("#wExample")
    p.wait_for_selector("#wTrace option:nth-child(420)", state="attached")
    p.locator('[data-method="2"]').click()
    p.locator('[data-j="2"][data-k="1"]').click()
    assert p.locator("#wTrace option").count()==54
    p.locator("#wView").screenshot(path=out/"trace.png")
    p.locator("#wResult .scroll").first.screenshot(path=out/"scores.png")
    with zipfile.ZipFile(io.BytesIO(save(p,"wDownload","review.zip"))) as kit:
        rows=list(csv.DictReader(io.StringIO(kit.read("review.csv").decode("utf-8-sig"))))
        lda=[r for r in rows if r["method"]=="lda"]
        assert len(rows)==1260 and len(lda)==420
        assert sum(r["status"]=="hit" for r in lda)==234
        assert sum(r["missed_class"]=="slip" for r in lda)==79
        assert sum(r["false_positive_class"]=="slip" for r in lda)==38
    p.click("#done")
    p.click("#import")
    inp(p,"signal","record_id,t_us,channel,value,unit\n"+"".join(f"wave,{i*1000},s,{(-1)**i},N\n" for i in range(256)))
    p.fill("#initial","0.5")
    p.click("#parse")
    p.wait_for_selector("#dialog",state="hidden")
    p.click("#measure")
    meter=p.inner_text("#meterBody")
    assert "Nyquist 500" in meter and "496.094" in meter,meter[-500:]
    print("T1 excluded 6. LDA 234/420, slip misses 79, extras 38.")
    p.close()

with sync_playwright() as pw:
    browser=pw.chromium.launch(channel=sys.argv[5])
    try:
        bench(browser)
        signal(browser)
        assert not errors,errors
    finally:
        browser.close()
