"use strict";
let selectedItem = "",
  pageIndex = 0,
  baselineItem = "";
const pageSize = 20;
function labelStudy() {
  $("job").placeholder = T("검토명 입력|Study name");
  $("filter").placeholder = T("품목명 검색|Find item");
  $("sku").textContent = selectedItem;
  $("identity").textContent = [
    $("job").value.trim(),
    selectedItem,
    new Date().toLocaleDateString(en ? "en-CA" : "ko-KR"),
  ]
    .filter(Boolean)
    .join(" · ");
}
$("job").oninput = labelStudy;
function guard() {
  const [w, e] = geometry();
  const invalid = !(w >= 1 && w <= 2000 && Math.abs(e) <= w / 2);
  const warn = invalid || e !== 0;
  $("offsetWarn").hidden = !warn;
  $("offsetWarn").textContent = invalid
    ? T(
        "접촉점 간격과 중심 편차를 확인하세요. 저장과 출력을 중단했습니다.|Check geometry before saving or exporting.",
      )
    : T(
        "중심 편차가 있습니다. 위아래 동역학 수치와 후보는 중심 파지 전용입니다. 자동 적용을 중단했습니다. 아래 별도 정적 검사를 확인하세요.|Off-centre load. Dynamic results assume a centred grasp. Applying candidates is disabled. Check the static result below.",
      );
  $("apply").disabled = dirty || warn || !r.best;
  $("balance").disabled =
    dirty || warn || !r.balanced || r.balanced.F === p.force;
  for (const k of ["pdf", "save", "saveBatch", "auditDownload", "csv"])
    $(k).disabled = dirty || invalid;
  for (const k of ["play", "progress", "home"]) $(k).disabled = dirty;
}
function setList(b) {
  batchData = b;
  pageIndex = 0;
  $("filter").value = "";
  $("reason").value = "";
  $("batchResult").hidden = !b;
  if (b) showBatch();
}
function filtered() {
  const search = $("filter").value.trim().toLowerCase(),
    mode = $("reason").value;
  return batchData.rows.filter(
    (x) =>
      x.id.toLowerCase().includes(search) &&
      (!mode || (x.reason === "ok") === (mode === "ok")),
  );
}
const reasonText = {
  ok: "가능|Feasible",
  drive: "구동 한도|Drive",
  pressure: "압력 한도|Pressure",
  step: "설정 단위|Step",
};
function listTable(rows, print = false) {
  const heads = [
    "ID",
    "kg",
    "μ",
    "mm²",
    "kPa",
    "m/s²",
    "구간 N|Range N",
    "그룹 N|Group N",
    "판정|Limit",
  ];
  const html = rows.map((x, j) => {
    const cells = [
      x.p.mass,
      x.p.mu,
      x.p.area,
      x.p.cap,
      x.p.acc,
      x.reason === "ok" ? x.first + " – " + x.last : "—",
      x.group ? "G" + x.group + " · " + x.command : "—",
      T(reasonText[x.reason]),
    ];
    return (
      '<tr class="' +
      (selectedItem === x.id ? "chosen" : "") +
      '"><td>' +
      (print ? x.id : '<button data-index="' + j + '">' + x.id + "</button>") +
      "</td>" +
      cells.map((v) => "<td>" + v + "</td>").join("") +
      "</tr>"
    );
  });
  return (
    "<table><thead><tr>" +
    heads.map((x) => "<th>" + (x.includes("|") ? T(x) : x) + "</th>").join("") +
    "</tr></thead><tbody>" +
    html.join("") +
    "</tbody></table>"
  );
}
function showBatch() {
  const b = batchData,
    rows = filtered(),
    total = Math.ceil(rows.length / pageSize);
  pageIndex = Math.max(0, Math.min(total - 1, pageIndex));
  const visible = rows.slice(pageIndex * pageSize, (pageIndex + 1) * pageSize);
  $("batchResult").hidden = false;
  $("summary").textContent =
    T("전체 중 가능 |Feasible ") +
    b.count +
    "/" +
    b.rows.length +
    T(" · 전체 공통 | · Common ") +
    (b.first <= b.last ? b.first + " – " + b.last + " N" : T("없음|None")) +
    T(" · 가능 품목 최소 설정 수 | · Minimum settings for feasible items ") +
    b.groups.length +
    " · " +
    b.groups
      .slice(0, 5)
      .map((g) => "G" + g.id + " " + g.command + " N")
      .join(" / ") +
    (b.groups.length > 5 ? " …" : "");
  $("pageInfo").textContent =
    rows.length +
    T("건 · | items · ") +
    (total ? pageIndex + 1 : 0) +
    " / " +
    total;
  $("prev").disabled = pageIndex === 0;
  $("next").disabled = pageIndex + 1 >= total;
  $("decisionPdf").disabled=dirty;
  window.renderDecision();
  $("batchPdf").disabled = !rows.length;
  $("grid").innerHTML = rows.length
    ? listTable(visible)
    : T("검색 조건을 바꿔보세요.|No matches. Change the filter.");
  $("grid").scrollTop = 0;
  for (const btn of $("grid").querySelectorAll("button")) {
    btn.disabled = dirty;
    btn.onclick = () => {
      const x = visible[+btn.dataset.index];
      baseline = { ...p };
      baselineItem = selectedItem;
      selectedItem = x.id;
      fill({ ...x.p, force: x.command ?? x.p.force });
      $("study").scrollIntoView({ block: "start" });
    };
  }
}
$("filter").oninput = $("reason").onchange = () => {
  pageIndex = 0;
  showBatch();
};
on("prev", () => {
  pageIndex--;
  showBatch();
});
on("next", () => {
  pageIndex++;
  showBatch();
});
on("dismiss", () => setList(null));
function printList() {
  const box = $("listPrint"),
    rows = filtered(),
    n = rows.some((x) => x.id.length > 17) ? 8 : 14,
    pages = Math.ceil(rows.length / n);
  const base = batchData.source.base;
  const snapshot = ["max", "step", "gain", "initial", "dm", "du", "df"]
    .map((k) => {
      const [, l, u] = specs.find((x) => x[0] === k);
      return T(l) + " " + base[k] + " " + u;
    })
    .join(" · ");
  box.replaceChildren();
  for (let i = 0; i < pages; i++) {
    const page = document.createElement("div");
    page.className = "sheet";
    page.innerHTML =
      '<div class="bar"><strong>IL GRIP · 1.0 R3</strong><span>' +
      new Date().toLocaleDateString(en ? "en-CA" : "ko-KR") +
      "　" +
      (i + 1) +
      " / " +
      pages +
      "</span></div><h2></h2><p></p><p></p>" +
      listTable(rows.slice(i * n, (i + 1) * n), true) +
      "<p></p>";
    page.querySelector("h2").textContent =
      $("job").value.trim() || T("품목별 파지 검토|Item study");
    const notes = page.querySelectorAll("p");
    notes[0].textContent =
      T("출력 |Included ") +
      rows.length +
      "/" +
      batchData.rows.length +
      T(
        " · 그룹은 전체 목록 기준 · 중심 파지 검토용| · Groups based on full list · Centred grasp study",
      );
    notes[1].textContent = snapshot;
    notes[2].textContent = T(
      "질량·마찰·힘의 오차 범위를 적용했습니다. 그룹 값은 양쪽 합산 명령입니다. 압력은 평균값이며 실물 안전성을 보증하지 않습니다.|Bounds include mass, friction and force errors. Commands are total forces. Average pressure only. No hardware assurance.",
    );
    box.append(page);
  }
  document.body.classList.add("listMode");
  window.print();
}
on("batchPdf", printList);
function saveStudy(withItems) {
  const doc = {
    version: "IL-GRIP-10",
    p,
    baseline,
    geometry: geometry(),
    name: $("job").value.trim(),
    item: selectedItem,
    baselineItem,
  };
  if (withItems) doc.batch = batchData.source;
  download(
    "IL-GRIP-" + (withItems ? "list-" : "") + p.seed + ".json",
    JSON.stringify(doc, null, 2),
    "application/json",
  );
}
on("saveBatch", () => saveStudy(true));

window.addEventListener("afterprint", () => {
  document.body.classList.remove("listMode");
  $("listPrint").replaceChildren();
});
