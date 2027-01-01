"""Bilingual operator guide printed from the same offline HTML. Local browser only."""

from __future__ import annotations
import base64
from html import escape
from pathlib import Path
import re
import json
import time
import pymupdf
from pypdf import PdfReader

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / "tests/data/touch"
CREDIT = "Razan Khalifeh, Mohamad Yaacoub, Christian Gianoglio, Maurizio Valle and Yahya Abbass (2026). IntelliMan, Zenodo. https://doi.org/10.5281/zenodo.23949914"
PAPER = "Contact Events and Slip Onset Detection Based on a Piezoelectric Sensing System and Embedded Machine Learning. IEEE Sensors Letters 10(8), 5504804 (2026). https://doi.org/10.1109/LSENS.2026.3714000"
HAMMER = "René Kaufmann, Sindre Nordmark Olufsen, Egil Fagerholt and Vegard Aune (2021). Experimental data for force reconstruction using impact hammer and deflectometry. DataverseNO V1.2. https://doi.org/10.18710/TKS7SI"
TERMS = "https://creativecommons.org/licenses/by/4.0/"
CC0 = "https://creativecommons.org/publicdomain/zero/1.0/"


def ready(p, expr, limit=20):
    start = time.perf_counter()
    while not p.evaluate("() => Boolean(" + expr + ")"):
        if time.perf_counter() - start > limit:
            raise RuntimeError(
                [
                    expr,
                    p.locator("#banner").text_content(),
                    p.locator("#dError").text_content(),
                ]
            )
        p.wait_for_timeout(35)


def view(browser, app, lang):
    p = browser.new_page(
        offline=True,
        viewport={"width": 1420, "height": 1180},
        device_scale_factor=1.5,
        accept_downloads=True,
    )
    p.on("dialog", lambda d: d.accept())
    p.set_default_timeout(12000)
    p.goto(app.as_uri())
    p.wait_for_selector("#record option", state="attached")
    if lang == "en":
        p.click("#lang")
    return p


def capture(browser, app, lang, tmp):
    p = view(browser, app, lang)
    errors = []
    p.on("pageerror", lambda e: errors.append(e.stack))
    p.on(
        "request",
        lambda r: (
            errors.append(r.url) if r.url.startswith(("https:", "http:")) else None
        ),
    )

    def snap(k, selector):
        p.wait_for_timeout(95)
        f = tmp / (lang + "-" + k + ".png")
        if selector:
            loc = p.locator(selector)
            loc.screenshot(path=f, animations="disabled")
        else:
            p.evaluate("scrollTo(0,0)")
            bottom = p.locator(".lab").bounding_box()
            p.screenshot(
                path=f,
                clip={
                    "x": 0,
                    "y": 0,
                    "width": 1420,
                    "height": bottom["height"] + bottom["y"] + 14,
                },
            )

    def tab(name):
        p.locator(f'[data-tab="{name}"]').click()

    def click(name):
        p.click("#" + name)

    try:
        snap("desktop", None)
        blocks = p.evaluate(
            """()=>{let d=document.createElement('div');d.innerHTML=TouchUI.manual();return Array.from(d.querySelectorAll('.chapter'),v=>[v.querySelector('h3').textContent,[...v.querySelectorAll('p,pre')].map(x=>x.outerHTML).join('')])}"""
        )
        assert len(blocks) == 11
        (tmp / (lang + ".json")).write_text(
            json.dumps(blocks, ensure_ascii=False), encoding="utf8"
        )
        snap("scope", ".scope")
        click("import")
        snap("import", "#dialog")
        click("close")
        click("details")
        snap("rules", "#dialog")
        click("close")
        click("measure")
        snap("measure", "#dialog")
        click("close")
        tab("matrix")
        click("runMap")
        p.wait_for_selector("[data-cell]")
        snap("sensor", "#workspace")
        tab("cost")
        snap("cost", "#workspace")
        tab("lot")
        click("lotDemo")
        p.wait_for_selector("#lotReport")
        snap("batch", "#workspace")
        click("wOpen")
        click("wExample")
        p.locator('[data-method="2"]').click()
        p.locator('[data-j="2"][data-k="1"]').click()
        assert p.locator("#wTrace option").count() == 54
        snap("classification", "#wResult")
        click("done")
        click("csv")
        snap("share", "#dialog")
        click("done")
        click("import")
        p.locator("#signal").set_input_files(DATA / "hammer-force.csv")
        p.fill("#initial", "10")
        click("parse")
        ready(p, "TouchUI.c.data?.traces[0].unit==='N'")
        click("measure")
        assert "365.529086" in p.locator("#meterBody").text_content()
        snap("hammer", "#meterBody")
        click("done")
        click("metadata")
        snap("labels", "#dialog")
        click("close")
        assert not errors, errors
    finally:
        p.close()


