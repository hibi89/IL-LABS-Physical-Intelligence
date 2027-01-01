"use strict";
function corners(p, F) {
  const rows = [];
  for (const i of [-1, 1])
    for (const j of [-1, 1])
      for (const k of [-1, 1]) {
        const m = p.mass * (1 + (i * p.dm) / 100),
          u = p.mu * (1 + (j * p.du) / 100),
          force = F * p.gain * (1 + (k * p.df) / 100);
        const need = m * (9.81 + p.acc),
          traction = (u * force * p.initial) / 100,
          pressure = (force * 500) / p.area;
        rows.push([
          F,
          m,
          u,
          force,
          need,
          traction,
          traction - need,
          pressure,
          p.cap - pressure,
        ]);
      }
  return rows;
}
function updateAudit() {
  const balanced = r.balanced;
  const margin = (F) => Math.min(F / r.lower, r.pressureMax / F);
  $("balanced").textContent = balanced
    ? T("균형 후보 |Balanced ") +
      balanced.F +
      " N · " +
      T("최소 여유 배율 |Minimum reserve ") +
      fmt(margin(balanced.F)) +
      "×"
    : T("입력 범위에서 균형 후보 없음|No feasible balanced force");
  $("balance").disabled = dirty || !balanced || balanced.F === p.force;
  const rows = corners(p, p.force);
  const minimum = (i) => Math.min(...rows.map((a) => a[i]));
  const failures = rows.filter((a) => a[6] < -1e-10 || a[8] < -1e-10).length;
  $("margins").textContent =
    T("현재 설정 · 최저 마찰 여유 |Current · Lowest traction margin ") +
    fmt(minimum(6)) +
    " N · " +
    T("최저 압력 여유 |Lowest pressure margin ") +
    fmt(minimum(8)) +
    " kPa · " +
    T("경계 조합 미달 |Failed extremes ") +
    failures +
    "/8";
  $("recheck").textContent =
    T("미끄럼 · 분포 적분 |Slip · Integrated ") +
    probability(r.current.probability.slip) +
    T(" / 1만 회 표본 | / 10k draws ") +
    pct(r.current.slip) +
    T(" · 실측 고장률이 아닙니다.| · Model only.");
  $("why").textContent = T(
    "균형 후보는 마찰과 압력의 여유 배율 중 작은 쪽을 가장 크게 만듭니다. 1배는 한계입니다. 표는 현재 힘에서 질량·마찰·힘 배율의 양 끝을 조합한 결과입니다. 여유가 음수면 부족합니다. 이 조합의 개수는 확률이 아닙니다.|The balanced force maximizes the smaller of traction and pressure ratios. 1× is the limit. The table checks low and high mass, friction and gain at the current command. A negative margin signals a violation. Corner counts are not probabilities.",
  );
  const cols = T(
    "명령 N,질량 kg,마찰,실제 N,필요 N,시작 마찰 N,여유 N,압력 kPa,여유 kPa|Cmd N,kg,μ,Grip N,Load N,Traction N,Spare N,kPa,Spare kPa",
  ).split(",");
  $("auditGrid").innerHTML =
    "<table><tr>" +
    cols.map((x) => "<th>" + x + "</th>").join("") +
    "</tr>" +
    rows
      .map(
        (a) =>
          "<tr>" + a.map((x) => "<td>" + fmt(x) + "</td>").join("") + "</tr>",
      )
      .join("") +
    "</table>";
}
on("auditDownload", () => {
  const lines = [
    "IL GRIP 1.0,central grip,model only",
    specs.map(([key]) => key).join(","),
    specs.map(([key]) => p[key]).join(","),
    "lower_N,pressure_max_N,command_max_N,first_N,last_N,balanced_N,slip_capacity_m_s2,detach_capacity_m_s2",
    [
      r.lower,
      r.pressureMax,
      p.max,
      r.first,
      r.last,
      r.balanced?.F ?? "",
      r.slipLimit,
      r.dropLimit,
    ].join(","),
    "case,cmd_N,mass_kg,mu,full_N,load_N,traction_N,spare_N,pressure_kPa,spare_kPa",
  ];
  for (const [label, a] of [
    ["current", r.current],
    ["min", r.best],
    ["balanced", r.balanced],
  ])
    if (a) {
      for (const row of corners(p, a.F)) lines.push([label, ...row].join(","));
    }
  lines.push(
    "time_s,nominal_slip_mm_capped,worst_slip_mm_capped,nominal_grip_N",
  );
  const path = motion(p).path;
  const cap =
    (p.mu * (1 - p.du / 100) * p.force * p.gain * (1 - p.df / 100)) /
    (p.mass * (1 + p.dm / 100));
  const n = Math.ceil(r.duration * 1000);
  for (let i = 0; i <= n; i++) {
    const t = Math.min(i / 1000, r.duration);
    lines.push(
      [
        t,
        r.displacement(t),
        path(cap, t),
        p.force *
          p.gain *
          (1 - (1 - p.initial / 100) * Math.max(0, 1 - (t * 1000) / p.ramp)),
      ].join(","),
    );
  }
  download("IL-GRIP-audit.csv", "\ufeff" + lines.join("\r\n"));
});

on("closeCheck", () => $("diagnostic").close());
on("cert", () => {
  const q = settings({
    mass: 0.5,
    mu: 0.4,
    area: 400,
    cap: 38,
    force: 15,
    max: 50,
    speed: 0.25,
    acc: 2,
    travel: 12,
    seed: 11601,
  });
  const test = analyze(q);
  const rows = [
    ["악력 하한 N|Lower N", 20.4, test.first],
    ["압력 제한 상한 N|Upper N", 28.9, test.last],
    ["균형 후보 N|Balanced N", 24.3, test.balanced?.F],
    ["미끄럼 표본 수|Slip samples", 4741, test.current.slip],
    ["이탈 표본 수|Detach samples", 2847, test.current.drop],
    [
      "미끄럼 적분 %|Integrated slip %",
      46.24700949124247,
      test.current.probability.slip * 100,
    ],
    [
      "이탈 적분 %|Integrated detach %",
      28.13235635875694,
      test.current.probability.drop * 100,
    ],
    [
      "등가속 이동량 mm|Constant acceleration mm",
      5,
      motion({ ...q, travel: 200 }).path(10.81, 0.1),
    ],
    ["편심 하중 배율|Offset factor", 1.375, eccentric(q, 80, 15).ratio],
    [
      "압력 경계 N|Pressure boundary N",
      19,
      envelope({ ...q, df: 0, area: 500, cap: 19.99999999999, step: 1 }).last,
    ],
  ];
  const ok = rows.filter(([l, a, b]) => Math.abs(a - b) < 1e-8).length;
  $("checks").innerHTML =
    "<h3>" +
    ok +
    " / " +
    rows.length +
    " " +
    (ok === rows.length
      ? T("일치|matched")
      : T("불일치 확인 필요|check mismatches")) +
    "</h3><table><tr><th>" +
    T("검사|Check") +
    "</th><th>" +
    T("기준|Reference") +
    "</th><th>" +
    T("계산|Actual") +
    "</th></tr>" +
    rows
      .map(
        ([l, a, b]) =>
          "<tr><td>" +
          T(l) +
          "</td><td>" +
          fmt(a) +
          "</td><td>" +
          (Number.isFinite(b) ? fmt(b) : "—") +
          (Math.abs(a - b) < 1e-8 ? " ✓" : " ✕") +
          "</td></tr>",
      )
      .join("") +
    "</table>";
  $("diagnostic").showModal();
});
