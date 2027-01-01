"""Create the IL TOUCH offline customer kit from the built HTML and installer.
All fixtures are produced by public UI operations or by the bundled functions.
The release directory must be dedicated to this build. Build tools stay outside.
"""

from pathlib import Path
import argparse, csv, hashlib, io, json, zipfile
from playwright.sync_api import sync_playwright
import pymupdf
from handbook import DATA, CREDIT, PAPER, HAMMER, TERMS, CC0, make_guide, view, ready


def put(path, text):
    path.parent.mkdir(exist_ok=True, parents=True)
    if isinstance(text, bytes):
        path.write_bytes(text)
    else:
        path.write_text(text, encoding="utf8", newline="\n")


def get_file(p, key, path):
    path.parent.mkdir(exist_ok=True, parents=True)
    with p.expect_download(timeout=30000) as grab:
        p.click("#" + key)
    assert not grab.value.failure()
    grab.value.save_as(path)
    return path.read_bytes()


def project(p, target):
    raw = p.evaluate("()=>TouchUI.snapshot()")
    put(target, raw)
    return json.loads(raw)["sha256"]


def report(p, f, signature):
    p.click("#pdf")
    p.wait_for_selector("#previewReport img")
    p.evaluate(
        "()=>Promise.all([...document.querySelectorAll('#printRoot img')].map(v=>v.decode()))"
    )
    p.click("#done")
    p.pdf(path=f, prefer_css_page_size=True, display_header_footer=False)
    with pymupdf.open(f) as pdf:
        assert len(pdf) == 2 and all(
            signature in page.get_text().replace("\n", "") for page in pdf
        )


def extract(body):
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        assert z.testzip() is None
        files = {k: z.read(k) for k in z.namelist() if k != "SHA256SUMS.txt"}
        for item in z.read("SHA256SUMS.txt").decode().splitlines():
            h, k = item.split("  ")
            assert hashlib.sha256(files[k]).hexdigest() == h
        return files