STYLES = """
@page{size:A4 portrait;margin:0}
*{box-sizing:border-box}
body{margin:0;background:#d8dadc;color:#1e262f;font:10.6pt/1.62 "Segoe UI","Malgun Gothic","Apple SD Gothic Neo",sans-serif;word-break:keep-all;overflow-wrap:anywhere}
html:lang(en) body{word-break:normal}
.page{width:210mm;height:296.7mm;margin:10mm auto;padding:12mm 16mm 11mm;display:flex;flex-direction:column;position:relative;background:white;box-shadow:0 8px 27px #0002;break-after:page}
.page:last-of-type{break-after:auto}
header,footer{display:flex;justify-content:space-between;align-items:center;line-height:1.25;color:#55636f;font-size:8.4pt}
header{border-bottom:1.5pt solid #1e252e;padding:0 0 3mm;letter-spacing:.07em;font-weight:650}
header b{color:#19222c;border-left:4pt solid #fb6b22;padding-left:3mm;letter-spacing:.08em;font-size:10pt}
footer{border-top:.7pt solid #c5cbd1;padding-top:3.6mm;margin-top:auto}
footer a,nav a{color:inherit;text-decoration:none}
footer b{color:#25303b;font:700 9.6pt Consolas,monospace}
main{padding:7mm 0 4mm}
.label{color:#ad4105;letter-spacing:.09em;font:700 9pt/1.25 Consolas,monospace}
h1{font-size:23.5pt;letter-spacing:-.055em;line-height:1.22;font-weight:720;margin:2mm 0 5mm}
html:lang(en) h1{letter-spacing:-.035em}
h2{font-size:13.3pt;letter-spacing:-.02em;margin:5mm 0 1.6mm}
p{margin:0 0 3.1mm}
figure{margin:0 0 5mm;display:flex;flex-direction:column;align-items:center}
img{width:100%;max-height:96mm;object-fit:contain;display:block}
figcaption{display:block;text-align:left;width:100%;border-left:2.4pt solid #ff7227;padding-left:3.2mm;color:#324653;font-weight:600;font-size:9.6pt;margin-top:3mm}
pre{padding:3.4mm 4mm;font:9.5pt/1.45 Consolas,monospace;background:#f1f4f5;margin:3mm 0 4mm;white-space:pre-wrap;border-left:3px solid #087669}
.note{background:#f2f5f4;border-radius:2mm;padding:3.6mm 4.2mm;font-size:10pt;margin-top:4mm;line-height:1.5}
.note b{color:#00675e}
.hero{font-size:36pt;text-transform:none;letter-spacing:-.07em;margin-bottom:2mm}
.lead{font-size:12pt;color:#3b4956;line-height:1.6;margin:0 0 5mm}
nav{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));column-gap:8mm;margin-top:5mm}
nav a{display:flex;align-items:baseline;gap:3mm;border-top:.55pt solid #d9dee1;padding:1.6mm 0;font-size:9.6pt}
nav b{flex-shrink:0;color:#af4208;font:700 9.5pt Consolas}
a{color:#095e57}
dt{margin-top:4mm;font-size:11pt;color:#0b685e;font-weight:650}
dd{margin:1.2mm 0 2.8mm;font-size:10.3pt}
.credits{font-size:9.4pt;line-height:1.52}
.credits p{margin-bottom:2.3mm}
.refs{background:#f5f6f6;padding:3mm 4mm;font-size:9pt;line-height:1.45}
.refs p:last-child{margin-bottom:0}
@media print{html,body{width:210mm;background:white;margin:0}.page{box-shadow:none;margin:0}*{print-color-adjust:exact}}
@media screen and (max-width:820px){.page{width:100%;height:auto;margin:0 auto 6mm;padding:7vw}.hero{font-size:26pt}h1{font-size:19pt}nav{grid-template-columns:1fr}pre{font-size:8.5pt}header,footer{flex-wrap:wrap;gap:4px}}
"""

