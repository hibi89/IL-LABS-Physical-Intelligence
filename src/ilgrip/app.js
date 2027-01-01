const $ = (id) => document.getElementById(id),
  on = (id, fn) => ($(id).onclick = fn);
let en = false,
  p,
  r,
  dirty = false,
  raf = 0;
const T = (s) => s.split("|")[+en],
  fmt = (x) => +x.toFixed(4),
  pct = (n) => (n / 100).toFixed(2) + "%";
function probability(x) {
  if (x > 0 && x < 0.00005) return "<0.005%";
  if (x < 1 && x > 0.99995) return ">99.995%";
  return (100 * x).toFixed(2) + "%";
}
let baseline = null,
  evaluation = null;
const specs = [
  ["mass", "질량|Mass", "kg", 0.01, 20],
  ["mu", "마찰계수|Friction", "μ", 0.02, 2],
  ["area", "패드당 면적|Area per pad", "mm²", 1, 10000],
  ["cap", "허용 압력|Limit", "kPa", 1, 5000],
  ["force", "총 악력|Total grip", "N", 0.01, 1000],
  ["max", "최대 악력|Max grip", "N", 1, 1000],
  ["speed", "목표 속도|Speed", "m/s", 0.01, 2],
  ["acc", "가속도|Accel.", "m/s²", 0.5, 9],
  ["travel", "이탈 거리|Slip limit", "mm", 1, 200],
  ["seed", "난수 시드|Seed", "", 1, 2147483647],
];
for (const [k, l, u] of [
  ["initial", "상승 시작 힘|Initial grip", "%"],
  ["ramp", "힘 상승 시간|Ramp", "ms"],
  ["kinetic", "동/정 마찰비|Kinetic/static", "%"],
  ["gain", "실제/명령 힘|Force gain", "×"],
  ["cruise", "등속 시간|Cruise", "s"],
  ["hold", "정지 관찰|Hold", "s"],
  ["dm", "질량 오차|Mass ±", "%"],
  ["du", "마찰 오차|Friction ±", "%"],
  ["df", "힘 오차|Force ±", "%"],
  ["step", "설정 단위|Step", "N"],
])
  specs.push([k, l, u, ...ranges[k]]);
