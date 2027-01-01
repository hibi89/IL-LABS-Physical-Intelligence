"""TOUCH03. Compare repeat operations on identical synthetic files, offline.
These are user-interface automation timings, never measurements of human time.
"""

import argparse
from pathlib import Path
import subprocess, hashlib, csv, json, time, math, io
from playwright.sync_api import sync_playwright
from touch_browser import verify_bundle

ROOT = Path(__file__).resolve().parents[1]
JS = r"""
const T=require("./src/iltouch/node.cjs");
const {readFileSync:read,writeFileSync:write}=require("node:fs");
const {join}=require("node:path");
const [job,folder,dest]=process.argv.slice(1);
const stat=(s)=>["a","b"].map(k=>["all","count","exact","fp","miss","held","p95","mean"].map(x=>s[k][x]));
(async()=>{
 const rows={};
 const begin=performance.now();
 for(let i=0;i<24;i++){
   const id=String(i+1).padStart(3,"0"),file="run-"+id;
   const signal=join(folder,file+".csv"),events=join(folder,file+".events.csv"),project=join(dest,file+".json");
   if(job==="generate"){
     const c=T.sample();
     Object.assign(c.source,{runs:1,seed:8001+i,gap:120+5*(i%13)});
     c.sensorA.leak=[0,50,100][i%3];
     const s=T.study(c);write(signal,T.tracesCSV(s));write(events,T.labelsCSV(s));
   }else if(job==="measure"){
     const c=T.sample(),x=read(signal,"utf8"),ref=read(events,"utf8");
     const d=T.toData(x,ref,{name:file+".csv",band:180000,uncertainty:0,clip:3});
     c.data=d.data;c.data.signalHash=await T.sha(x);c.data.referenceHash=await T.sha(ref);
     const s=T.study(c);rows[file]=stat(s);
     write(project,await T.save(c,{index:0,lang:"ko",start:1,end:1140,cursor:185,truth:true}));
   }else if(job==="restore"){
     const p=await T.restore(read(project,"utf8")),c=p.config;
     if(c.data.name!==file+".csv" || c.data.signalHash!==await T.sha(read(signal,"utf8")) ||
        c.data.referenceHash!==await T.sha(read(events,"utf8")) ||
        JSON.stringify(T.spec(c))!==JSON.stringify(T.spec(T.sample())))throw Error("Session mismatch "+file);
     rows[file]=stat(T.study(c));
   }
 }
 if(job==="measure")write(join(dest,"metrics.json"),JSON.stringify(rows));
 process.stdout.write(JSON.stringify({duration:performance.now()-begin,rows}))
})().catch(e=>{console.error(e);process.exitCode=1})
"""


def node(job, ins, dest):
    return json.loads(
        subprocess.check_output(["node", "-e", JS, job, str(ins), str(dest)], cwd=ROOT)
    )


def read_table(t):
    return list(csv.DictReader(io.StringIO(t.decode("utf8"))))


def eq(actual, ref):
    assert actual.keys() == ref.keys()
    for k in actual:
        for left, right in zip(actual[k], ref[k], strict=True):
            for i, (x, y) in enumerate(zip(left, right, strict=True)):
                if i < 6:
                    assert x == y, (k, i, x, y)
                else:
                    assert x == y or math.isclose(
                        float(x), float(y), abs_tol=1e-9, rel_tol=1e-9
                    ), (k, i, x, y)