NOTES = [
    (
        "GET STARTED",
        "desktop",
        "기본 32기록 중 A가 16건, B가 18건을 완전히 맞힙니다.|A is exact on 16 of 32 records. B is exact on 18.",
        "처음 한 번은 화면 아래 엔진 자가검사를 실행하세요. 여덟 항목을 확인한 다음 첫 예제를 별도 이름으로 저장합니다.|Run Self-check in the footer and verify eight passes. Save the first example under a new name.",
    ),
    (
        "READ THE SIGNAL",
        "scope",
        "같은 커서가 관측값과 두 판독기의 점수를 함께 가리킵니다.|One cursor reads the observation and both reader scores.",
        "가로축은 µs입니다. 기록 길이를 표본 수 × 표본 간격으로 계산할 때와 달리, 처음부터 끝 표본까지의 간격은 한 주기만큼 짧습니다.|Time is in µs. The span between first and last sample is one sampling period shorter than sample count times period.",
    ),
    (
        "CSV INPUT",
        "import",
        "표준 CSV로 시작하거나 장비가 내보낸 열을 직접 지정합니다.|Use a standard CSV or map instrument columns.",
        "첫 실습에는 02_CSV/impact.csv를 사용하세요. 예제의 측정 조건은 180000 Hz, 0 µs, ±3 nm입니다. 고객 파일에는 해당 장비의 값을 씁니다.|Try 02_CSV/impact.csv. Use 180000 Hz, 0 µs and ±3 nm for this example only. Supply instrument values for your own files.",
    ),
    (
        "REFERENCE DATA",
        "labels",
        "실측 하중 예제에서 확인하지 못한 측정 조건은 빈칸으로 둡니다.|Unknown metadata remain blank in the measured force example.",
        "02_CSV/impact.events.csv가 짝입니다. 이 예제는 한 묶음 8기록입니다. 정답이 없으면 검출 수가 많아도 정확도를 계산할 수 없습니다.|Pair it with 02_CSV/impact.events.csv. This example has eight records. A large detection count cannot replace missing references.",
    ),
    (
        "PHYSICAL MODEL",
        "sensor",
        "셀을 선택해 해당 간격과 반사 조건으로 돌아갑니다.|Open a cell to inspect that interval and echo condition.",
        "가로 15개 간격과 세 반사 비율의 조합입니다. 셀은 현재 A와 B를 센서 A에 적용한 결과이며 전체 합성 시험과 대상 기록 수가 다릅니다. 상세 원인은 셀 안의 값을 다시 열어 확인하세요.|Each of 45 cells applies the current readers to sensor A for a selected subset. The main synthetic study includes additional controls. Inspect the corresponding records before drawing conclusions.",
    ),
    (
        "MATCHING",
        "rules",
        "검사 시작 시각, 낮은 점수로 보류한 사례와 최종 응답을 구분합니다.|Inspect the trigger, unresolved events and response time separately.",
        "보류는 맞힌 기록으로 처리하지 않습니다. 유효한 응답 지연의 p95가 낮아도 누락·초과 열을 함께 확인하세요.|A held record cannot be exact. Read missed and late counts alongside p95, which covers on-time matches only.",
    ),
    (
        "ENERGY ACCOUNTING",
        "cost",
        "기상, 표본 변환, 버퍼와 연산 비용을 구분합니다.|Wake, conversion, buffer and compute costs are separate.",
        "보드 실측 전에는 비용 가정과 검출 성능을 구분해 보고하세요. 이 화면의 µJ는 센서 설계의 추정치이며 PC 전력계 수치가 아닙니다.|Keep modeled energy separate from detection metrics. µJ estimates describe the modeled sensing path. PC energy consumption is unmeasured.",
    ),
    (
        "SIGNAL METRICS",
        "measure",
        "계측할 구간의 양 끝은 가까운 표본에 맞춰집니다.|Inspect the reported endpoints on the sample grid.",
        "상대 시각은 두 기록의 첫 표본을 맞춘 기준입니다. 상호 동기화가 확인되지 않은 장치의 시간차를 물리 지연이라고 표시하지 마세요.|Relative time is aligned at the first sample. Separate instruments require independent synchronization before interpreting physical delays.",
    ),
    (
        "BATCH REVIEW",
        "batch",
        "세 시험에서 96개 기록을 동시에 확인합니다. 후보가 없어도 정상입니다.|Three trials, 96 records. Zero candidates is a valid result.",
        "추가 조건을 수정하면 기존 결과는 숨겨집니다. 같은 파일로 재실행하세요. 입력을 읽지 못한 파일은 오류 행에만 남고 기록 집계에서 제외됩니다.|Changing limits hides old output. Run the retained files again. Failed inputs stay visible as errors and contribute no records.",
    ),
    (
        "MULTICHANNEL",
        "classification",
        "공개 실측 420구간에서 미끄럼을 해제로 읽은 54건을 선택한 화면입니다.|54 slips read as releases in 420 measured windows.",
        "활성 채널 이름과 순서, 구간 길이와 표본 간격을 고정하세요. 이 예제는 2 kHz로 취득했으며, 짧은 충격의 분해능과 연속 검출 지연은 검증하지 않습니다.|Keep channel names, order, sample count and interval fixed. This 2 kHz example does not validate impact resolution or streaming latency.",
    ),
    (
        "HANDOFF",
        "share",
        "동료에게 전달할 자료와 원본 보관 자료를 구분합니다.|Check the contents before handing files to colleagues.",
        "내보낸 파일은 브라우저의 다운로드 위치에 저장됩니다. 새 입력을 열기 전에 현재 프로젝트를 저장하고 메모·신호·품목명 등 공유 범위를 확인하세요.|Exports go to the browser download location. Save first and inspect notes, signals and part identifiers before sharing.",
    ),
]