def assets(browser, folder):
    a, b, c, d, e = [
        folder / x
        for x in ("01_Projects", "02_CSV", "03_Windows", "04_Batch", "05_Results")
    ]
    for item in [a, b, c, d, e]:
        item.mkdir()
    p = view(browser, folder / "IL-TOUCH.html", "ko")
    errors = []
    p.on("pageerror", lambda e: errors.append(e.stack))
    p.on(
        "request",
        lambda req: (
            errors.append(req.url) if req.url.startswith(("https:", "http:")) else None
        ),
    )
    calc = lambda x: p.evaluate("()=>(" + x + ")")
    checks = []

    def checkpoint(name):
        h = project(p, a / (name + ".json"))
        values = calc(
            "[TouchUI.s.a,TouchUI.s.b].map(r=>[r.all,r.count,r.count?r.exact:null,r.count?r.fp:null,r.count?r.miss:null,r.held,r.stats.wakes,r.mean])"
        )
        for reader, v in zip("AB", values, strict=True):
            checks.append([name, h, reader, *v])
        return h

    def compute(config):
        p.evaluate(
            "async()=>{const c=ILTouch.sample();"
            + config
            + ";await TouchUI.compute(c,{fresh:true})}"
        )

    def practice(name):
        raw = calc("ILTouch.tracesCSV(TouchUI.s)")
        labels = calc("ILTouch.labelsCSV(TouchUI.s)")
        put(b / (name + ".csv"), raw)
        put(b / (name + ".events.csv"), labels)

    try:
        version = calc("ILTouch.ENGINE")
        expected = checkpoint("impact")
        report(p, e / "impact-ko.pdf", expected)
        p.click("#csv")
        contents = extract(get_file(p, "bundle", e / "impact-review.zip"))
        assert contents["project.json"] == (a / "impact.json").read_bytes()
        p.click("#done")
        p.click("#lang")
        en = checkpoint("impact-en")
        report(p, e / "impact-en.pdf", en)
        p.click("#lang")
        p.locator('[data-tab="lot"]').click()
        p.click("#lotDemo")
        p.wait_for_selector("#lotReport")
        batch = extract(get_file(p, "lotZIP", e / "batch-review.zip"))
        put(e / "batch-without-ids.html", batch["anonymous.html"])
        for i in range(1, 4):
            k = f"study-{i:03d}.json"
            put(d / k, batch[k])
        p.click("#wOpen")
        get_file(p, "wTemplate", c / "practice.csv")
        p.click("#wExample")
        ready(p, "document.querySelectorAll('#wTrace option').length===420")
        w = extract(get_file(p, "wDownload", e / "classification-review.zip"))
        put(e / "classification.html", w["report.html"])
        put(c / "IntelliMan-folds.csv", w["windows.csv"])
        p.click("#wHoldout")
        ready(p, "document.querySelectorAll('#wTrace option').length===147")
        put(c / "IntelliMan-model.json", w["fold3-model.json"])
        import gzip

        raw = gzip.decompress((DATA / "IntelliMan-windows.csv.gz").read_bytes())
        put(c / "IntelliMan-windows.csv", raw)
        rows = list(csv.reader(io.StringIO(raw.decode())))
        blind = io.StringIO()
        writer = csv.writer(blind, lineterminator="\n")
        writer.writerow(rows[0])
        for row in rows[1:]:
            if row[2] == "test":
                row[3] = ""
                writer.writerow(row)
        put(c / "IntelliMan-blind.csv", blind.getvalue())
        assert calc(
            "document.querySelector('.wChoices').textContent.includes('72.79%')"
        )
        p.click("#wClear")
        p.click("#done")
        compute("c.source.runs=1")
        practice("impact")
        compute("c.source.gap=125;c.source.echoDelay=125")
        checkpoint("overlap-125")
        compute(
            "c.source.gap=120;c.sensorA.leak=0;c.changeSensor=true;c.sensorB.leak=100;c.b=ILTouch.clone(c.a)"
        )
        checkpoint("sensor-120")
        compute("c.source.seed=181;c.source.gap=135;c.source.echoDelay=118")
        checkpoint("holdout-135")
        compute("Object.assign(c,ILTouch.sample('slip'))")
        checkpoint("slip")
        compute("Object.assign(c,ILTouch.sample('slip'));c.source.runs=1")
        practice("slip")
        put(
            b / "grip-items.csv",
            "id,mass_kg,mu,area_mm2,limit_kPa,acc_m_s2\nbox-7,0.3,0.4,100,50,1\n",
        )
        put(
            b / "hammer-force.csv",
            (DATA / "hammer-force.csv").read_text(encoding="utf8"),
        )
        p.click("#import")
        p.locator("#signal").set_input_files(b / "hammer-force.csv")
        p.fill("#initial", "10")
        p.click("#parse")
        ready(p, "TouchUI.c.data?.traces[0].unit==='N'")
        assert calc("TouchUI.s.a.rate===null")
        force = checkpoint("force")
        report(p, e / "force-ko.pdf", force)
        p.click("#measure")
        get_file(p, "mCSV", e / "force-measurement.csv")
        assert "365.529086" in p.locator("#meterBody").text_content()
        p.click("#done")
        out = io.StringIO()
        wr = csv.writer(out, lineterminator="\r\n")
        wr.writerow(
            [
                "project",
                "sha256",
                "reader",
                "records",
                "scored",
                "exact",
                "extras",
                "miss_incl_late",
                "held",
                "wakes",
                "est_uJ_per_record",
            ]
        )
        wr.writerows(checks)
        put(e / "expected.csv", out.getvalue())
        assert not errors, errors
        print(
            "PASS",
            len(checks) // 2,
            "projects, CSV, measured examples, batch, hash comparisons and offline reports",
            flush=True,
        )
        return version
    finally:
        p.close()