def run(browser, app, ins, dest, mode):
    p = browser.new_page(
        offline=True, viewport={"width": 1440, "height": 1000}, accept_downloads=True
    )
    errors = []
    p.set_default_timeout(25000)
    p.on("pageerror", lambda e: errors.append(e.stack))
    p.on(
        "request",
        lambda r: (
            errors.append(r.url) if r.url.startswith(("https:", "http:")) else None
        ),
    )
    p.on(
        "console", lambda m: errors.append(m.text[:200]) if m.type == "error" else None
    )
    p.on("dialog", lambda d: d.accept())
    p.goto(app.as_uri())
    p.wait_for_selector("#record option", state="attached")

    def wait(expr):
        before = time.monotonic()
        while not p.evaluate("()=>Boolean(" + expr + ")"):
            if time.monotonic() - before > 25:
                raise RuntimeError([expr, errors, p.locator("#dError").text_content()])
            p.wait_for_timeout(10)

    def put(name, items):
        p.locator("#" + name).set_input_files(items)

    def meta(prefix):
        for key, value in [("band", "180000"), ("uncertainty", "0"), ("clip", "3")]:
            p.fill("#" + prefix + key, value)

    def archive(id, k):
        with p.expect_download() as dl:
            p.click("#" + id)
        assert not dl.value.failure()
        dl.value.save_as(dest / (k + ".zip"))

    def stats(x):
        return p.evaluate(
            """key=>['a','b'].map(k=>['all','count','exact','fp','miss','held','p95','mean'].map(v=>TouchUI.s[k][v]))""",
            x,
        )

    inp = sorted(ins.glob("*.csv"))
    keys = [f"run-{i:03}" for i in range(1, 25)]
    rows = {}
    start = time.perf_counter_ns()
    if mode == "separate":
        for i, k in enumerate(keys):
            if i:
                p.click("#done")
            p.click("#import")
            put("signal", ins / (k + ".csv"))
            put("ref", ins / (k + ".events.csv"))
            meta("")
            p.click("#parse")
            wait("TouchUI.c.data?.name==='" + k + ".csv'")
            rows[k] = stats(k)
            p.click("#csv")
            archive("bundle", k)
    else:
        p.locator('[data-tab="lot"]').click()
        p.locator(".lotConfig summary").first.click()
        meta("lot-")
        put("lotFiles", inp)
        p.click("#lotRun")
        wait("TouchUI.batch?.rows.length===24")
        assert p.evaluate(
            "TouchUI.batch.complete===24&&TouchUI.batch.records===192&&!TouchUI.batch.unscored"
        )
        rows = p.evaluate(
            """()=>Object.fromEntries(TouchUI.batch.rows.map(r=>[r.name.slice(0,-4),['a','b'].map(k=>['all','count','exact','fp','miss','held','p95','mean'].map(v=>r[k][v]))]))"""
        )
        archive("lotZIP", "all")
    duration = (time.perf_counter_ns() - start) / 1e6
    assert not errors, errors
    p.close()
    if mode == "separate":
        for k in keys:
            results = verify_bundle(dest / (k + ".zip"))
            (dest / (k + ".json")).write_bytes(results["project.json"])
            metrics = read_table(results["record-metrics.csv"])
            for i, r in enumerate("AB"):
                case = [v for v in metrics if v["reader"] == r]
                assert (
                    len(case) == 8
                    and sum(t["status"] == "ok" for t in case) == rows[k][i][2]
                )
    else:
        results = verify_bundle(dest / "all.zip")
        summary = read_table(results["summary.csv"])
        assert len(summary) == 48
        for x in read_table(results["files.csv"]):
            k = x["input"].removesuffix(".csv")
            (dest / (k + ".json")).write_bytes(results[x["archive_item"]])
        for x in summary:
            k = x["file"].removesuffix(".csv")
            cols = [
                "n",
                "graded",
                "exact",
                "extra",
                "miss_incl_late",
                "held",
                "p95_us",
                "estimated_uJ_per_record",
            ]
            for name, y in zip(cols, rows[k]["AB".index(x["reader"])], strict=True):
                assert math.isclose(float(x[name]), y, abs_tol=1e-9, rel_tol=1e-9)
    eq(node("restore", ins, dest)["rows"], rows)
    return duration, rows


def compare(app, out):
    out.mkdir(exist_ok=False, parents=True)
    ins = out / "inputs"
    ins.mkdir()
    node("generate", ins, out)
    h = hashlib.sha256()
    for f in sorted(ins.iterdir()):
        h.update(f.read_bytes())
    results = {
        "app_sha256": hashlib.sha256(app.read_bytes()).hexdigest(),
        "input_digest_sorted_by_filename": h.hexdigest(),
        "studies": 24,
        "records": 192,
        "samples": 218880,
        "epochs": [],
        "checks": "24 studies x 2 readers x 8 metrics per run; all exported projects re-opened and recomputed",
    }
    baseline = None
    for i in range(2):
        dest = out / ("direct-" + str(i + 1))
        dest.mkdir()
        v = node("measure", ins, dest)
        eq(v["rows"], node("restore", ins, dest)["rows"])
        if baseline is None:
            baseline = v["rows"]
        eq(v["rows"], baseline)
        result = {
            "path": "node",
            "version": subprocess.check_output(["node", "-v"]).decode().strip(),
            "iteration": i + 1,
            "ms": round(v["duration"], 2),
        }
        results["epochs"].append(result)
        print(result, flush=True)
    with sync_playwright() as pw:
        for name in ("chrome", "msedge"):
            browser = pw.chromium.launch(channel=name, headless=True)
            try:
                for i, modes in enumerate(
                    [("separate", "batch"), ("batch", "separate")], 1
                ):
                    for mode in modes:
                        dest = out / f"{name}-{i}-{mode}"
                        dest.mkdir()
                        duration, rows = run(browser, app, ins, dest, mode)
                        eq(rows, baseline)
                        result = {
                            "path": mode,
                            "browser": name,
                            "version": browser.version,
                            "iteration": i,
                            "ms": round(duration, 2),
                        }
                        results["epochs"].append(result)
                        print(result, flush=True)
            finally:
                browser.close()
    (out / "times.json").write_text(
        json.dumps(results, indent=2) + "\n", encoding="utf8", newline="\n"
    )
    with (out / "common.csv").open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            [
                "input",
                "reader",
                "records",
                "graded",
                "exact",
                "extras",
                "misses_including_late",
                "holds",
                "p95_us",
                "estimated_uJ_per_record",
            ]
        )
        for k, metrics in baseline.items():
            for label, row in zip("AB", metrics, strict=True):
                w.writerow([k, label, *row])
    print("PASS 240 saved projects with common metrics", flush=True)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("app", type=Path)
    a.add_argument("out", type=Path)
    v = a.parse_args()
    compare(v.app.resolve(), v.out.resolve())