def langtext(text, lang):
    parts = text.split("|")
    return parts[0 if len(parts) == 1 or lang == "ko" else 1]


def compose(lang, tmp, version):
    t = lambda s: langtext(s, lang)
    blocks = json.loads((tmp / (lang + ".json")).read_text(encoding="utf8"))
    assert len(blocks) == len(NOTES)
    more = t("처음 실행과 문제 해결|Setup and troubleshooting")
    meter = t("공개 하중으로 검산하기|Check a measured force trace")
    rights = t("근거 자료와 검증 범위|Evidence and scope")
    other = "en" if lang == "ko" else "ko"
    offset = 0 if lang == "ko" else 15

    def pic(k, alt, height=96):
        f = tmp / (lang + "-" + k + ".png")
        data = base64.b64encode(f.read_bytes()).decode("ascii")
        return f'<figure><img alt="{escape(alt)}" style="max-height:{height}mm" src="data:image/png;base64,{data}"><figcaption>{escape(alt)}</figcaption></figure>'

    def page(n, k, head, html, hero=False):
        return f"""<article class="page" id="{lang}{n}" lang="{lang}">
    <header><b>IL TOUCH　 /　 {version}</b><a href="#{other}1">{t('English guide|한국어 설명서')}</a> <span>IL LABS　 ·　 {lang.upper()}</span></header>
    <main><div class="label">{k}</div><h1 class="{'hero' if hero else ''}">{escape(head)}</h1>{html}</main>
    <footer><a href="#{lang}1">{t('목차로 돌아가기|Contents')}</a><span>{t('오프라인 설계 검토용|Offline design review')}</span><b>{n+offset:02} / 30</b></footer></article>"""

    titles = [more] + [x[0] for x in blocks] + [meter, rights]
    toc = "".join(
        f'<a href="#{lang}{i}"><b>{i+offset:02}</b> {escape(x)}</a>'
        for i, x in enumerate(titles, 2)
    )
    intro = t(
        "첫 접촉에서 잘못된 재검출까지, 원 신호를 보고 판독 조건을 비교하세요. 독립 기록으로 다시 계산한 뒤 근거와 한계를 함께 남깁니다.|Follow a signal from initial contact to a false trigger. Compare readers, retest on separate data and share the evidence and its limits."
    )
    article = page(
        1,
        "OPERATOR GUIDE　 /　 TACTILE SIGNALS",
        t("로봇 촉각 신호 검토|Tactile signal review"),
        f'<div class="lead">{intro}</div>'
        + pic(
            "scope",
            t(
                "합성 예제　·　184 µs에서 판독 결과가 갈립니다.|Synthetic example　·　The readers disagree at 184 µs."
            ),
            83,
        )
        + "<nav>"
        + toc
        + "</nav>",
        True,
    )
    tasks = [
        (
            "오프라인으로 시작하기|Start offline",
            "ZIP 전체를 새 폴더에 풉니다. IL-TOUCH.html을 Windows Chrome 또는 Edge로 여세요. 인터넷, 계정, Python이 필요 없습니다. HTML 한 파일만 복사해도 작동합니다.|Extract the full ZIP to a new folder. Open IL-TOUCH.html in Chrome or Edge on Windows. No account, Python or network is required. The app also works as a single copied HTML file.",
        ),
        (
            "설치는 선택 사항입니다|Optional Windows setup",
            "단독 HTML 사용을 권장합니다. IL-TOUCH-Setup.exe는 서명되지 않았습니다. 회사 정책으로 차단되면 실행하지 마세요. 설치하면 현재 사용자 시작 메뉴에 바로가기가 생깁니다. 같은 설치기를 다시 열어 제거합니다. 별도 저장한 검토 자료는 그대로 보관됩니다.|The portable HTML is recommended. IL-TOUCH-Setup.exe is unsigned. If it is blocked by local policy, leave it blocked. The optional installer creates a current-user Start entry. Run it again to remove the app. Saved review projects are separate.",
        ),
        (
            "첫 예제를 잃지 않으려면|Keep the original example",
            "프로젝트는 01_Projects에서 엽니다. 언어와 확대 범위도 복원됩니다. 브라우저는 새 다운로드에 번호를 붙일 수 있으므로 작업마다 새 이름을 쓰세요. 자동 저장과 원본 덮어쓰기는 없습니다.|Use Open for 01_Projects. A project restores language and view. Use unique names for each export. The browser may append a number. The application does not auto-save or overwrite sources.",
        ),
        (
            "가져오기가 멈출 때|If import stops",
            "UTF-8, 머리글, 시간 단위, 빈 행, 중복 시각을 차례로 확인하세요. 시각이 매우 큰 절대값이라면 원본을 보관하고 기준 시각을 뺀 사본으로 입력합니다. 정답 시각에서도 같은 값을 빼세요.|Check UTF-8, headers, time units, blank rows and repeated timestamps. For large absolute timestamps retain originals and use relative time in copies. Subtract the same origin from references.",
        ),
        (
            "수치가 사라지거나 저장이 꺼질 때|When results are blank or export is disabled",
            "대역폭과 기준 시각 오차가 확인됐는지 보세요. 알 수 없는 값은 그대로 비웁니다. 바꾼 입력은 다시 분석하거나 되돌리세요. 중단하면 마지막 계산을 유지합니다.|Check bandwidth and reference uncertainty. Leave unknown values blank. Analyze edited inputs or revert. Cancelling a calculation keeps the previous study.",
        ),
        (
            "동료가 같은 환경에서 확인하려면|For a repeatable handoff",
            "같은 버전의 실행 파일과 검토 프로젝트를 준비합니다. 지문이 다르면 원본을 다시 확인하세요. 보고서는 A4 100%에서 브라우저 머리글과 바닥글을 끄고 인쇄합니다.|Use the same app version and project. If fingerprints differ verify the originals. Print the report on A4 at 100% with browser headers and footers off.",
        ),
    ]
    article += page(
        2,
        "START HERE",
        more,
        "<dl>"
        + "".join(f"<dt>{t(h)}</dt><dd>{t(d)}</dd>" for h, d in tasks)
        + '</dl><div class="note">'
        + t(
            "장비를 제어하지 않습니다. 실물 시험과 현장 안전 검토를 별도로 거치세요.|The app does not actuate machinery. Physical testing and site safety review remain separate."
        )
        + "</div>",
    )
    for i, ((title, html), (key, img, caption, hint)) in enumerate(
        zip(blocks, NOTES, strict=True), 3
    ):
        box = f'<div class="note"><b>{t("점검할 내용|Checkpoint")}</b>　{t(hint)}</div>'
        article += page(i, key, title, pic(img, t(caption)) + html + box)

    details = [
        "센서 CSV 불러오기에서 02_CSV/hammer-force.csv를 고르고 처음 문턱을 예시값 10 N으로 둡니다. 나머지는 미확인 상태로 둡니다. 또는 01_Projects/force.json을 엽니다.|Use Import sensor CSV with 02_CSV/hammer-force.csv. Enter 10 N as an illustrative initial threshold. Leave unknown metadata blank. Alternatively open 01_Projects/force.json.",
        "관측 243개를 모두 선택해 구간 계측을 엽니다. 영점 보정을 하지 않은 원 신호 기준입니다. 최대 힘은 365.529086 N, 최대 시각은 약 1777.344 µs, 사다리꼴 적분은 약 0.233055 N·s입니다.|Open Measurements with all 243 samples. Use the raw signal without subtracting a baseline. The peak is 365.529086 N at about 1777.344 µs. The trapezoidal integral is approximately 0.233055 N·s.",
        "정답이 없으므로 판독기의 정확도는 비어 있어야 합니다. 이것은 강판과 충격 망치의 하중 기록입니다. 집게가 다시 닿은 순간의 정답으로 사용할 수 없습니다.|Accuracy must remain blank without independent references. The load cell measured a hammer striking a plate. This signal cannot establish ground truth for gripper recontacts.",
    ]
    article += page(
        14,
        "REFERENCE CHECK",
        meter,
        pic(
            "hammer",
            t(
                "전체 구간을 선택하면 CSV와 프로젝트 중 어느 쪽으로 열어도 같은 값을 얻습니다.|Full-window readings agree whether opened as a CSV or as a project."
            ),
            99,
        )
        + "".join(f"<p>{t(line)}</p>" for line in details)
        + f'<div class="refs">{HAMMER}<br>CC0 1.0 · {CC0}<br>'
        + t(
            "원 시각의 초 단위를 µs로 변환하고 기록 ID와 채널 이름을 붙였습니다. 힘 값은 유지했습니다.|Times converted from seconds to µs. Record ID and channel name added. Force values retained."
        )
        + "</div>",
    )
    heads = [
        (
            "8채널 공개 실측|Eight measured channels",
            "03_Windows의 IntelliMan-windows.csv에는 학습 273구간과 평가 147구간이 있습니다. 고정 모형과 IntelliMan-blind.csv를 함께 열면 평가 147구간의 정답이 가려집니다. 같은 데이터를 다시 판독하므로 새로운 검증으로 세지 않습니다.|03_Windows/IntelliMan-windows.csv has 273 training and 147 test windows. Pair IntelliMan-model.json with IntelliMan-blind.csv to hide the labels on those 147. Replaying the same data does not create a new validation set.",
        ),
        (
            "왜 시험 묶음을 바꾸나요|Why the split matters",
            "구간 분류의 실측 교차검증은 시험 번호를 세 묶음으로 나누고 하나씩 바꿔 평가합니다. 중앙 40표본 선형 판별의 평균 재현율은 묶음에 따라 35.46%, 58.33%, 72.79%입니다. 420개를 합치면 55.71%입니다. 미끄럼 140개 중 79개를 놓쳤고, 다른 유형 280개 중 38개를 미끄럼으로 봤습니다.|Measured cross-validation rotates three trial-number blocks. Mean recall of the linear discriminant on center windows was 35.46%, 58.33% and 72.79%. The pooled value was 55.71% over 420. It missed 79 of 140 slips and called 38 of 280 other events slips.",
        ),
        (
            "사용한 범위|Data selection",
            "공개 표면 실험 450구간 중 불완전하거나 이름이 맞지 않는 그룹과 완전 중복 그룹을 뺐습니다. 140그룹의 세 유형별 중앙 40표본, 8채널을 보존했습니다. ID와 시간, 분할을 추가했습니다. 원 단위를 힘으로 환산하지 않았습니다. 저자와 기관의 제품 보증은 없습니다.|We excluded incomplete, inconsistent and duplicate trial groups from 450 texture segments. We kept the center 40 samples of eight channels for three classes in 140 groups, adding IDs, times and split assignments. No force conversion or endorsement is implied.",
        ),
        (
            "해석할 수 있는 범위|Scope",
            "기관이나 다른 장비에서 같은 결과가 나온다는 보장은 없습니다. 합성 결과와 실측을 합산하지 마세요. 추정 비용과 실제 소모 전력, 구간 유형과 연속 사건 시각을 각각 분리해 보고하세요.|New instruments, materials or environments may change the results. Report synthetic and observed data separately. Distinguish modeled costs from power measurements and segment labels from streaming onset timing.",
        ),
    ]
    article += page(
        15,
        "EVIDENCE　 /　 DATA CREDITS",
        rights,
        '<div class="credits">'
        + "".join(f"<h2>{t(h)}</h2><p>{t(a)}</p>" for h, a in heads)
        + f'<div class="refs"><p>{CREDIT}<br>CC BY 4.0 · {TERMS}</p><p>{PAPER}</p></div></div>',
    )
    return f'<section lang="{lang}">{article}</section>'