const examples = [
  ["포장 상자|Carton", 0.5, 0.4, 400, 38, 15, 50, 0.25, 2, 12, 11601],
  [
    "미끄러운 부품|Slippery part",
    0.9,
    0.18,
    300,
    230,
    35,
    120,
    0.4,
    3,
    10,
    11601,
  ],
  ["얇은 용기|Thin container", 0.45, 0.27, 200, 25, 19, 45, 0.15, 1, 8, 11601],
];
function labels() {
  document.documentElement.lang = en ? "en" : "ko";
  document
    .querySelectorAll("[data-t]")
    .forEach((a) => (a.textContent = T(a.dataset.t)));
  $("lang").textContent = en ? "한국어" : "English";
  $("preset").innerHTML =
    examples
      .map((a, i) => '<option value="' + i + '">' + T(a[0]) + "</option>")
      .join("") +
    '<option value="3" disabled>' +
    T("직접 입력|Custom") +
    "</option>";
  specs.forEach(
    ([id, name, u]) => ($("l" + id).textContent = T(name) + " " + u),
  );
  $("limits").textContent = T(
    "연구용 추정치입니다. 압력 초과는 파손 확률이 아닙니다. 장비 설정 전 실측이 필요합니다.|Research estimate. Pressure exceedance does not predict breakage. Verify on hardware before use.",
  );
  $("method").textContent = T(
    "양쪽 합산 명령 F에 실제/명령 비율을 곱합니다. 시작 힘에서 정마찰이 m(9.81+a)보다 작으면 미끄러집니다. 실제 힘은 선형 상승합니다. 압력 상한은 완전 압착 시 500 × 실제 힘 / 패드당 면적 kPa입니다. 질량·마찰·힘의 독립 균등 오차를 적분하고, 후보는 전체 입력 범위의 양 끝으로 계산합니다. 회전·변형·충돌 제외. |Total command times gain gives actual grip. Slip starts if static friction at lift onset is below m(9.81+a). Linear force ramp. Peak pressure bound 500 × full grip / pad area in kPa. Integrated uniform independent mass, friction and grip. Candidates use worst corners. No rotation, deformation or collision.",
  );
  $("printMethod").textContent = $("method").textContent;
  $("instructions").textContent = T(
    "상자가 손에서 빠질 때 어느 힘부터 시험할지 살펴보세요. 포장 상자 예시를 고르거나 패드 한쪽의 접촉 면적과 양쪽을 합한 악력을 입력한 뒤 분석을 실행하세요. 예시 값은 가정입니다. ▶로 공칭 조건을 재생하고 그림을 끌어 회전하세요. 크기와 이동은 보기용 축척입니다. 후보가 없으면 패드 면적이나 마찰 조건을 재검토하세요. 초기화로 예시를 복원합니다. 보고서 PDF를 누르고 인쇄 대상에서 PDF로 저장을 고르세요. 엔진 자가검사에서 10개 기준 예제를 확인할 수 있습니다. 저장은 현재 설정과 비교 기준을 JSON으로 보관합니다. 품목 목록까지 보관하려면 목록 포함 저장을 누르세요. 품목 예시로 일괄 비교를, 양식 받기로 시험 기록 대조를 시작하세요. 이동량은 이탈 거리에서 표시를 제한합니다.|Choose a preset or enter one pad area and the sum of both forces. Run the analysis. Examples are hypothetical. Play nominal motion and drag to rotate. Scale is illustrative. Review friction or area if no force passes. Reset restores the example. Select Save as PDF in the print dialog. Engine check runs 10 fixed examples. Save stores settings and baseline. Save with items includes the list. Use Sample items for batch analysis and Template for trials.",
  );
}
for (const [id, name, u, min, max] of specs) {
  $(id in defaults ? "extra" : "fields").insertAdjacentHTML(
    "beforeend",
    '<label><span id="l' +
      id +
      '"></span><input required type="number" id="' +
      id +
      '" min="' +
      min +
      '" max="' +
      max +
      '" step="' +
      (id === "seed" ? 1 : "any") +
      '"></label>',
  );
  $(id).addEventListener("invalid", () => {
    if (id in defaults) $("advanced").open = true;
  });
  $(id).oninput = () => {
    $("preset").value = "3";
    mark(true);
  };
}
function mark(v) {
  dirty = v;
  for(const key of ['play','rate','progress']) $(key).disabled=v;
  document.querySelector('.rig').style.visibility=v?'hidden':'visible';
  $('state').style.visibility=$('clock').style.visibility=v?'hidden':'visible';
  if (v) $("status").textContent = "";
  $("auditDownload").disabled = v;
  $("balance").disabled = v || !r?.balanced;
  document.body.classList.toggle("pending", v);
  if (batchData) showBatch();
  if (v) {
    evaluation = null;
    $("evaluation").hidden = true;
    stop();
  }
  $("dirty").hidden = !v;
  $("warn").textContent = "";
  for (const id of ["csv", "pdf", "apply", "pin", "save", "bench", "batch"])
    $(id).disabled = v || (id === "apply" && !r.best);
  guard();
}
function stop() {
  cancelAnimationFrame(raf);
  raf = 0;
  $("play").textContent = "▶";
}
function run() {
  const next = Object.fromEntries(specs.map(([k]) => [k, $(k).valueAsNumber]));
  if (next.force > next.max) {
    mark(true);
    $("warn").textContent = T(
      "총 악력이 최대 악력을 넘습니다.|Total grip exceeds maximum.",
    );
    return;
  }
  try {
    settings(next);
  } catch (err) {
    mark(true);
    $("advanced").open = true;
    $("warn").textContent =
      T(
        "설정 범위를 확인하세요. 악력 단위는 0.01 N 배수입니다. |Check bounds. Use steps in multiples of 0.01 N. ",
      ) + err.message;
    return;
  }
  stop();
  evaluation = null;
  $("status").textContent = "";
  p = next;
  r = analyze(p);
  mark(false);
  $("progress").value = 0;
  render();
}
function preset(i) {
  selectedItem = "";
  $("preset").value = i;
  specs.forEach(([k], j) => ($(k).value = examples[i][j + 1] ?? defaults[k]));
  run();
}
function render() {
  const a = r.current,
    b = r.best;
  $("params").textContent = specs
    .map(([k, name, u]) => T(name) + " " + fmt(p[k]) + " " + u)
    .join(" · ");
  $("forceVal").innerHTML = p.force + " <span>N</span>";
  $("metrics").innerHTML = ["미끄럼|Slip", "이탈|Detach", "압력 초과|Pressure"]
    .map(
      (s, i) =>
        "<div><small>" +
        T(s) +
        "</small><b>" +
        probability(
          [a.probability.slip, a.probability.drop, a.probability.press][i],
        ) +
        "</b></div>",
    )
    .join("");
  Array.from($("metrics").children).forEach((el, i) => {
    const value = [a.probability.slip, a.probability.drop, a.probability.press][i];
    el.style.setProperty("--ratio", value * 100 + "%");
  });
  $("candidate").innerHTML = b
    ? "<em>" + fmt(b.F) + " <span>N</span></em>"
    : "<b>" + T("조건 충족 후보 없음|No passing force") + "</b>";
  $("note").textContent =
    T("미끄럼 또는 압력 초과 |Slip or excess pressure ") +
    probability(a.probability.fail) +
    (b
      ? " → " + probability(b.probability.fail)
      : T(" · 마찰과 접촉 면적을 확인하세요.| · Review friction and area."));
  $("nominal").textContent =
    T("공칭 필요 악력 |Nominal minimum ") +
    fmt(r.min) +
    " N · " +
    T("현재 압력 |Pressure ") +
    fmt(a.pressure) +
    " kPa";
  $("legend").innerHTML =
    '<span style="color:#a85a09">━ ' +
    T("미끄럼|Slip") +
    '</span>　<span style="color:#755597">━ ' +
    T("압력 초과|Overpressure") +
    "</span>　┆ " +
    T("현재|Current") +
    (b
      ? '　<span style="color:#007563">◆ ' + T("후보|Candidate") + "</span>"
      : "");
  draw();
  plot();
  review();
}
$("form").onsubmit = (e) => {
  e.preventDefault();
  run();
};
$("preset").onchange = (e) => preset(+e.target.value);
on("reset", () => {
  baseline = null;
  baselineItem = "";
  setList(null);
  $("job").value = "";
  $("span").value = 80;
  $("offset").value = 0;
  preset(0);
});
on("lang", () => {
  const i = $("preset").value;
  en = !en;
  labels();
  $("preset").value = i;
  render();
});
on("help", () => $("guide").showModal());
on("close", () => $("guide").close());
on("apply", () => {
  if (!baseline) {
    baselineItem = selectedItem;
    baseline = { ...p };
  }
  $("force").value = Number(r.best.F.toPrecision(14));
  $("preset").value = 3;
  run();
});
on("balance", () => {
  baselineItem = selectedItem;
  baseline = { ...p };
  $("force").value = r.balanced.F;
  $("preset").value = 3;
  run();
});
on("pdf", () => window.print());
on("csv", () => {
  const data = [
    "IL GRIP 1.0,10000 trials per force",
    specs.map((a) => a[0] + " " + a[2]).join(","),
    specs.map(([k]) => p[k]).join(","),
    "case,total_N,slip_count,detached_count,overpressure_count,either_count,nominal_kPa,slip_fraction,detach_fraction,pressure_fraction,either_fraction",
    ...[r.current, ...(r.best ? [r.best, r.balanced] : []), ...r.rows].map(
      (a, i) =>
        [
          i === 0
            ? "current"
            : a === r.best
              ? "candidate"
              : a === r.balanced
                ? "balanced"
                : "grid",
          a.F,
          a.slip,
          a.drop,
          a.press,
          a.fail,
          a.pressure,
          ...Object.values(a.probability),
        ].join(","),
    ),
  ];
  const link = document.createElement("a");
  link.download = "IL-GRIP-" + p.seed + ".csv";
  link.href = URL.createObjectURL(
    new Blob(["\ufeff" + data.join("\r\n")], { type: "text/csv" }),
  );
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 2000);
});
on("play", () => {
  if (raf) return stop();
  const s = $("progress");
  if (+s.value >= 1000) s.value = 0;
  const interval = r.duration / playbackRate;
  const start = performance.now() - s.value * interval;
  function tick(now) {
    s.value = Math.max(0, (now - start) / interval);
    draw();
    if (+s.value < 1000) raf = requestAnimationFrame(tick);
    else stop();
  }
  $("play").textContent = "Ⅱ";
  raf = requestAnimationFrame(tick);
});
$("progress").oninput = () => {
  stop();
  draw();
};
window.onresize = () => {
  draw();
  plot();
};
window.onbeforeprint = () => {
  labelStudy();
  if (!document.body.classList.contains("listMode")) plot();
};
window.onafterprint = plot;