def notes(folder, version):
    start = f"""IL TOUCH {version}  |  로봇 촉각 신호 검토  /  TACTILE SIGNAL REVIEW
IL LABS  ·  Physical Intelligence

시작하기
1. ZIP을 모두 푼 뒤 IL-TOUCH.html을 Windows Chrome 또는 Edge로 여세요.
   인터넷, 별도 계정, Python은 필요 없습니다. 원본 폴더를 보관하세요.
2. 화면 아래 엔진 자가검사에서 8개 항목을 확인하세요.
3. 처음 예제는 합성입니다. 32기록 중 A 16건, B 18건이 완전히 일치합니다.
   184 µs에서 A가 잘못 검출한 신호를 B가 보류했습니다. B가 모든 조건에서 좋다는 뜻은 아닙니다.
4. 구간 분류 → 실측 교차검증 → 선형 판별을 선택하세요.
   slip 행의 release 열에서 54를 누르면 그 오류에 해당하는 8채널 파형이 보입니다.
5. 일괄 검토에서 예제 3개 실행을 누르세요. 처음 합성 설정은 96기록, 보류 3파일이 정상입니다.
6. 프로젝트는 저장, 근거 자료는 내보내기, 보고서는 보고서 PDF를 사용합니다.
   구간 분류와 일괄 검토의 전체 자료는 해당 화면의 ZIP으로 따로 보관하세요.

처음 쓰는 분은 IL-TOUCH-Guide.pdf 1쪽에서 필요한 장으로 이동하세요. 영어는 16쪽부터입니다.
확대와 검색에는 같은 내용의 IL-TOUCH-Guide.html도 사용할 수 있습니다.
IL-TOUCH-Setup.exe는 선택 설치용 미서명 파일입니다. 차단되면 회사 정책을 유지하고 HTML만 사용하세요.
같은 설치기를 다시 열면 설치한 프로그램과 시작 메뉴 바로가기를 제거할 수 있습니다.

01_Projects  열기에서 쓰는 예제 7개. 검토별 예상 수치는 05_Results/expected.csv와 대조하세요.
02_CSV       표준 센서·정답 양식, 합성 연습과 공개 하중 기록. 폴더별 안내를 먼저 읽으세요.
03_Windows   구간 분류용. 다른 센서의 이름만 바꿔서 같은 모형을 적용하면 안 됩니다.
04_Batch     기본 화면의 일괄 검토에서 3개 프로젝트를 모두 선택하세요.
05_Results   실제 실행으로 생성한 예시 보고서와 재현 자료. 분석 ZIP에는 해당 입력이 포함됩니다.
DATA-CREDITS.txt  공개 자료 출처, 변경 내용과 이용 조건
SHA256SUMS.txt    패키지 파일 지문. 압축을 푼 내용 대조용이며 작성자 인증은 하지 않습니다.

기본 화면의 수치는 가정에 따른 설계 검토 결과입니다. 실제 보드의 전력과 응답, 새 센서의 정확도,
기계와 작업자의 안전은 별도 검증 대상입니다. 실기 제어·인증용으로 사용하지 마세요.
이 프로그램은 외부 서버로 원본을 전송하지 않습니다. 파일의 보관·공유 권한을 확인하세요.

QUICK START
1. Extract the ZIP. Open IL-TOUCH.html in Chrome or Edge on Windows. Select English.
   The standalone file needs no account, installer, Python runtime or network.
2. Run Self-check in the footer. Expect eight passes. Exact records on the synthetic
   impact example are 16 out of 32 on A and 18 on B. Examine the trigger at 184 µs.
3. For measured data try Classify windows, Measured cross-validation, Linear discriminant.
   Select 54 in the slip row and release column. This filters the corresponding traces.
4. Try Batch review and Run 3 examples. Expect 96 records and three held files.
5. Save projects, export review evidence and print to PDF separately. The classifier,
   retest and batch views have separate ZIP downloads. Exports may contain raw inputs.
6. The guide starts in English on page 16. The optional unsigned installer adds a
   Start entry. Run it again to remove the installed copy. Leave blocked files blocked.
7. Read DATA-CREDITS.txt before sharing public samples. Keep originals. This is an
   offline design review tool. Actual hardware behavior, safety and power are unverified.
"""
    put(folder / "00_START_HERE.txt", start)
    notices = f"""MEASURED EXAMPLE A  /  DATASET TERMS
{HAMMER}
CC0 1.0  {CC0}
243 paired time and force samples. Time converted from seconds to microseconds.
Record and channel identifiers added. No independent gripper labels.
Includes 02_CSV/hammer-force.csv, 01_Projects/force.json and their derived outputs.

MEASURED EXAMPLE B  /  DATASET TERMS
{CREDIT}
CC BY 4.0 International  {TERMS}
{PAPER}
Source record and full archive  https://zenodo.org/records/23949914
Excluded inconsistent, incomplete and duplicate trial groups. Selected the central
40 samples from eight channels per window. Added IDs, relative times, split assignments,
predictions and metrics. Windows total 420, covering 140 groups and three classes.
The blind example removes test labels. It repeats the same observations as block 3.
Attribution applies to the embedded and accompanying measurement samples, extracts
and adaptations. Keep the authors, source, license link and changes when sharing.
The authors and institutions do not endorse IL TOUCH. Dataset terms are separate
from software terms. This notice grants no additional software distribution rights.

합성 예제는 실제 장비에 대한 검증 기록이 아닙니다. 위 측정 자료를 별도로 나누어 공유할 때도
저자·출처·이용 조건과 변경 내용을 함께 전달하세요. 원 저자와 기관은 제품을 보증하지 않습니다.
"""
    put(folder / "DATA-CREDITS.txt", notices)
    put(
        folder / "01_Projects/README.txt",
        """IL-TOUCH.html → 열기 / Open
impact.json         합성 충격 32기록 / 32 synthetic contacts
impact-en.json      같은 기본 조건, 영어 화면 / same input in English
overlap-125.json    직접 충격과 반사 중첩 / echo and contact overlap
sensor-120.json     같은 문턱, 반사 위치만 변경 / one reader, different reflection sides
holdout-135.json    별도 기록 검증 연습 / separate synthetic retest
slip.json           1 ms 속도 관측과 미끄럼 / velocity at 1 ms
force.json          공개 하중 파일, 미채점 / measured force with no score
프로젝트가 저장된 언어로 열립니다. 바꿀 때는 상단 언어 단추를 누르세요.
Each project reopens in its saved language. Use the language button to change it.
""",
    )
    put(
        folder / "02_CSV/README.txt",
        """센서 CSV 불러오기 / Import sensor CSV
impact.csv + impact.events.csv  ·  합성 8기록, 대역폭 180000 Hz, 오차 0 µs, 포화 ±3 nm
slip.csv + slip.events.csv      ·  합성 5기록, 대역폭 79.57747154594767 Hz, 오차 0 µs, 포화 미입력
hammer-force.csv                ·  실측 하중, 예시 문턱 10 N, 나머지 미입력. 단위 대조 전용
grip-items.csv                  ·  검토 메모에서 연결할 예시 품목표, 센서 신호와 별개

Use the signal plus its matching optional .events.csv. Bandwidth in Hz and uncertainty
in µs are required to score references. Use the synthetic example values only with the
matching files. Leave clipping blank for the slip example. The hammer force trace is
unscored. Enter 10 N as an example initial threshold. GRIP items go in Review notes.
""" + "\n" + notices.split("MEASURED EXAMPLE B")[0],
    )
    put(
        folder / "03_Windows/README.txt",
        """구간 분류 / Classify windows
practice.csv               합성 연습 / synthetic format practice
IntelliMan-folds.csv        교차검증 420구간 / grouped cross-validation, 420 measured windows
IntelliMan-windows.csv      마지막 묶음 평가 / fixed split, 273 training and 147 test windows
IntelliMan-model.json + IntelliMan-blind.csv   같은 147구간의 정답을 가린 재판독 / unscored replay
평가 자료 전체가 이미 사용된 예제입니다. 새 장비의 성능을 추정할 때는 별도 시험이 필요합니다.
All example records have been evaluated. Use independent tests on your own equipment.
"""
        + "\n"
        + notices.split("MEASURED EXAMPLE B")[1].replace(
            "  /  DATASET TERMS", "DATASET TERMS", 1
        ),
    )
    put(
        folder / "04_Batch/README.txt",
        """기본 충격 → 일괄 검토에서 이 폴더의 JSON 세 개만 선택합니다. 전부 합성입니다.
같은 쪽 반사 비율은 각각 0%, 50%, 100%이며 시드도 다릅니다. 이들 사이의 차이를 반사만의 효과로 해석하지 마세요.
포화와 동일 파형 대조 쌍이 있어 모두 보류됩니다. 우선 기록에서 파일별 실패 원인을 확인하세요.

Open the default impact study, go to Batch review and select only the three JSON files.
These synthetic examples use different seeds and same-side echo fractions of 0, 50
and 100%. They do not isolate a causal effect. Overload and identical waveforms hold
all three. Inspect the priority records and the reasons for each hold.
""",
    )
    put(
        folder / "05_Results/README.txt",
        """실행 예시 / Worked examples
expected.csv                01_Projects 기준값 / expected project metrics
impact-review.zip           기본 충격 재현 자료 / synthetic impact review
batch-review.zip            일괄 검토 자료 / batch study pack
batch-without-ids.html      파일명과 기록 ID를 제외한 예시 / summary without file or record IDs
classification-review.zip   실측 구간 교차검증 재현 자료 / three measured folds
classification.html         평가표와 혼동행렬 / recall and confusion tables
force-measurement.csv       공개 하중의 전체 구간 계측 / measured force statistics

정답이 없으면 점수 칸을 비웁니다. ZIP 안의 HTML 보고서는 압축을 풀고 여세요.
Blanks are intentional on unlabelled inputs. Extract the nested ZIPs before opening reports.
""" + "\n" + notices,
    )


