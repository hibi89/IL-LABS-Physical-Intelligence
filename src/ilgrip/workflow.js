function download(name, text, type = "text/csv") {
  const a = document.createElement("a");
  a.download = name;
  a.href = URL.createObjectURL(new Blob([text], { type }));
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
function review() {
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
    "합집합|Either",
    "공칭 kPa|Nominal kPa",
  ];
  const rows = [];
  function record(name, a) {
    rows.push([
      T(name),
      fmt(a.F),
      pct(a.slip),
      pct(a.drop),
      pct(a.press),
      pct(a.fail),
      fmt(a.pressure),
    ]);
  }
  if (baseline) record("저장 기준|Baseline", analyze(baseline).current);
  record("현재|Current", r.current);
  if (r.best) record("후보|Candidate", r.best);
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
    $("ev").textContent =
      T("범위 추정 |Fit ") +
      e.fit +
      T("건 · 별도 평가 | · Test ") +
      e.n +
      T("건 · 미끄럼 오분류 | · Slip errors ") +
      e.slipErrors +
      T(" · 이탈 오분류 | · Detach errors ") +
      e.dropErrors +
      T(" · 이탈 놓침 | · Missed detach ") +
      e.dropMiss +
      "/" +
      e.positives +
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
        "관측 범위는 미래의 한계가 아닙니다. 아래 분석에는 적용 버튼을 누른 뒤 반영됩니다.|Observed limits may not hold in future. Apply to update the analysis below.",
      );
  }
}
function fill(obj) {
  for (const [k] of specs) $(k).value = obj[k];
  $("preset").value = 3;
  run();
}
on("pin", () => {
  baseline = { ...p };
  review();
});
on("restore", () => fill(baseline));
on("save", () =>
  download(
    "IL-GRIP-" + p.seed + ".json",
    JSON.stringify({ version: "IL-GRIP-02", p, baseline }, null, 2),
    "application/json",
  ),
);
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
      if (f.size > 1000000) throw Error("1 MB");
      const text = await f.text();
      if (model !== p || (id === "log" && dirty)) throw Error("stale");
      if (id === "file") {
        const doc = project(text);
        baseline = doc.baseline;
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
  baseline = { ...p };
  fill(e.p);
  $("status").textContent = T(
    "관측 범위 적용 · 이전 조건을 기준으로 저장했습니다.|Observed range applied. Previous settings pinned.",
  );
});
on("export", () =>
  download(
    "evaluation.csv",
    [
      "id,command_N,mass_kg,predicted_slip,predicted_detach,observed_slip,observed_detach",
      ...evaluation.results.map((x) =>
        [x.id, x.cmd, x.m, x.slip, x.drop, x.a, x.b].join(","),
      ),
    ].join("\r\n"),
  ),
);
labels();
preset(0);
