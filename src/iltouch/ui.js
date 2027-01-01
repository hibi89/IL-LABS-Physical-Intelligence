"use strict";
((U, T) => {
  const $ = (id) => document.getElementById(id),
    q = (s, e = document) => [...e.querySelectorAll(s)],
    tr = (s) => {
      let a = String(s).split("|");
      return U.lang === "en" ? (a[1] ?? a[0]) : a[0];
    },
    esc = (x) =>
      String(x ?? "").replace(
        /[&<>"']/g,
        (c) =>
          ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;",
          })[c],
      ),
    fmt = (x, d = 2) =>
      x == null || !Number.isFinite(x)
        ? "—"
        : (x !== 0 && Math.abs(x) < Math.pow(10, -d) / 2) || Math.abs(x) >= 1e7
          ? x.toExponential(2)
          : Number(x.toFixed(d)).toLocaleString("en-US", {
              maximumFractionDigits: d,
            }),
    pct = (x, d = 1) => (x == null ? "—" : fmt(x * 100, d) + "%"),
    unit = () =>
      U.c.data?.traces[0].unit ?? (U.c.mode === "impact" ? "nm" : "mm/s"),
    num = (x, d = 3) => fmt(x, d),
    tag = (s, k = "") => `<span class="tag ${k}">${esc(s)}</span>`,
    options = (pairs, base) =>
      pairs
        .map(
          ([key, label]) =>
            `<option value="${esc(key)}" ${String(key) === String(base) ? "selected" : ""}>${esc(label)}</option>`,
        )
        .join(""),
    table = (heads, rows, mini = false) =>
      `<table class="${mini ? "mini" : ""}">${heads ? `<thead><tr>${heads.map((x) => `<th>${x}</th>`).join("")}</tr></thead>` : ""}<tbody>${rows.map((r) => (Array.isArray(r) ? `<tr>${r.map((x) => `<td>${x}</td>`).join("")}</tr>` : r)).join("")}</tbody></table>`,
    btn = (id, title, cl = "border", icon = "") =>
      `<button type="button" id="${id}" class="${cl}">${icon ? svg(icon) : ""}${esc(tr(title))}</button>`;
  const icons = {
    folder: "M3 18V5h7l2 3h9v11H3Z M3 12h18",
    save: "M5 3h11l5 5v13H3V3Z M8 21v-8h8v8 M7 3v5h8V3",
    globe:
      "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M3 12h18 M12 3c-5 5-5 13 0 18 5-5 5-13 0-18",
    help: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M9.2 9a3 3 0 1 1 4.7 2.4Q12 12.8 12 14 M12 17h.01",
    down: "M12 2v13m-5-5 5 5 5-5 M3 15v5h18v-5",
    upload: "M12 16V3M7 8l5-5 5 5M3 15v5h18v-5",
    page: "M4 3h10l6 6v12H4ZM14 3v6h6 M8 13h8 M8 17h5",
    reset: "M4 10a8 8 0 1 1 1 6M4 4v6h6",
    arrow: "M3 12h17m-7-7 7 7-7 7",
    left: "m15 5-7 7 7 7",
    right: "m9 5 7 7-7 7",
    close: "M6 6l12 12M6 18 18 6",
    check: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M8 12l3 3 5-6",
    expand: "M3 9V3h6 M15 3h6v6 M3 15v6h6 M15 21h6v-6",
    collapse: "M3 9h6V3 M15 3v6h6 M9 21v-6H3 M15 21v-6h6",
    minus: "M4 12h16",
    plus: "M4 12h16 M12 4v16",
    play: "M7 4l12 8L7 20Z",
    pause: "M8 5v14 M16 5v14",
    fit: "M3 5v14 M21 5v14 M6 12h12m-3-3 3 3-3 3M9 9l-3 3 3 3",
    eye: "M2 12Q12 -3 22 12Q12 27 2 12Z M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
    sliders:
      "M3 7h4m4 0h10M3 17h10m4 0h4M11 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M17 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
  };
  function svg(k) {
    return `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true" fill="${k === "play" ? "currentColor" : "none"}" stroke="currentColor" stroke-width="${k === "pause" ? 4 : 1.8}" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[k]}"/></svg>`;
  }
  function translate() {
    document.documentElement.lang = U.lang;
    $("lang").dataset.t = "English|한국어";
    for (const e of q("[data-t],[data-i],[data-tip],[data-ph]")) {
      let d = e.dataset;
      if (d.t || d.i)
        e.innerHTML =
          (d.i ? svg(d.i) : "") +
          esc(d.t ? tr(d.t) : "") +
          (d.after ? svg(d.after) : "");
      if (d.tip) {
        e.title = tr(d.tip);
        e.setAttribute("aria-label", tr(d.tip));
      }
      if (d.ph) {
        e.placeholder = tr(d.ph);
        e.setAttribute("aria-label", tr(d.ph));
      }
    }
  }
  const labels = {
    pair: "재접촉과 반사|Recontact + echo",
    echo: "한 번의 충격과 반사|One impact + echo",
    overlap: "재접촉과 반사의 중첩|Overlapping pulses",
    single: "단일 충격|Single impact",
    quiet: "무충격|Quiet",
    clip: "과부하|Overload",
    twinD: "동일 신호 ① 재접촉|Identical ① direct",
    twinE: "동일 신호 ② 반사|Identical ② echo",
    slide: "마찰 저하|Friction drop",
    pause: "일시적 마찰 저하|Brief drop",
    near: "마찰 한계 부근|Near limit",
    steady: "정지|At rest",
    spike: "순간 잡음|Noise spike",
    direct: "직접 충격|Impact",
    slip: "미끄럼|Slip",
    reflection: "반사|Echo",
    hit: "검출|Hit",
    reject: "기각|Rejected",
    hold: "보류|Held",
    edge: "문턱|Level",
    smooth: "평균|Mean",
    cascade: "2단|2-stage",
    positive: "양의 방향|Positive",
    negative: "음의 방향|Negative",
    absolute: "절댓값|Absolute",
    ok: "일치|Exact",
    limited: "제한|Limited",
    unlabelled: "미채점|Unscored",
    saturated: "포화|Clipped",
    late: "기한 초과|Late",
    both: "복합 오류|Mixed",
    miss: "누락|Miss",
    false: "오경보|Extra",
    band: "대역폭 미입력|Unknown bandwidth",
    uncertain: "시각 오차 미입력|Unknown timing error",
    resolution:
      "표본 간격과 오차 합이 허용차 초과|Sample interval + uncertainty exceeds tolerance",
    alias:
      "대역폭이 표본 주파수의 절반 초과|Bandwidth above half the sample rate",
    coverage: "채점 제외 기록|Missing scores",
    saturation: "포화 발생|Clipping",
    moreMiss: "누락 증가|More misses",
    moreFP: "오경보 증가|More false alarms",
    moreHold: "보류 증가 또는 일치 감소|More holds or fewer exact records",
    slow: "기한 초과|Late decisions",
    costly: "에너지 절감 없음|No energy saving",
    weak: "확인된 검출 부족|Insufficient confirmed hits",
    minPct: "최소 일치율 미달|Below minimum exact rate",
    maxMiss: "누락 상한 초과|Miss cap exceeded",
    maxExtra: "오경보 상한 초과|Extra cap exceeded",
    maxLag: "p95 초과 또는 미산정|p95 high or missing",
    maxEnergy: "에너지 상한 초과|Energy cap exceeded",
    interval: "표본 간격 불일치|Sample interval mismatch",
    reuse: "기준 파형 재사용|Reference signal reused",
    repeat: "파일 내부 중복|Internal duplicates",
    peer: "다른 파일과 중복|Other file overlap",
    seed: "합성 시드 재사용|Seed reused",
    stage2: "재판정|Review",
    matched: "대응|Matched",
    extra: "오경보|Extra",
  };
  const L = (k) => tr(labels[k] ?? k);
  const kind = (k) => L(k === "echo" ? "reflection" : k);
  const status = (k) =>
    tag(
      L(k),
      k === "ok"
        ? "ok"
        : ["limited", "unlabelled"].includes(k)
          ? ""
          : k === "hold"
            ? "warn"
            : "bad",
    );
  function rowName(t) {
    return t.type ? L(t.type) + " · " + t.id : t.id + " · " + t.channel;
  }
  const errors = {
    split:
      "split은 train/test 또는 fold1~fold10 방식 한 가지만 사용하세요. 그룹과 유형을 확인하세요.|Use train/test or fold1–fold10 exclusively. Check groups and labels.",
    leak: "학습과 평가에 같은 그룹이나 동일한 파형이 겹칩니다. 원 실험 단위로 분리하세요.|Shared group or identical waveforms across splits. Keep trials together.",
    equalWindows:
      "표본 수, 간격과 채널 순서가 일치해야 합니다.|Match the sample count, spacing and channel order.",
    training:
      "각 학습 세트에 2~16종류, 종류마다 2개 이상 구간이 필요합니다.|Each training set needs 2–16 classes with 2 or more windows each.",
    externalModel:
      "저장한 모형은 test 행만 있는 CSV와 함께 쓰세요.|A saved model requires a test-only CSV.",
    orphan:
      "연결할 관측 CSV가 없는 정답 파일입니다.|Reference file has no matching signal CSV.",
    batchCap:
      "표시된 파일부터 다음 묶음으로 분리하세요. 한도|Split the batch before this file. Limit",
    shared:
      "A/B에 같은 관측을 쓰는 검토만 가능합니다.|Use shared observations for A and B in each study.",
    window:
      "같은 기록에서 두 표본 이상 선택하세요.|Select at least two samples in range.",
    mismatch:
      "같은 표본 간격과 단위가 필요합니다.|Matching sample interval and units required.",
    busy: "분석을 마친 후 다시 시도하세요.|Wait for the analysis.",
    unknown: "정답에만 있는 기록입니다 · 행|Unknown record in references · row",
    range: "허용 범위를 확인하세요.|Outside the supported range.",
    integer: "범위 내 정수를 입력하세요.|Use a whole number within limits.",
    method: "판독기 설정을 확인하세요.|Invalid reader settings.",
    format: "파일 또는 값의 형식을 확인하세요.|Check file format or value.",
    nyquist:
      "측정 대역폭이 표본 주파수의 절반을 넘습니다.|Bandwidth exceeds half the sample rate.",
    timing: "허용차가 기한보다 깁니다.|Tolerance exceeds deadline.",
    baseline:
      "영점 표본 수가 기록 길이 이상입니다.|Baseline must end before the last sample.",
    flood:
      "후보가 너무 많습니다. 문턱이나 대기시간을 늘리세요.|Too many triggers. Raise threshold or holdoff.",
    instrument: "측정 조건이 범위를 벗어났습니다.|Invalid instrument settings.",
    csv: "CSV 열 개수 또는 인용 부호 오류 · 행|CSV width or quoting error · row",
    grid: "간격 불일치, 역순 또는 중복 시각 · 행/기록|Irregular or duplicate time · row/record",
    header: "필수 머리글|Required header",
    short: "최소 8개 표본이 필요합니다.|At least eight samples per record.",
    unit: "단위를 통일하세요 (nm, mm/s, N, mV, count) · 행/기록|Use one unit (nm, mm/s, N, mV, count) · row/record",
    channel: "기록당 한 채널만 허용 · 행|One channel per record · row",
    number: "유효한 숫자가 필요합니다 · 행/항목|Invalid number · row/field",
    identifier:
      "ID에는 문자, 숫자, _ . ( ) - 와 내부 공백만 허용 · 행/항목|Invalid identifier · row/item",
    duplicate:
      "중복 ID 또는 사건 · 행/기록|Duplicate identifier or event · row/record",
    label:
      "정답의 종류, 시각 또는 ID 오류 · 행/기록|Invalid event, time or ID · row/record",
    mapping:
      "파일의 열과 시간 간격을 확인하세요.|Check column choices and time interval.",
    empty: "읽을 수 있는 데이터가 없습니다.|No data found.",
    size: "파일 또는 행 수 제한을 넘습니다.|File or row limit exceeded.",
    version:
      "이 버전과 호환되지 않는 프로젝트입니다.|Incompatible project version.",
    hash: "프로젝트 내용이 저장 시점과 다릅니다.|Project integrity check failed.",
    encoding: "UTF-8 파일로 저장한 뒤 다시 여세요.|Save as UTF-8 and reopen.",
    file: "파일을 먼저 선택하세요.|Select a file first.",
    importSensor:
      "가상 충격 예제에서만 사용합니다.|Synthetic impact studies only.",
    view: "표시 구간이 기록 범위를 벗어났습니다.|View outside record.",
    cancel:
      "중단했습니다. 이전 결과가 유지됩니다.|Cancelled. Previous results kept.",
    covariance:
      "이 조건은 수치 검증에 실패했습니다.|Numerical validation failed.",
    missing: "비어 있는 항목을 입력하세요.|Fill in the missing field.",
  };
  function message(e) {
    return (
      tr(
        errors[e.code] ||
          "처리하지 못했습니다. 입력을 확인하세요.|Could not process input.",
      ) +
      " " +
      String(e.detail ?? e.message ?? "").slice(0, 180)
    );
  }
  let hide;
  function toast(s) {
    clearTimeout(hide);
    $("toast").textContent = s;
    $("toast").hidden = false;
    hide = setTimeout(() => ($("toast").hidden = true), 3700);
  }
  function error(e) {
    const el = $("dialog").open ? "dError" : "banner";
    $(el).hidden = false;
    $(el).textContent = message(e);
    if (el === "banner") {
      if (U.dirty) {
        $(el).insertAdjacentHTML("beforeend", btn("undo", "되돌리기|Revert"));
        $("undo").onclick = () => {
          U.dirty = false;
          U.controls();
          U.warning();
        };
      } else {
        $(el).insertAdjacentHTML("beforeend", btn("hideBanner", "닫기|Close"));
        $("hideBanner").onclick = () => ($(el).hidden = true);
      }
      toast(message(e));
    }
  }
  function modal(title, body, buttons = "", big = false) {
    U.pause();
    $("dTitle").textContent = title;
    $("dBody").innerHTML = body;
    $("dActions").innerHTML = buttons || btn("done", "닫기|Close");
    $("dError").hidden = true;
    $("dialog").classList.remove("windowDialog");
    $("dialog").classList.toggle("big", big);
    if (!$("dialog").open) $("dialog").showModal();
    $("dBody").scrollTop = 0;
    if ($("done")) $("done").onclick = close;
  }
  function close() {
    $("dialog").close();
  }
  function download(name, value, mime = "text/csv;charset=utf-8") {
    const a = document.createElement("a"),
      url = URL.createObjectURL(new Blob([value], { type: mime }));
    a.download = name;
    a.href = url;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 35000);
  }
  function bind(id, f, check = true) {
    $(id).onclick = async (ev) => {
      try {
        if (!check || U.clean()) await f(ev);
      } catch (e) {
        error(e);
      }
    };
  }
  Object.assign(U, {
    $,
    q,
    tr,
    esc,
    fmt,
    pct,
    unit,
    num,
    tag,
    options,
    table,
    btn,
    svg,
    translate,
    L,
    kind,
    status,
    rowName,
    message,
    toast,
    error,
    modal,
    close,
    download,
    bind,
    lang: "ko",
    tab: "all",
    showTruth: true,
    dirty: false,
    changed: false,
    filter: "all",
    search: "",
    page: 0,
    view: {},
    c: T.sample(),
  });
})((globalThis.TouchUI = {}), globalThis.ILTouch);
