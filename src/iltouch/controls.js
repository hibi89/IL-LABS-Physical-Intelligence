"use strict";
((U, T) => {
  const {
    $,
    q,
    tr,
    esc,
    fmt,
    pct,
    unit,
    tag,
    options,
    table,
    btn,
    svg,
    L,
    kind,
    status,
    modal,
    bind,
  } = U;
  const names = {
    source: {
      seed: "난수 시드|Seed",
      runs: "반복 횟수|Repeats",
      gap: "두 충격 간격|Impact gap",
      echoDelay: "반사 지연|Echo delay",
      echoRatio: "반사 힘 비율|Echo ratio",
      force: "기준 힘|Peak force",
      second: "둘째 힘 비율|Second ratio",
      width: "펄스 폭|Pulse width",
      temp: "온도|Temperature",
      noise: "측정 잡음 σ|Read noise σ",
      dt: "표본 간격|Interval",
      bw: "측정 대역폭|Bandwidth",
      bits: "양자화|ADC depth",
      clip: "포화 한계 ±|Clip limit ±",
    },
    sensor: {
      mass: "영역별 질량|Mass per lobe",
      stiffness: "기본 강성|Stiffness",
      damping: "기본 감쇠비|Damping ratio",
      coupling: "결합 강성비|Coupling",
      leak: "같은 쪽 반사|Near-side echo",
    },
    slip: {
      mass: "질량|Mass",
      force: "총 수직력|Normal force",
      mu: "초기 마찰계수|Initial friction",
      friction: "변화 후 마찰계수|Final friction",
      delay: "변화 시각|Onset",
      tau: "센서 시정수|Time constant",
      points: "평균 접점 수|Sample points",
      noise: "개별 잡음 σ|Local noise σ",
      common: "공통 잡음 σ|Shared noise σ",
    },
    main: {
      tolerance: "시각 허용차 ±|Tolerance ±",
      deadline: "처리 기한|Deadline",
      base: "영점 표본 수|Zero samples",
    },
    gate: {
      threshold: "판정 문턱|Threshold",
      hold: "재검출 대기|Holdoff",
      debounce: "연속 표본 수|Debounce",
    },
    cost: {
      wake: "기상 1회|Wake energy",
      wakeTime: "기상 시간|Wake latency",
      clock: "CPU 주파수|CPU clock",
      idle: "유휴 전력|Idle power",
      front: "센서 구동|Sensor",
      conditioning: "신호 조절|Conditioning",
      adc: "표본 변환|Conversion",
      storage: "메모리 접근|Access",
      mac: "상시 연산|Front-end op",
      cpu: "CPU 주기당|CPU cycle",
      cal: "교정 1회|Calibration",
      period: "교정 간격|Cal. interval",
      recheck: "재판정 추가|Extra review",
      extra: "후보 추가 전력|B overhead",
    },
  };
  const units = {
    source: {
      gap: "µs",
      echoDelay: "µs",
      force: "nN",
      width: "µs",
      temp: "K",
      noise: "nm",
      dt: "µs",
      bw: "kHz",
      bits: "bit",
      clip: "nm",
    },
    sensor: { mass: "µg", stiffness: "N/m", coupling: "%", leak: "%" },
    slip: {
      mass: "kg",
      force: "N",
      delay: "ms",
      tau: "ms",
      noise: "mm/s",
      common: "mm/s",
    },
    main: { tolerance: "µs", deadline: "µs" },
    gate: { hold: "µs" },
    cost: {
      wake: "µJ",
      wakeTime: "µs",
      clock: "MHz",
      idle: "µW",
      front: "µW",
      conditioning: "µW",
      adc: "pJ",
      storage: "pJ",
      mac: "pJ",
      cpu: "pJ",
      cal: "µJ",
      period: "s",
      recheck: "cycle",
      extra: "µW",
    },
  };
  const grp = (k) =>
    ["a", "b"].includes(k) ? "gate" : k.startsWith("sensor") ? "sensor" : k;
  function fields(k, list = Object.keys(names[grp(k)])) {
    const t = grp(k),
      values = k === "main" ? U.c : U.c[k];
    return list
      .map((field) => {
        const [min, max, whole] = T.limits[t][field],
          v = values[field],
          id = k + "-" + field;
        const label = tr(names[t][field]),
          suffix = field === "threshold" ? unit() : units[t][field] || "";
        return `<label class="field" title="${label} · ${min} – ${max} ${suffix}"><span>${label} <small>${suffix}</small></span>${
          field === "dt"
            ? `<select id="${id}" data-f="${k}.${field}">${options(
                [0.25, 0.5, 1, 2].map((i) => [i, i]),
                v,
              )}</select>`
            : `<input type="number" inputmode="decimal" id="${id}" data-f="${k}.${field}" required min="${min}" max="${max}" step="${whole ? 1 : "any"}" value="${v}">`
        }</label>`;
      })
      .join("");
  }
  function gather(parent, c) {
    for (const e of q("[data-f]", parent)) {
      const [k, field] = e.dataset.f.split("."),
        group = k === "main" ? c : c[k],
        v = Number(e.value);
      if (e.closest("#sensorBGroup") && !c.changeSensor) continue;
      if (typeof group[field] === "string") {
        group[field] = e.value;
        continue;
      }
      if (!e.checkValidity() || !e.value.trim()) {
        e.setAttribute("aria-invalid", "true");
        e.closest("details")?.setAttribute("open", "");
        e.focus();
        T.fail(
          e.value ? "range" : "missing",
          e.closest("label").querySelector("span").innerText +
            " (" +
            e.min +
            " – " +
            e.max +
            ")",
        );
      }
      e.removeAttribute("aria-invalid");
      group[field] = v;
    }
    return c;
  }
  function block(title, body, name = "") {
    return `<details ${name ? 'id="' + name + '"' : ""}><summary>${tr(title)}</summary>${body}</details>`;
  }
  const preset = [
    ["기본 · 150 µs|Standard · 150 µs", {}],
    ["짧은 간격 · 120 µs|Short gap · 120 µs", { gap: 120 }],
    ["근접 반사 · 125 µs|Near echo · 125 µs", { gap: 125, echoDelay: 125 }],
    ["약한 충격 · 50 nN|Weak · 50 nN", { force: 50 }],
    ["강한 반사 · 100%|Strong echo · 100%", { echoRatio: 1 }],
    ["무잡음 대조|Zero-noise control", { temp: 0, noise: 0 }],
  ];
  function controls() {
    const { c } = U,
      impact = c.mode === "impact",
      d = c.data;
    let s = `<div class="segment">${["impact", "slip"].map((k) => `<button data-mode="${k}" class="${!d && c.mode === k ? "active" : ""}">${tr(k === "impact" ? "충격|Impacts" : "미끄럼|Slip")}</button>`).join("")}</div>`;
    let a = "";
    if (d) {
      const t = d.traces[0],
        same = d.traces.every((x) => x.dt === t.dt);
      s += `<p class="blurb">${esc(d.name)}</p><p class="muted">${fmt(d.traces.length)} ${tr(d.traces.length === 1 ? "기록|record" : "기록|records")} · ${same ? fmt(t.dt, 6) + " µs" : tr("혼합 간격|Mixed grid")} · ${t.unit}</p>`;
      a += `<hr class="sectionLine"><div class="sub">${tr("파일의 관측값을 두 방식에 그대로 사용합니다.|Both readers use the recorded observations.")}</div>${btn("metadata", "정답 및 측정 조건|Reference & sensor", "wide border", "sliders")}<hr class="sectionLine">`;
    } else if (impact) {
      s += `<select id="preset" aria-label="${tr("충격 예제|Preset")}">${options([["", tr("충격 예제 선택|Load preset")], ...preset.map(([label], i) => [i, tr(label)])], "")}</select>`;
      a =
        fields("source", ["gap", "echoDelay", "force", "echoRatio"]) +
        fields("sensorA", ["leak"]) +
        fields("source", ["temp"]);
      a += block(
        "센서 질량·강성·결합|Sensor mechanics",
        fields("sensorA", ["mass", "stiffness", "damping", "coupling"]) +
          `<label class="field"><span>${tr("B에 별도 센서 사용|Different sensor for B")}</span><input type="checkbox" id="separate" ${c.changeSensor ? "checked" : ""}></label><div id="sensorBGroup" ${c.changeSensor ? "" : "hidden"}><b class="swB">B</b>${fields("sensorB")}</div>`,
        "sensorGroup",
      );
      a += block(
        "신호와 측정 조건|Pulse & sampling",
        fields("source", [
          "second",
          "width",
          "noise",
          "dt",
          "bw",
          "bits",
          "clip",
        ]),
      );
    } else {
      a =
        fields("slip", ["mass", "force", "mu", "friction", "delay", "tau"]) +
        block(
          "잡음과 평균|Noise & averaging",
          fields("slip", ["points", "noise", "common"]),
        );
      a += `<p class="muted">${tr("속도 표본 간격 1 ms · 개방 루프|1 ms velocity samples · Open loop")}</p>`;
    }
    if (!d)
      a += block(
        "반복과 난수|Repetitions & seed",
        fields("source", ["runs", "seed"]),
      );
    a += d
      ? fields("main")
      : block("시각 판정과 영점|Timing & baseline", fields("main"));
    $("params").innerHTML = a;
    $("sourceControls").innerHTML = s;
    q("[data-mode]").forEach(
      (e) =>
        (e.onclick = () => {
          if (!d && e.dataset.mode === c.mode) return;
          U.reset(e.dataset.mode);
        }),
    );
    if ($("metadata")) bind("metadata", () => U.metadata());
    if ($("preset"))
      $("preset").onchange = () => {
        let k = $("preset").value;
        if (!k) return;
        const defaults = { ...T.sample().source, ...preset[k][1] };
        for (const key of [
          "gap",
          "echoDelay",
          "force",
          "echoRatio",
          "temp",
          "noise",
        ])
          $("source-" + key).value = defaults[key];
        U.mark();
      };
    if ($("separate"))
      $("separate").onchange = () => {
        $("sensorBGroup").hidden = !$("separate").checked;
      };
  }
  function reader(k) {
    const a = U.c[k],
      name =
        k === "a"
          ? "A · " + tr("기준|Baseline")
          : "B · " + tr("후보|Candidate");
    const choice = (field, label, items) =>
      `<label class="field"><span>${tr(label)}</span><select id="${k}-${field}" data-f="${k}.${field}">${options(
        items.map((x) => [x, L(x)]),
        a[field],
      )}</select></label>`;
    return `<section class="block"><h3 class="sw${k.toUpperCase()}">${name}</h3>${choice("method", "방식|Method", T.TYPES)}${fields(k)}${choice("polarity", "극성|Polarity", ["positive", "negative", "absolute"])}</section>`;
  }
  function settingsDialog(cost = false) {
    const body = cost
      ? `<p class="blurb">${tr("가상의 내장 회로 단가입니다. 두 판독기에서 공통으로 쓰며 B의 추가 전력만 별도입니다. 0은 비용 제외를 뜻합니다.|Illustrative embedded-device assumptions. Shared except B overhead. Zero excludes that cost.")}</p><div class="pair"><div class="block">${fields("cost", Object.keys(names.cost).slice(0, 7))}</div><div class="block">${fields("cost", Object.keys(names.cost).slice(7))}</div></div>`
      : `<div class="pair">${reader("a")}${reader("b")}</div><p class="blurb">${tr("문턱은 현재 값, 평균은 최근 네 표본의 평균을 봅니다. 2단은 두 표본 평균이 문턱의 55%를 넘으면 검사하고 필요 시 최근 64표본으로 재판정합니다. 그래프 점수 1×는 검사 시작선입니다.|Level uses the current sample. Mean uses the last four. Two-stage starts at 55% of threshold on a two-point mean and may inspect a 64-sample window. The chart marks the trigger at 1×.")}</p><p class="muted">${tr("대기는 처음 넘은 시각부터 계산하며 점수가 검사 시작선의 45% 이하로 내려와야 다시 감지합니다.|Holdoff begins at first crossing. The reader rearms after dropping to 45% of trigger or lower.")}</p>`;
    modal(
      tr(
        cost
          ? "비용 가정 편집|Cost assumptions"
          : "판독기 설정|Reader settings",
      ),
      body,
      btn("done", "취소|Cancel") +
        (cost
          ? btn("factoryCost", "기본 단가|Defaults")
          : btn("copyA", "A를 B로 복사|Copy A to B")) +
        btn("confirmEdit", "적용 후 분석|Apply & analyze", "orange"),
      true,
    );
    if (cost)
      $("factoryCost").onclick = () => {
        let d = T.sample();
        for (let e of q("#dBody [data-f]"))
          e.value = d.cost[e.dataset.f.split(".")[1]];
      };
    else
      $("copyA").onclick = () => {
        for (let e of q("#dBody [data-f^='a.']"))
          $("b-" + e.dataset.f.split(".")[1]).value = e.value;
      };
    bind("confirmEdit", async () => {
      const c = gather($("dBody"), T.clone(U.c));
      T.validate(c);
      await U.compute(c, { keep: true });
    });
  }
  Object.assign(U, { controls, gather, settingsDialog, names, units });
})(globalThis.TouchUI, globalThis.ILTouch);
