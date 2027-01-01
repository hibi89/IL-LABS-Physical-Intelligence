function download(name, text, type = "text/csv") {
  const a = document.createElement("a");
  a.download = name;
  a.href = URL.createObjectURL(
    new Blob(
      [
        type === "text/csv" && !text.startsWith("\ufeff")
          ? "\ufeff" + text
          : text,
      ],
      { type },
    ),
  );
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
let batchData = null;
function geometry() {
  return [$("span").valueAsNumber, $("offset").valueAsNumber];
}
function updateOffset() {
  guard();
  try {
    const [w, e] = geometry(),
      d = eccentric(p, w, e);
    $("loads").textContent =
      "W " +
      w +
      " mm · e " +
      e +
      " mm · " +
      T("수직 하중 좌/우 |Vertical L/R ") +
      fmt(d.left) +
      " / " +
      fmt(d.right) +
      " N · " +
      T("필요 악력 |Required grip ") +
      fmt(d.ratio) +
      "× · " +
      T("정적 구간 |Static window ") +
      (d.first <= d.last ? d.first + " – " + d.last + " N" : T("없음|None")) +
      " · " +
      T("최대 편차 |Max offset ") +
      (d.maxOffset === null
        ? "—"
        : Math.floor(d.maxOffset * 100) / 100 + " mm");
    $("save").disabled = dirty;
  } catch {
    $("loads").textContent = T(
      "간격은 1~2000 mm, 편차는 간격의 절반 이내로 입력하세요.|Enter span 1–2000 mm and offset within half the span.",
    );
    $("save").disabled = true;
  }
}
$("span").oninput = $("offset").oninput = updateOffset;
function review() {
  updateOffset();
  updateAudit();
  labelStudy();
  guard();
  $("advice").textContent =
    T("개별 한계 · 최대 질량 |Separate limits · Max mass ") +
    fmt(r.massLimit) +
    " kg · " +
    T("최대 가속도 |Max acceleration ") +
    (r.ceilingAcc < 0.5
      ? T("범위 밖|Infeasible")
      : fmt(Math.min(9, r.ceilingAcc)) + " m/s²") +
    " · " +
    T("필요 면적/패드 |Min area/pad ") +
    (r.first > p.max
      ? T("힘 부족|Drive limit")
      : Math.ceil(r.areaNeeded) + " mm²");
  if (batchData) showBatch();
  $("restore").disabled = !baseline;
  $("interval").textContent = r.best
    ? T("설정 가능 구간 |Command range ") + r.first + " – " + r.last + " N"
    : r.lower > p.max
      ? T("필요 힘이 명령 한도를 넘습니다.|Required grip exceeds maximum.")
      : r.lower > r.pressureMax
        ? T(
            "압력 한도와 마찰 조건이 충돌합니다.|Friction and pressure constraints conflict.",
          )
        : T("악력 설정 간격을 줄이세요.|Reduce the command step.");
  const gauge = $("windowGauge");
  gauge.hidden = !r.best;
  if (r.best) {
    const pct = n => (100 * n / p.max) + "%";
    gauge.style.setProperty("--start", pct(r.first));
    gauge.style.setProperty("--size", pct(r.last - r.first));
    gauge.style.setProperty("--current", pct(p.force));
    const cents = Math.round(p.force * 100);
    const aligned = p.force === cents / 100 && cents % Math.round(p.step * 100) === 0;
    const state = p.force < r.first ? T("하한 미만|Below range")
      : p.force > r.last ? T("상한 초과|Above range")
      : !aligned ? T("설정 간격 불일치|Off step")
      : T("구간 내|In range");
    $("gaugeCaption").textContent = T("중심 파지 기준 · 현재 |Centred · ") + state
      + "  /  0–" + p.max + " N";
  }
  $("nominal").textContent =
    T("공칭 하한 |Nominal minimum ") +
    fmt(r.min) +
    " N · " +
    T("현재 압력 |Pressure ") +
    fmt(r.current.pressure) +
    " kPa";
  const cols = [
    "조건|Case",
    "악력 N|Grip N",
    "미끄럼|Slip",
    "이탈|Detach",
    "압력 초과|Pressure",
    "하나 이상|Either",
    "공칭 kPa|Nominal kPa",
  ];
  const rows = [];
  function record(name, a) {
    rows.push([
      T(name),
      fmt(a.F),
      probability(a.probability.slip),
      probability(a.probability.drop),
      probability(a.probability.press),
      probability(a.probability.fail),
      fmt(a.pressure),
    ]);
  }
  if (baseline) record("저장 기준|Baseline", analyze(baseline).current);
  record("현재|Current", r.current);
  if (r.best) record("후보|Candidate", r.best);
  if (r.balanced && r.best.F !== r.balanced.F)
    record("균형|Balanced", r.balanced);
  $("table").innerHTML =
    "<table><thead><tr>" +
    cols.map((x) => "<th>" + T(x) + "</th>").join("") +
    "</tr></thead><tbody>" +
    rows
      .map(
        (row) =>
          "<tr>" + row.map((x) => "<td>" + x + "</td>").join("") + "</tr>",
      )
      .join("") +
    "</tbody></table>";
  const changes = baseline
    ? specs
        .filter(([k]) => p[k] !== baseline[k])
        .map(([k, l]) => T(l) + " " + fmt(baseline[k]) + " → " + fmt(p[k]))
        .join(" · ")
    : "";
  $("delta").textContent =
    (baseline && baselineItem
      ? T("기준 품목 |Baseline item ") + baselineItem + " · "
      : "") +
    (changes ? changes + " / " : "") +
    T("오차 반영 하한 |Bounded minimum ") +
    fmt(r.lower) +
    " N · " +
    T("압력 기준 상한 |Pressure ceiling ") +
    fmt(r.pressureMax) +
    " N · " +
    T("최악 조합 이동량(이탈 거리로 제한) |Worst slip (capped) ") +
    fmt(r.worst) +
    " mm";
  $("evaluation").hidden = !evaluation;
  if (evaluation) {
    const e = evaluation;
    $("use").disabled =
      p.mu === e.p.mu &&
      p.gain === e.p.gain &&
      p.du === e.p.du &&
      p.df === e.p.df;
    $("ev").textContent =
      (e.synthetic
        ? T("[합성 예시] 동봉값 일치 · |[Synthetic example] matches supplied values · ")
        : T("[사용자 자료 · 출처 미확인] |[User data · unverified] ")) +
      T("범위 추정 |Fit ") +
      e.fit +
      T("건 · 별도 평가 | · Test ") +
      e.n +
      T("건 · 미끄럼 오분류 | · Slip errors ") +
      e.slipErrors +
      T(" · 이탈 오분류 | · Detach errors ") +
      e.dropErrors +
      T(" · 이탈 놓침 | · Missed detach ") +
      (e.positives ? e.dropMiss + "/" + e.positives : T("미검증|Untested")) +
      T(" · 미끄럼 놓침 | · Missed slip ") + e.miss +
      T(" · 설정 단위 밖 | · Off grid ") + e.offGrid +
      T(" · 관측 범위 밖 | · Outside fit ") +
      e.outside +
      T(" · 계산 구간 내 미끄럼 | · Slip inside window ") +
      (e.inside ? e.contrary + "/" + e.inside : T("미검증 (0건)|Untested (0)")) +
      (e.contrary || e.slipErrors || e.dropErrors || e.outside || e.offGrid
        ? T(" · 시험 기록과 불일치, 검토 필요| · Disagreement, review required")
        : T(" · 일치해도 장비 검증 필요| · Hardware verification required")) +
      "\nμ " +
      fmt(e.p.mu) +
      " ±" +
      fmt(e.p.du) +
      "% · " +
      T("힘 배율 |Gain ") +
      fmt(e.p.gain) +
      " ±" +
      fmt(e.p.df) +
      "% · " +
      T(
        "관측 범위는 미래의 한계가 아닙니다. 시험 원자료는 프로젝트에 저장되지 않습니다.|Observed limits may not hold in future. Projects exclude test logs.",
      );
  }
}
function fill(obj) {
  for (const [k] of specs) $(k).value = obj[k];
  $("preset").value = 3;
  run();
}
on("pin", () => {
  baselineItem = selectedItem;
  baseline = { ...p };
  review();
});
on("restore", () => {
  selectedItem = baselineItem;
  fill(baseline);
});
on("save", () => saveStudy(false));
on("load", () => $("file").click());
on("bench", () => $("log").click());
on("template", () => download("measurements.csv", header + "\r\n"));
for (const id of ["file", "log"]) {
  $(id).onchange = async () => {
    const f = $(id).files[0];
    if (!f) return;
    $(id).value = "";
    if (id === "log") {
      evaluation = null;
      review();
    }
    const model = p;
    try {
      if (f.size > (id === "file" ? 3000000 : 1000000))
        throw Error(id === "file" ? "3 MB" : "1 MB");
      const text = await f.text();
      if (model !== p || (id === "log" && dirty)) throw Error("stale");
      if (id === "file") {
        const doc = project(text);
        baseline = doc.baseline;
        baselineItem = doc.baselineItem;
        selectedItem = doc.item;
        $("job").value = doc.name;
        setList(doc.batch);
        [$("span").value, $("offset").value] = doc.geometry;
        fill(doc.p);
      } else {
        evaluation = readBench(text, p);
        review();
      }
      $("status").textContent = T("불러왔습니다.|Loaded.");
    } catch (e) {
      $("status").textContent =
        T("읽기 실패 · 기존 설정 유지 |Could not load. Settings retained. ") +
        e.message.slice(0, 100);
    }
  };
}
on("use", () => {
  const e = evaluation;
  baselineItem = selectedItem;
  baseline = { ...p };
  fill(e.p);
  evaluation = e;
  review();
  $("use").disabled = true;
  $("status").textContent = T(
    "관측 범위 적용 · 이전 조건을 기준으로 저장했습니다.|Observed range applied. Previous settings pinned.",
  );
});
on("export", () =>
  download(
    "errortable.csv",
    [
      "id,command_N,mass_kg,predicted_slip,predicted_detach,observed_slip,observed_detach,outside_fit,inside_window,in_continuous_range,on_grid,miss_slip,miss_detach,origin",
      ...evaluation.results.map((x) =>
        [
          x.id,
          x.cmd,
          x.m,
          x.slip,
          x.drop,
          x.a,
          x.b,
          +x.outside,
          +x.inWindow, +x.continuous, +x.onGrid, +(x.a&&!x.slip), +(x.b&&!x.drop),evaluation.synthetic?"synthetic_match":"unverified",
        ].join(","),
      ),
    ].join("\r\n"),
  ),
);
const sampleItems = [
  batchHeader,
  "Box-A,0.5,0.4,400,38,2",
  "Box-B,0.54,0.42,410,39,2",
  "Tray-A,0.32,0.6,300,24,1",
  "Tray-B,0.33,0.59,300,23,1",
  "Cup,0.45,0.27,200,25,1",
  "Heavy,3,0.18,800,200,2",
].join("\r\n");
on("sample", () => download("items.csv", sampleItems));
on("batch", () => $("items").click());
$("items").onchange = async () => {
  const f = $("items").files[0];
  if (!f) return;
  $("items").value = "";

  const obj = p;
  try {
    if (f.size > 1000000) throw Error("1 MB");
    const text = await f.text();
    if (obj !== p || dirty) throw Error("stale");
    setList(screenItems(text, p));
    $("status").textContent = "";
  } catch (err) {
    $("status").textContent =
      T(
        "새 목록 읽기 실패 · 기존 결과 유지 |Import failed. Previous results retained. ",
      ) + err.message;
  }
};
on("batchExport", () => {
  const keys = Object.keys(ranges);
  download(
    "IL-GRIP-items.csv",
    [
      "id," +
        keys.join(",") +
        ",result,first_N,last_N,max_kg,max_acc_in_model,min_pad_mm2,group,group_command_N,balanced_N",
      ...batchData.rows.map((x) =>
        [
          x.id,
          ...keys.map((k) => x.p[k]),
          x.reason,
          x.reason === "ok" ? x.first : "",
          x.reason === "ok" ? x.last : "",
          x.massLimit,
          x.ceilingAcc >= 0.5 ? Math.min(9, x.ceilingAcc) : "",
          x.first <= x.p.max ? Math.ceil(x.areaNeeded) : "",
          x.group ?? "",
          x.command ?? "",
          reserve(x, x.p) ?? "",
        ].join(","),
      ),
    ].join("\r\n"),
  );
});
labels();
preset(0);
