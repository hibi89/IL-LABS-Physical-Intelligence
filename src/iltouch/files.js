"use strict";
((U, T) => {
  const {
    $,
    q,
    tr,
    esc,
    fmt,
    pct,
    tag,
    table,
    btn,
    svg,
    L,
    kind,
    status,
    options,
    modal,
    bind,
    toast,
    download,
  } = U;
  const text = (x) => (x ? "\ufeff" + x : "");
  async function readFile(f, project = false) {
    if (!f) T.fail("file");
    if (f.size > T.MAX_FILE * (project ? 2 : 1)) T.fail("size");
    let bytes = await f.arrayBuffer();
    try {
      return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
    } catch {
      T.fail("encoding");
    }
  }
  const num = (id, def = null) =>
    $(id).validity.badInput
      ? T.fail("number", id)
      : $(id).value.trim() === ""
        ? def
        : Number($(id).value);
  const field = (id, label, content) =>
    `<label class="field"><span>${tr(label)}</span>${content}</label>`;
  const input = (id, label, v = "", ph = "") =>
    field(
      id,
      label,
      `<input id="${id}" value="${esc(v)}" placeholder="${esc(ph)}" type="number" step="any">`,
    );
  const select = (id, label, choices, base) =>
    field(id, label, `<select id="${id}">${options(choices, base)}</select>`);
  function measure(t) {
    const ph = tr("미확인|Unknown");
    return (
      input("band", "대역폭 (Hz)|Bandwidth (Hz)", t?.band ?? "", ph) +
      input(
        "uncertainty",
        "정답 시각 오차 ± (µs)|Timing error ± (µs)",
        t?.uncertainty ?? "",
        ph,
      ) +
      input(
        "clip",
        "포화 한계 ± (출력 단위)|Clip limit ± (output unit)",
        t?.clip ?? "",
        ph,
      ) +
      `<p class="sub">${tr("모르면 비워 두세요. 채점에는 정답과 대역폭, 시각 오차가 필요합니다. 허용차는 표본 간격 + 시각 오차 이상이어야 합니다.|Leave unknowns blank. Scoring needs labels, bandwidth and timing error. Tolerance must cover sample interval plus timing error.")}</p>`
    );
  }
  const measurements = () => ({
    band: num("band"),
    uncertainty: num("uncertainty"),
    clip: num("clip"),
  });
  const browser = (id, name) =>
    `<label><b>${tr(name)}</b><input type="file" id="${id}" accept=".csv,.tsv,.txt,text/csv"></label>`;
  function metadata() {
    const t = U.c.data.traces[0];
    modal(
      tr("정답 및 측정 조건|References & sensor"),
      `<div class="pair"><div class="block">${measure(t)}</div><div class="block">${browser("ref", "정답 CSV 교체 (선택)|Replace references (optional)")}<p class="muted">${tr("파일을 지정하지 않으면 현재 정답을 유지합니다. 새 파일을 지정하면 기존 정답 전체를 교체합니다.|Leave empty to keep references. A file replaces the entire reference set.")}</p><label class="field"><span>${tr("정답 모두 해제|Clear references")}</span><input type="checkbox" id="noRef"></label></div></div><p>${tr("적용하면 모든 기록에 위 측정 조건을 사용합니다.|These instrument settings apply to every record.")}</p>`,
      btn("done", "취소|Cancel") +
        btn("setMeta", "적용 후 분석|Apply & analyze", "orange"),
      true,
    );
    bind("setMeta", async () => {
      const c = T.clone(U.c),
        m = measurements(),
        records = c.data.traces;
      for (const t of records) {
        Object.assign(t, m);
        t.clipped =
          m.clip === null
            ? 0
            : t.values.filter((x) => Math.abs(x) >= m.clip).length;
      }
      const ref = $("ref").files[0],
        clear = $("noRef").checked;
      if (ref && clear) T.fail("format", "CSV");
      if (ref || clear) {
        let str = ref ? await readFile(ref) : "";
        if (ref && !str.trim()) T.fail("empty");
        T.attachLabels(new Map(records.map((t) => [t.id, t])), c.mode, str);
        c.data.referenceHash = ref ? await T.sha(str) : null;
      }
      T.validate(c);
      await U.compute(c, { keep: true });
    });
  }
  function templates() {
    const c = T.sample(),
      s = T.study({ ...c, source: { ...c.source, runs: 1 } });
    return {
      "signal.csv": T.tracesCSV(s),
      "reference.csv": T.labelsCSV(s),
      "README.txt": tr(
        "합성 충격 8건 · 대역폭 180000 Hz · 시각 오차 0 µs · 포화 ±3 nm|8 synthetic impacts. Bandwidth 180000 Hz. Timing error 0 µs. Clip ±3 nm.",
      ),
    };
  }
  function importer() {
    modal(
      tr("센서 CSV 가져오기|Import sensor CSV"),
      `<div class="pair"><div class="block">${browser("signal", "① 관측값 · 필수|① Observations · required")}<div class="sub">${tr("UTF-8 · 32 MiB · 50만 표본 · 2,000기록 이내|UTF-8 · 32 MiB · 500k samples · 2,000 records")}</div>
 <label class="field"><span>${tr("내 파일에 맞게 열 지정|Map instrument columns")}</span><input type="checkbox" id="custom"></label>
 <div id="customFields" hidden>${select(
   "sep",
   "구분자|Delimiter",
   [
     [0, tr("쉼표|Comma")],
     [1, tr("세미콜론|Semicolon")],
     [2, tr("탭|Tab")],
   ],
   0,
 )}<div id="mapping"></div></div>
 <pre id="preview">${T.SIGNAL}</pre>
 ${browser("ref", "② 정답 시각 · 선택|② Reference times · optional")}<pre>${T.EVENTS}</pre><p class="sub">${tr("direct 직접 충격 · echo 반사 · slip 미끄럼 · none 사건 없음(시각은 빈칸). 파일에 없는 ID는 미채점입니다.|Use direct, echo, slip or none (empty time). Missing IDs remain unscored.")}</p></div>
 <div class="block"><h3>${tr("③ 측정 조건 · 선택|③ Instrument · optional")}</h3>${measure()}<hr class="sectionLine">${input("initial", "A/B 문턱 (N, mV, count 입력 시)|Level for N, mV or count", "", tr("필수값|Required"))}<p class="sub">${tr("힘, 전압, 디지털 계수는 해당 단위 그대로 문턱과 검출 시각을 비교합니다.|Force, voltage and counts use their own units for threshold and timing comparisons.")}</p><label class="field"><span>${tr("현재 판독·비용·시간 설정 유지|Reuse readers, costs and timing")}</span><input type="checkbox" id="reuse"></label><p class="sub">${tr("현재와 같은 종류에서만 유지합니다. 기본 허용차는 변위 10 µs, 속도 20 ms입니다. 원본은 보관하고 분석용 사본을 만드세요.|Reuse requires the same modality. Defaults allow 10 µs for displacement and 20 ms for velocity. Keep the original file.")}</p><p class="blurb">${tr("분석은 이 브라우저 안에서만 실행됩니다. 기록당 한 채널, 등간격 8표본 이상이 필요합니다.|Local analysis only. Use a single channel and at least eight uniform samples per record.")}</p></div></div>`,
      btn("template", "양식 ZIP|Templates", "border", "down") +
        btn("done", "취소|Cancel") +
        btn("parse", "불러와 분석|Import & analyze", "orange"),
      true,
    );
    let rows = [];
    const sep = () => [",", ";", "\t"][+$("sep").value];
    function mapping() {
      const custom = $("custom").checked;
      $("customFields").hidden = !custom;
      $("mapping").innerHTML = "";
      if (!custom || !rows.length) return;
      const cols = T.cells(rows[0], 1, sep()).map((k, i) => [
        i,
        i + 1 + ". " + k,
      ]);
      $("mapping").innerHTML =
        select(
          "tcol",
          "시간 열|Time",
          [[-1, tr("간격 직접 지정|Use interval")], ...cols],
          0,
        ) +
        select(
          "mult",
          "시간 단위|Time unit",
          [
            [1, "µs"],
            [1000, "ms"],
            [1000000, "s"],
          ],
          1,
        ) +
        input("delta", "고정 간격 (µs)|Interval (µs)") +
        select("ycol", "값 열|Signal", cols, 1) +
        select(
          "idcol",
          "기록 ID|Record ID",
          [[-1, tr("단일 기록|One record")], ...cols],
          -1,
        ) +
        select(
          "kind",
          "출력 단위|Output",
          [
            ["nm", "nm"],
            ["mm/s", "mm/s"],
            ["N", "N"],
            ["mV", "mV"],
            ["count", "count"],
          ],
          "nm",
        ) +
        input("scale", "값에 곱할 수|Scale", 1) +
        `<p class="sub">${tr("예시로 µm → nm는 1000을 곱합니다. 시간 열이 없으면 0부터 시작합니다. 모든 파일의 첫 행은 열 이름입니다.|For µm to nm multiply by 1000. Fixed intervals start at zero. First row is a header.")}</p>`;
      const switchTime = () => {
        $("delta").disabled = +$("tcol").value !== -1;
        $("mult").disabled = !$("delta").disabled;
      };
      $("tcol").onchange = switchTime;
      switchTime();
    }
    $("signal").onchange = async () => {
      try {
        const f = $("signal").files[0];
        if (!f) return;
        rows = (await readFile(f)).split(/\r\n|\n|\r/, 4);
        $("preview").textContent = rows.join("\n").slice(0, 700);
        if (rows[0] && rows[0].trim() !== T.SIGNAL) {
          $("custom").checked = true;
          $("sep").value = rows[0].includes("\t")
            ? "2"
            : rows[0].includes(";")
              ? "1"
              : "0";
        } else $("custom").checked = false;
        mapping();
      } catch (e) {
        U.error(e);
      }
    };
    for (const id of ["custom", "sep"])
      $(id).onchange = () => {
        try {
          mapping();
        } catch (e) {
          U.error(e);
        }
      };
    bind("template", () =>
      download("IL-TOUCH-sample.zip", T.zip(templates()), "application/zip"),
    );
    bind("parse", async () => {
      const f = $("signal").files[0],
        ref = $("ref").files[0],
        reuse = $("reuse").checked,
        initThreshold = num("initial"),
        meta = measurements();
      let map = null;
      if ($("custom").checked) {
        if (!$("ycol")) T.fail("mapping");
        const val = (id) => +$(id).value;
        map = {
          sep: sep(),
          tcol: val("tcol"),
          ycol: val("ycol"),
          idcol: val("idcol"),
          mult: val("mult"),
          dt: num("delta"),
          scale: num("scale"),
          kind: $("kind").value,
          channel: "mapped",
        };
      }
      const raw = await readFile(f),
        labels = ref ? await readFile(ref) : "";
      if (ref && !labels.trim()) T.fail("empty");
      const { mode, data } = await U.work("toData", [
        raw,
        labels,
        { name: f.name, map, ...meta },
      ]);
      data.mapping = map;
      data.signalHash = await T.sha(raw);
      data.referenceHash = ref ? await T.sha(labels) : null;
      let c = T.sample(mode);
      if (reuse) {
        if (mode !== U.c.mode || U.unit() !== data.traces[0].unit)
          T.fail("unit", data.traces[0].unit);
        for (const key of ["a", "b", "cost", "tolerance", "deadline", "base"])
          c[key] = T.clone(U.c[key]);
      }
      if (!reuse && !["nm", "mm/s"].includes(data.traces[0].unit)) {
        if (initThreshold == null)
          T.fail("missing", "A / B · " + data.traces[0].unit);
        c.a.threshold = c.b.threshold = initThreshold;
      }
      c.data = data;
      c.title = f.name.slice(0, 88);
      T.validate(c);
      if (!U.unsaved()) return;
      await U.compute(c);
      toast(tr("CSV 분석을 마쳤습니다.|CSV analyzed."));
    });
  }
  function grip() {
    modal(
      tr("IL GRIP 품목표|IL GRIP items"),
      `<p>${tr("설계 검토용 품목 CSV를 선택하세요. 연결한 한 행만 저장합니다.|Select an items CSV. Only the linked row is saved.")}</p><pre>${T.GRIP}</pre>${browser("items", "품목 목록|Item list")}<div id="choices"></div>`,
      btn("done", "닫기|Close") + btn("link", "연결|Link item", "orange"),
    );
    let items = [];
    $("items").onchange = async () => {
      items = [];
      $("choices").innerHTML = "";
      try {
        items = T.gripFile(await readFile($("items").files[0]));
        $("choices").innerHTML = select(
          "item",
          "품목|Item",
          items.map((x, i) => [i, x.id + " · " + x.mass + " kg"]),
          0,
        );
      } catch (e) {
        U.error(e);
      }
    };
    bind("link", () => {
      if (!items.length) T.fail("file");
      U.c.grip = items[+$("item").value];
      U.changed = true;
      U.close();
      U.bench();
    });
  }

  const snapshot = () =>
    T.save(U.c, { ...U.view, truth: U.showTruth, lang: U.lang });
  const saveProject = async () => {
    U.pause();
    const s = await snapshot();
    download(
      "IL-TOUCH-" + JSON.parse(s).sha256.slice(0, 10) + ".json",
      s,
      "application/json",
    );
    U.changed = false;
    toast(tr("프로젝트 다운로드를 요청했습니다.|Project download requested."));
  };
  async function dossier() {
    const { c, s } = U;
    let json = await snapshot(),
      id = JSON.parse(json).sha256;
    let files = {
      "project.json": json,
      "record-metrics.csv": T.metricsCsv(s, c),
      "decisions.csv": T.eventsCsv(s),
      "costs.csv": U.costCSV(),
      "measurement.csv": T.evidence(s, c),
      ...T.makeInputs(s, c.changeSensor),
    };
    if (U.scanned) files["scan.csv"] = T.sweepCSV(U.scanned);
    if (U.grid) files["gap-map.csv"] = T.matrixCSV(U.grid);
    files["README.txt"] = [
      "IL TOUCH " + T.ENGINE,
      "",
      tr(
        "같은 버전에서 열기 → project.json을 선택하세요. 문턱 탐색과 간격 표는 별도 참고 파일입니다.|Open project.json with the same version. Scan and gap-map files are auxiliary outputs.",
      ),
      tr(
        "프로젝트에는 분석용 데이터와 설정이 포함됩니다. 메모와 원본 기록의 외부 공유 권한을 확인하세요.|This package includes study settings and data. Check sharing rights for notes and input records.",
      ),
      tr(
        "비용은 모델 추정입니다. 센서 검증이나 안전 승인이 아닙니다.|Cost estimates only. No sensor validation or safety approval.",
      ),
      "",
      "SOURCE = " +
        (c.data ? "CSV (provenance supplied by user)" : "SYNTHETIC"),
      "PAYLOAD SHA-256 = " + id,
      "RECORD = " + U.focus.id,
      "A / B  " + U.verdict(s),
      "",
      "signal*.csv     record_id, t_us, channel, value, unit",
      "events-reference*.csv     direct / echo / slip / none",
      "identifiers.csv     if present, original names for records compacted to remain within 32 MiB",
      "record-metrics.csv     A/B per record",
      "decisions.csv     trigger, decision and match log",
      "measurement.csv     sample grid, metadata and clipping",
      "costs.csv     assumed unit rates, work and energy",
      "",
      tr(
        "CSV는 정규화한 사본입니다. 원본을 별도로 보관하세요. 정답이 없는 기록에는 정확도를 매기지 않습니다.|Exported CSV is normalized. Retain originals. No accuracy for unlabelled records.",
      ),
      "SHA256SUMS.txt     UTF-8, SHA-256 of files except this checksum list.",
    ].join("\r\n");
    let hashes = [];
    for (const [name, content] of Object.entries(files))
      hashes.push((await T.sha(content)) + "  " + name);
    files["SHA256SUMS.txt"] = hashes.join("\n") + "\n";
    return { id, zip: T.zip(files) };
  }
  function exportsDialog() {
    const { s, c } = U;
    const item = (id, name, description) =>
      `<button id="${id}"><span>${tr(name)}<small>${tr(description)}</small></span>${svg("down")}</button>`;
    modal(
      tr("검토 자료 내보내기|Export review files"),
      `<p class="blurb">${tr("원본 데이터의 공유 권한을 확인하세요. 보고서 PDF는 상단에서 별도로 인쇄합니다.|Check data sharing rights. Print a PDF separately from the top bar.")}</p><div class="exportList">
 ${item("bundle", "전체 검토 자료 ZIP|Review package ZIP", "프로젝트, 정규화 파형, 정답, 비용, 판정, SHA-256|Project, signals, references, costs, decisions, SHA-256")}
 ${item("metrics", "기록별 결과 CSV|Record metrics CSV", "각 기록과 판독기별 결과 및 에너지|Results and energy per record and reader")}
 ${item("log", "사건별 판정 CSV|Decision log CSV", "검출·기각·보류·처리 완료·정답 대응|Detections, rejections, holds, decisions and matches")}
 ${item("wave", "관측값 및 정답 ZIP|Signals & references ZIP", "프로젝트 입력용 CSV · 없는 정답은 생략|CSV for re-import. Missing references are omitted.")}
 ${item("chartPNG", "현재 파형 PNG|Current chart PNG", "현재 구간의 관측값과 판독 점수|Current observation and trigger scores")}
 </div>`,
    );
    bind("bundle", async () => {
      $("bundle").disabled = true;
      try {
        let { id, zip } = await dossier();
        download(
          "IL-TOUCH-" + id.slice(0, 10) + ".zip",
          zip,
          "application/zip",
        );
      } finally {
        $("bundle").disabled = false;
      }
    });
    bind("metrics", () =>
      download("record-metrics.csv", text(T.metricsCsv(s, c))),
    );
    bind("log", () => download("decisions.csv", text(T.eventsCsv(s))));
    bind("wave", () =>
      download(
        "signals.zip",
        T.zip(T.makeInputs(s, c.changeSensor)),
        "application/zip",
      ),
    );
    bind("chartPNG", () => {
      let el = document.createElement("canvas");
      U.plot(el, U.focus, U.view, 1080, 510, 2);
      el.toBlob((blob) =>
        download("signal-" + (U.focus.index + 1) + ".png", blob, "image/png"),
      );
    });
  }
  function fileKeys() {
    bind("save", saveProject);
    bind("import", importer);
    bind("csv", exportsDialog);
    bind(
      "open",
      () => {
        $("project").value = "";
        $("project").click();
      },
      false,
    );
    $("project").onchange = async () => {
      try {
        if (!$("project").files.length) return;
        let p = await T.restore(await readFile($("project").files[0], true));
        if (!U.unsaved()) return;
        await U.compute(p.config, { view: p.view, fresh: true });
        toast(
          tr(
            p.engine === T.ENGINE
              ? "프로젝트 지문을 확인하고 다시 계산했습니다.|Project verified and recomputed."
              : "기존 프로젝트를 새 버퍼 비용 모형으로 다시 계산했습니다.|Older project recomputed with revised buffer accounting.",
          ),
        );
      } catch (e) {
        U.error(e);
      }
    };
  }
  Object.assign(U, {
    readFile,
    snapshot,
    fileKeys,
    grip,
    metadata,
    dossier,
    templates,
  });
})(globalThis.TouchUI, globalThis.ILTouch);