def make_guide(browser, folder, tmp, version, capture_again=True):
    tmp.mkdir(exist_ok=True, parents=True)
    if capture_again:
        for lang in ["ko", "en"]:
            capture(browser, folder / "IL-TOUCH.html", lang, tmp)
    result = folder / "IL-TOUCH-Guide.html"
    doc = (
        '<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\';img-src data:;style-src \'unsafe-inline\';base-uri \'none\'"><title>IL TOUCH · 사용 설명서 / Operator guide</title><style>'
        + STYLES.replace("html:lang(en) body", "article:lang(en)").replace(
            "html:lang(en) h1", "article:lang(en) h1"
        )
        + "</style></head><body>"
        + "".join(compose(lang, tmp, version) for lang in ("ko", "en"))
        + "</body></html>"
    )
    # Only the last sheet of the second language should omit a hard page break.
    doc = doc.replace(".page:last-of-type", "section:last-child .page:last-of-type")
    page = browser.new_page(offline=True)
    try:
        for attempt in range(3):
            result.write_text(doc, encoding="utf8", newline="\n")
            page.goto(result.as_uri())
            page.emulate_media(media="print")
            page.evaluate(
                """async()=>{await document.fonts.ready;await Promise.all([...document.images].map(x=>x.decode()))}"""
            )
            sizes = page.evaluate(
                """()=>[...document.querySelectorAll('.page')].map(el=>[el.id,el.getBoundingClientRect().bottom-el.querySelector('footer').getBoundingClientRect().bottom,el.scrollWidth-el.clientWidth,el.querySelector('img')?.clientHeight])"""
            )
            failed = [a for a in sizes if a[1] < 36 or a[2] > 1]
            if not failed:
                break
            if attempt == 2:
                raise RuntimeError(failed)
            for k, gap, over, h in failed:
                if not h or over > 1 or h + gap < 240:
                    raise RuntimeError([k, gap, over, h])
                doc = re.sub(
                    '(<article class="page" id="'
                    + k
                    + '".*?<img[^>]*max-height:)[0-9.]+mm',
                    lambda m: m[1] + str(round((h - 48 + gap) * 25.4 / 96, 1)) + "mm",
                    doc,
                    count=1,
                    flags=re.S,
                )
        pdf = folder / "IL-TOUCH-Guide.pdf"
        page.pdf(
            path=pdf,
            print_background=True,
            prefer_css_page_size=True,
            outline=True,
            tagged=True,
        )
        assert len(PdfReader(pdf).pages) == 30
        with pymupdf.open(pdf) as reader:
            assert len(reader) == 30
            for i, sheet in enumerate(reader, 1):
                words = sheet.get_text()
                assert f"{i:02} / 30" in words and "IL TOUCH" in words, (
                    i,
                    words[:65],
                    words[-50:],
                )
                assert all(
                    0 <= b[0]
                    and b[2] <= sheet.rect.width + 1
                    and b[3] <= sheet.rect.height + 1
                    for b in sheet.get_text("blocks")
                )
                assert len(sheet.get_links()) >= 2, (i, sheet.get_links())
        print(
            "PASS 30 manual pages, navigation, text boundaries and page numbers",
            flush=True,
        )
    finally:
        page.close()
