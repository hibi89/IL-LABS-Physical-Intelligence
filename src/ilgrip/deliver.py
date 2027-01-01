"""Build the buyer archive with no development or test dependencies at runtime."""

import json
from pathlib import Path
import html, re, sys, zipfile, hashlib
from playwright.sync_api import sync_playwright
import pymupdf

src = Path(__file__).resolve().parent
out = Path(sys.argv[1]).resolve()
guide = (src / "Guide.txt").read_text(encoding="utf8")
parts = re.split(r"(?m)^(?=0[1-7]  )", guide)
assert len(parts) == 8
style = """@page{size:A4;margin:17mm 18mm}body{margin:0;font-family:'Malgun Gothic',sans-serif;color:#20242a;line-height:1.7;font-size:14px}article{break-after:page}article:last-child{break-after:auto}header{border-bottom:2px solid #ff702e;padding-bottom:9px;font-weight:bold;color:#ba430e}span{float:right}h1{margin:18px 0 6px;font-size:25px}h2{font-size:19px;margin:17px 0 6px}p{margin:6px 0;overflow-wrap:anywhere}aside{padding:12px 16px;background:#fff3e9;border-left:4px solid #ba430e}b{color:#ba430e}"""


def section(i):
    label, *body = parts[i].strip().splitlines()
    return (
        "<h2>"
        + html.escape(label)
        + "</h2>"
        + "".join("<p>" + html.escape(line) + "</p>" for line in body if line)
    )


pages = [
    "<h1>이용자 설명서</h1><aside>"
    + html.escape(parts[0].splitlines()[1])
    + "</aside>"
    + section(1)
    + section(2),
    section(3) + section(4),
    section(5),
    section(6) + section(7),
]
with sync_playwright() as api:
    browser = api.chromium.launch(channel="chrome")
    tab = browser.new_page(offline=True)
    tab.set_content(
        '<meta charset="utf-8"><style>'
        + style
        + "</style>"
        + "".join(
            f"<article><header>IL GRIP　 /　 DESIGN REVIEW 1.0 R3<span>{i}　/　4</span></header>{v}</article>"
            for i, v in enumerate(pages, 1)
        )
    )
    tab.pdf(path=out / "Guide.pdf", prefer_css_page_size=True, print_background=True)
    browser.close()
with pymupdf.open(out / "Guide.pdf") as d:
    print("Guide pages", len(d), flush=True)
    assert len(d) == 4 and all(
        k in pg.get_text()
        for k, pg in zip(["이용자 설명서", "마찰", "CSV", "문제 해결"], d)
    )

intro = """IL GRIP 1.0 R3  |  설계 검토용
ZIP 전체를 먼저 풀어 주세요. IL-GRIP.html을 Chrome 또는 Edge로 열면 바로 사용할 수 있습니다.
설치는 선택입니다. 인터넷 연결이나 계정, Python이 필요하지 않습니다.

1. 엔진 자가검사를 눌러 10개 예제의 결과를 확인합니다.
2. 포장 상자 예시에서 검은 표식(15 N)과 주황색 중심 파지 구간(20.4~28.9 N)을 확인하고 균형 후보 24.3 N과 비교합니다.
3. 01_입력양식의 Items.csv를 품목 일괄 비교로 불러오세요. 6개 중 4개가 가능하고 설정은 2종입니다.
4. 단일 PDF와 목록 PDF를 구분해 A4로 저장하세요. 더 자세한 사용법은 이용자 설명서.pdf에 있습니다.

R3는 기존 1.0 및 R1과 별도로 설치됩니다. 시작 메뉴에서 IL GRIP 1.0 R3를 여세요.
접촉부 확대와 0.25×로 미끄러짐을 살펴보세요. WebGL2를 쓸 수 없으면 2D로 전환됩니다.
형상과 축척은 설명용이며 이탈 후 낙하는 연출입니다. 기존 프로젝트 JSON을 그대로 열 수 있습니다.

01_입력양식   빈 CSV와 가상 예제
02_결과예시   초기 분석·그룹·검산표·합성 시험 대조 예시
03_Windows   선택형 설치 파일입니다. 서명 없는 파일이므로 차단되면 실행하지 말고 HTML을 사용하세요.

중심을 맞춘 평행 두 패드의 수직 이송 조건을 비교하는 도구입니다. 실제 장비의 안전, 파손, 수율은 보증하지 않습니다.
"""
files = {
    "Three-LICENSE.txt": (src / "Three-LICENSE.txt").read_bytes(),
    "00_먼저 읽기.txt": intro.encode("utf-8-sig"),
    "IL-GRIP.html": (out / "IL-GRIP.html").read_bytes(),
    "이용자 설명서.pdf": (out / "Guide.pdf").read_bytes(),
    "03_Windows/IL-GRIP-Setup.exe": (out / "IL-GRIP-Setup.exe").read_bytes(),
}
for f in ["Items.csv", "example-synthetic.csv"]:
    raw = ((src if f == "example-synthetic.csv" else out) / f).read_text(encoding="utf-8-sig")
    files["01_입력양식/" + f] = raw.encode("utf-8-sig")
    files[
        "01_입력양식/" + ("blank-items.csv" if f == "Items.csv" else "blank-tests.csv")
    ] = (raw.splitlines()[0] + "\r\n").encode("utf-8-sig")
for f in ["Example.pdf", "English.pdf", "Validation.pdf", "Audit.csv", "Groups.csv"]:
    files["02_결과예시/" + f] = (out / f).read_bytes()
files["01_입력양식/changeover.json"] = json.dumps({"version":"IL-GRIP-10","p":dict(mass=.5,mu=.5,area=500,cap=20,force=18,max=50,speed=.25,acc=2,travel=12,seed=11601,initial=100,ramp=50,kinetic=100,gain=1,cruise=.25,hold=.4,dm=0,du=0,df=0,step=.01),"baseline":None,"geometry":[80,0],"name":"","item":"","baselineItem":""}).encode()
rows = ["id,mass_kg,mu,area_mm2,limit_kPa,acc_m_s2","Carton,0.5,0.5,500,20,2","Bottle,0.75,0.5,500,25,2","Jar,0.95,0.5,500,30,2","Bulk,2,0.5,500,20,2"]
for i,name in enumerate(["common","split","blocked"],3):
    files["01_입력양식/"+name+".csv"] = ("\r\n".join(rows[:i])+"\r\n").encode()
files["00_먼저 읽기.txt"] += """
처음 인계할 때 / First changeover
01 폴더의 changeover.json을 열고 common.csv → split.csv → blocked.csv를 하나씩 품목표로 읽으세요.
공통 범위 → 두 그룹 → 개별 불가가 추가됩니다. 요약을 인쇄하고 전체 CSV를 함께 넘기세요.
시험용 오차 0%를 장비 허용차로 교체하세요. 장비에서 패드·마찰·실제 힘·자국·이탈을 따로 확인하세요.
이전 시험은 다시 읽으세요. 0건은 미검증입니다. 경계 판정 및 예제 식별이 변경됐습니다.
Load changeover.json then review common.csv, split.csv and blocked.csv separately.
Print the decision and include all CSV rows. Replace zero tolerances with measured bounds.
Reimport old tests. Empty subsets are unverified. No validation on your hardware.
""".encode()
archive = out / "IL-GRIP-1.0-R3.zip"
with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
    for k, v in files.items():
        z.writestr(k, v)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None and all(z.read(f) == v for f, v in files.items())
print(len(files), "files verified", hashlib.sha256(archive.read_bytes()).hexdigest())