def checksum(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def make_kit(folder, work):
    if not set(x.name for x in folder.iterdir()) == {
        "IL-TOUCH.html",
        "IL-TOUCH-Setup.exe",
    }:
        raise ValueError(
            "Use a fresh output folder containing only the packaged app and setup."
        )
    with sync_playwright() as pw:
        b = pw.chromium.launch(channel="chrome", headless=True)
        try:
            version = assets(b, folder)
            notes(folder, version)
            put(folder / "00_Audit.txt", """IL TOUCH 1.1.0  |  Trial audit / 시험 인계

Open the classification view. Compare three measured folds before importing your own CSV.
Use one split per original recording (including overlapping windows). Put trial_id after t_us
or use group_id as trial. Keep original timestamps. Refit saved 1.0 models with source data.
Exact training copies stop import. Centered matches (1e-8 input units) and rounded candidates
(0.001, peak-to-peak >= 0.1) stay visible but unscored. These checks cannot establish independence.
Flat traces can coincide. Changed scale, noise or timing can hide copies. Check source logs.
Select an off-diagonal count and inspect the raw trace. In the exported ZIP, filter review.csv
by status, method and missed_class. Save annotations separately. Find window_id in windows.csv.
Rerun windows.csv (or each fold test with its corresponding model). Compare confusion.csv.
A score gap is not confidence. These classifiers have no abstention. Event A/B holds are separate.
Only share the ZIP if permitted. It includes original signals.

구간 분류 → 실측 교차검증 → 혼동행렬의 오분류 숫자 → 원파형 → ZIP 순서로 확인합니다.
원시험과 겹친 시간 구간은 같은 분할에 두세요. t_us 바로 뒤에 trial_id를 추가하거나 group_id로 시험을 구분합니다.
원시각을 유지하고 1.0 모형은 원본으로 재학습합니다. 원본 중복은 차단하며 평균 제거 일치(1e-8 단위)와
반올림 후보(0.001 단위, 진폭 폭 0.1 이상)는 채점에서 제외합니다. 평탄 신호는 오인할 수 있고
배율·잡음·시각이 바뀐 사본은 놓칠 수 있습니다. 별도 기록으로 확인하세요.
review.csv에서 status, method, missed_class로 거르고 windows.csv의 window_id로 파형을 대조하세요.
검토 메모는 사본에 씁니다. windows.csv 또는 같은 fold의 test와 model로 다시 실행해 confusion.csv를 대조합니다.
세 분류기는 보류 기능이 없습니다. 점수 차는 확률이 아닙니다. 이벤트 A/B 보류와 구분하세요.
공개 예제 LDA 234/420, 미끄럼 61/140, 누락 79, 오탐 38/280. 현장 검출 성능 미검증.
일괄 검토는 60건·64 MiB·총 200만 표본 중 먼저 닿는 한도까지입니다. 에너지는 가정값입니다.
나이퀴스트 근처 FFT 최대 칸은 실제 주파수와 다를 수 있습니다. 원신호 포함 ZIP 공유 전 권한을 확인하세요.
""")
            make_guide(b, folder, work, version)
        finally:
            b.close()

    def files():
        return sorted(x for x in folder.rglob("*") if x.is_file())

    put(
        folder / "SHA256SUMS.txt",
        "".join(
            checksum(x) + "  " + x.relative_to(folder).as_posix() + "\n"
            for x in files()
        ),
    )
    name = f"IL-TOUCH-{version}"
    output = folder.parent / (name + ".zip")
    if output.exists():
        raise FileExistsError(output)
    with zipfile.ZipFile(
        output, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=8
    ) as z:
        for f in files():
            z.write(f, name + "/" + f.relative_to(folder).as_posix())
    with zipfile.ZipFile(output) as z:
        assert z.testzip() is None
        assert len(z.namelist()) == len(files())
    digest = checksum(output)
    put(output.parent / (output.name + ".sha256"), digest + "  " + output.name + "\n")
    print(
        "PASS",
        len(files()),
        "files",
        output.stat().st_size,
        "bytes",
        digest,
        flush=True,
    )


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("folder", type=Path)
    a.add_argument("working", type=Path)
    ns = a.parse_args()
    make_kit(ns.folder.resolve(), ns.working.resolve())
