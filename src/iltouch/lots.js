"use strict";
((U, T) => {
  const { $, tr, esc, fmt, pct, btn, q, bind, download, table, tag, L } = U;
  const fieldNames = {
    minPct: "최소 완전 일치율 (%)|Min exact rate (%)",
    maxMiss: "누락 상한 (건)|Max misses",
    maxExtra: "오경보 상한 (건)|Max extras",
    maxLag: "지연 p95 상한 (µs)|Max p95 (µs)",
    maxEnergy: "에너지 상한 (µJ/기록)|Max µJ / record",
    band: "대역폭 (Hz)|Bandwidth (Hz)",
    uncertainty: "시각 오차 (µs)|Timing error (µs)",
    clip: "포화 한계 ±|Clip limit ±",
  };
  const metakeys = ["band", "uncertainty", "clip"];
  const number = (k, v) =>
    `<label>${tr(fieldNames[k])}<input id="lot-${k}" type="number" min="0" step="${["maxMiss", "maxExtra"].includes(k) ? "1" : "any"}" placeholder="—" value="${esc(v ?? "")}"></label>`;
  const itemName = (i) => "study-" + String(i + 1).padStart(3, "0") + ".json";
  function read(keys) {
    return Object.fromEntries(
      keys.map((k) => {
        const e = $("lot-" + k);
        if (!e.validity.valid) T.fail("number", tr(fieldNames[k]));
        return [k, e.value === "" ? null : e.valueAsNumber];
      }),
    );
  }
  function status(x) {
    return x.error
      ? tr("파일 오류|File error")
      : x.issues.length
        ? tr("보류|Hold")
        : tr("비교 후보|Candidate");
  }
  const causes = (x) =>
    x.error
      ? U.message(x.error)
      : x.issues.map(L).join(" · ") ||
        tr("기준 충족 · 실기 확인 필요|Within rules. Verify on hardware.");
  const source = (x) =>
    tr(
      x.source === "synthetic"
        ? "합성|Synthetic"
        : x.source === "csv"
          ? "관측 CSV|CSV input"
          : "읽기 실패|Unreadable",
    );
  const rate = (x) => (x ? pct(x.rate, 2) : "—");
  const n = (x) => x ?? "—";
  function countSummary(v) {
    return [
      [tr("대상 파일|Studies"), v.rows.length],
      [tr("전체 기록|Records"), fmt(v.records)],
      [tr("미채점 기록|Unscored"), v.unscored],
      [tr("비교 후보|Candidates"), v.complete - v.held],
      [tr("보류|On hold"), v.held],
      [tr("파일 오류|Errors"), v.rows.length - v.complete],
    ];
  }
  function readRules(v) {
    const g = Object.entries(v.spec.limits)
      .filter(([k, x]) => x != null)
      .map(([k, x]) => tr(fieldNames[k]) + " " + x);
    return (
      tr(
        "파일별로 모두 채점되고 포화와 파형 재사용이 없어야 합니다. B는 누락·오경보·보류를 늘리지 않고 기한과 일치를 지키며 추정 에너지를 줄여야 합니다. 추가 상한은 파일별 B에 적용합니다.|Every record must be scored without clipping or signal reuse. B must reduce modeled energy with no new lateness or regression in misses, extras, holds or exact count. Optional limits apply per file to B.",
      ) +
      " " +
      g.join(" · ")
    );
  }
  function series(v) {
    return `<div class="lotTotals">${countSummary(v)
      .map(([name, count]) => `<div><span>${name}</span><b>${count}</b></div>`)
      .join("")}</div>`;
  }
  function rows(v, hide = false, scope = "all", onscreen = false) {
    const heads = [
      tr("파일|File"),
      tr("검토|Review"),
      tr("채점|Scored"),
      "A · %",
      "B · %",
      tr("개선 / 악화|Gains / losses"),
      tr("누락|Miss"),
      tr("오경보|Extra"),
      tr("보류 건수|Held"),
      "p95 µs",
      "µJ",
      tr("우선 기록|First check"),
    ];
    if (onscreen) heads.push("");
    const body = [];
    v.rows.forEach((x, i) => {
      if (
        (scope === "errors" && !x.error) ||
        (scope === "issues" && !x.issues.length) ||
        (scope === "loss" && !x.lost)
      )
        return;
      const { a, b } = x,
        method = x.error ? "bad" : x.issues.length ? "warn" : "ok";
      const alias = itemName(i),
        title = hide ? alias : x.name;
      const detail = [
        `<b>${esc(title)}</b> <span class="lotSource">${source(x)}</span>`,
        tag(status(x), method),
        b ? b.count + " / " + b.all : "—",
        rate(a),
        rate(b),
        b ? x.gained + " / " + x.lost : "—",
        n(b?.miss),
        n(b?.fp),
        n(b?.held),
        fmt(b?.p95, 3),
        fmt(b?.mean, 4),
        hide ? "—" : esc(n(x.record)),
      ];
      if (onscreen)
        detail.push(
          x.error
            ? ""
            : `<button class="border" data-batch-save="${i}">${tr("프로젝트|Project")} ↓</button>`,
        );
      const desc = x.error && hide ? x.error.code : causes(x);
      const overlaps = b
        ? ` · ${tr("중복 수 (기준 / 다른 파일 / 내부)|Duplicates (reference / peers / internal)")} ${x.match} / ${x.peer} / ${x.internal}`
        : "";
      body.push(
        `<tr class="lotA">${detail.map((t) => `<td>${t}</td>`).join("")}</tr><tr class="lotB"><td colspan="${heads.length}">${onscreen ? `<b>${String(i + 1).padStart(3, "0")}　</b>` : ""}${esc(desc)}${overlaps}</td></tr>`,
      );
    });
    return body.length
      ? table(heads, body)
      : `<p class="blurb">${tr("이 조건에 해당하는 파일이 없습니다.|No files match this filter.")}</p>`;
  }
  const caveat = () =>
    tr(
      "일치율은 채점된 기록 기준입니다. 개선은 A가 실패하고 B가 완전히 맞힌 기록 수, 악화는 그 반대입니다. 누락부터 에너지까지는 B 값입니다. 누락은 기한 초과를 포함하고 지연은 기한 안의 대응만 셉니다. 에너지는 모든 기록의 평균 추정치입니다. 자료 간 독립성은 별도로 확인하세요.|Rates use scored records. Gains are errors on A that B gets entirely right. Losses are the reverse. Miss through energy are B metrics. Misses include late decisions. p95 uses on-time matches. Energy is the modeled mean across all records. Verify independence separately.",
    );
  function overview(v) {
    return `<p class="blurb">${caveat()}</p><p class="blurb">${readRules(v)}</p>`;
  }
  function summary(v, hide) {
    const r = v.spec;
    const fields = [
      ["A", r.a],
      ["B", r.b],
    ]
      .map(
        ([key, k]) =>
          `<div><b>${key}　${L(k.method)} ${k.threshold} ${esc(r.unit)}</b>　${L(k.polarity)}　·　${tr("대기|Holdoff")} ${k.hold} µs　·　${tr("연속|Debounce")} ${k.debounce}</div>`,
      )
      .join("");
    return `<!doctype html><html lang="${U.lang}"><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none'"><meta name="viewport" content="width=device-width,initial-scale=1">
 <title>IL TOUCH · ${tr("일괄 검토|Batch review")}</title>
 <style>body{font:14px/1.55 'Segoe UI','Malgun Gothic',sans-serif;color:#1c232c;margin:4vw auto;max-width:1240px;padding:0 2vw}header{border-bottom:3px solid #1c232c;padding-bottom:12px;letter-spacing:.09em;font:bold 13px Consolas,monospace}header i{color:#cf5512}h1{font-size:25px;margin:14px 0}.lotTotals{display:flex;gap:20px;justify-content:space-between;margin:14px 0;padding:14px 22px;background:#f2f3f5;border-top:1px solid #dcdfe1}.lotTotals b{display:block;font-size:22px}.lotTotals span,.lotSource,code{font-size:12px;color:#53616e}.lotSource{display:block;font-size:90%}p{margin:8px 0}table{width:100%;border-collapse:collapse;font-size:12px;font-variant-numeric:tabular-nums;margin:14px 0}th,td{text-align:right;background:white;padding:6px 5px;overflow-wrap:anywhere}th{background:#20262c;color:white;white-space:nowrap}th:first-child,td:first-child{text-align:left;max-width:170px}.lotA{break-after:avoid}.lotB td{color:#53616e;padding-top:0;border-bottom:1px solid #dcdfe1;max-width:none}.tag{font-weight:bold}.bad{color:#b73526}.warn{color:#a74f0e}.ok{color:#046256}footer{font-size:12px;color:#53616e;overflow-wrap:anywhere}@page{size:A4 landscape;margin:13mm}@media print{body{padding:0;margin:0;font-size:10px}code,footer,.lotTotals span{font-size:9px}h1{font-size:17px;margin:6px 0}.lotTotals b{font-size:16px}.lotTotals{margin:7px 0;padding:7px 14px}table{font-size:9px}tr{break-inside:avoid}*{print-color-adjust:exact}th{color:#14191e;background:#f2f3f5;border-block:1px solid #20262c}}</style>
 <header>IL TOUCH　<i>/</i>　${T.ENGINE}　·　BATCH REVIEW</header>
 <h1>${tr("판독기 A/B 일괄 검토|A/B batch review")}　·　${tr(r.mode === "impact" ? "충격|Impact" : "미끄럼|Slip")}</h1>${fields}
 <div>${tr("영점 표본|Baseline samples")} ${r.base}　·　${tr("허용차|Tolerance")} ±${r.tolerance} µs　·　${tr("기한|Deadline")} ${r.deadline} µs</div>
 ${series(v)}${overview(v)}
 ${rows(v, hide)}
 <footer>${tr("설계 검토용입니다. 개별 파일의 표본 간격과 교정 상태를 확인하세요. 오류 파일은 기록 수에 포함되지 않습니다.|For design review. Check sample rates and calibration for each file. Unreadable files are excluded from record counts.")}
 ${hide ? tr("파일명과 기록 ID는 생략했습니다.|File names and record IDs are omitted.") : ""}
 <br><code>SETTINGS SHA-256　${v.digest}</code></footer></html>`;
  }

  const project = (x) => T.save(x.c, { ...x.view, lang: U.lang, truth: true });
  async function pack(v) {
    const files = {
      "settings.json": JSON.stringify(v.spec, null, 2),
      "summary.csv": T.batchCSV(v),
      "report.html": summary(v, false),
      "anonymous.html": summary(v, true),
      "reference.json": await U.snapshot(),
    };
    const lookup = [["archive_item", "input", "paired_event_input", "result"]];
    for (const [i, x] of v.rows.entries()) {
      const name = itemName(i);
      if (!x.error) files[name] = await project(x);
      lookup.push([
        x.error ? "" : name,
        x.name,
        x.reference,
        x.error ? x.error.code : x.issues.join("|") || "candidate",
      ]);
    }
    files["files.csv"] = T.csv(lookup);
    files["README.txt"] = [
      "IL TOUCH " + T.ENGINE,
      "SETTINGS SHA-256 " + v.digest,
      tr(
        "참고용 요약은 anonymous.html입니다. 파일명과 기록 ID를 빼도 수치가 민감할 수 있습니다. 나머지 자료에 원 신호·메모가 포함됩니다. 승인 없이 공유하지 마세요.|The anonymous report omits filenames and record IDs. Metrics may still be sensitive. Other files contain signals and notes. Share only with permission.",
      ),
      tr(
        "reference.json을 열어 일괄 검토에서 settings.json의 limits를 입력하세요. 빈 값은 비워 두세요. study-*.json 파일만 모두 선택하고 실행하세요. 저장된 프로젝트의 측정 조건을 따릅니다. 원래 입력 지문은 바뀌지만 같은 기록의 수치를 대조할 수 있습니다.|Open reference.json. Under Batch review set limits from settings.json. Leave null fields blank. Select only study-*.json files together and run. Project measurement settings are retained. Input digests will differ. Compare numeric results.",
      ),
      tr(
        "files.csv에서 원래 파일과 새 이름을 대조합니다. 읽기 오류 파일은 오류만 기록하며 원본을 포함하지 않습니다. 전체 검토를 재현하려면 원본도 따로 보관하세요. report.html은 인쇄할 수 있습니다.|Map input names in files.csv. Failed inputs have error records only. Retain all original files separately for complete provenance. Open report.html to print.",
      ),
      tr(
        "각 프로젝트를 열면 B에서 악화된 기록, 그 외에는 우선 점검 기록이 표시됩니다. 순수 파일은 UTF-8로 읽은 내용의 지문입니다.|Each project opens on a regression if available, otherwise the priority record. Digests refer to decoded UTF-8 input text.",
      ),
    ].join("\n\n");
    const sums = [];
    for (const [k, t] of Object.entries(files))
      sums.push((await T.sha(t)) + "  " + k);
    files["SHA256SUMS.txt"] = sums.join("\n") + "\n";
    download(
      "IL-TOUCH-batch-" + v.digest.slice(0, 10) + ".zip",
      T.zip(files),
      "application/zip",
    );
  }
  async function examples() {
    const out = [];
    for (let i = 0; i < 3; i++) {
      const c = T.clone(U.c);
      c.title = "Trial " + (i + 1);
      c.notes = "";
      c.grip = null;
      c.source.seed = [11, 31, 67][i];
      if (c.mode === "impact") {
        c.sensorA.leak = i * 50;
        c.source.runs = 4;
      } else {
        c.slip.noise = [3, 8, 16][i];
        c.source.runs = 4;
      }
      const t = T.pairs(c).next().value[0];
      out.push({
        name: "trial-0" + (i + 1) + ".json",
        text: await T.save(c, {
          index: 0,
          start: t.start,
          end: T.end(t),
          cursor: t.start,
          lang: U.lang,
        }),
      });
    }
    return out;
  }
  function lotPanel() {
    const { c, batch: v } = U,
      box = $("workspace");
    if (c.changeSensor) {
      box.innerHTML = `<p class="callout">${tr("일괄 검토에는 같은 센서 관측을 사용하세요. 별도 센서 B를 끄고 다시 분석하세요.|Batch review requires a shared signal. Disable B’s separate sensor first.")}</p>`;
      return;
    }
    box.innerHTML = `<div class="toolbar"><div><div class="over">BATCH　/　A + B</div><h2>${tr("같은 판독 조건으로 여러 파일 비교|Apply the same readers to multiple studies")}</h2></div>
 <div class="actions">${c.data ? "" : btn("lotDemo", "예제 3개 실행|Run 3 examples")}${btn("lotChoose", "파일 여러 개 선택|Choose files", "border", "folder")}${btn("lotRun", "일괄 검토 실행|Run review", "black", "arrow")}<input type="file" id="lotFiles" accept=".json,.csv" multiple hidden></div></div>
 <p class="blurb">${tr("현재 단위|Current unit")} <b>${esc(U.unit())}</b>　·　A　${L(c.a.method)} ${c.a.threshold}　/　B　${L(c.b.method)} ${c.b.threshold}　·　${tr("기존 프로젝트 JSON 또는 표준 CSV를 선택하세요. part.csv의 정답은 part.events.csv입니다. 정답 파일은 선택 사항입니다. 최대 60건, 전체 64 MiB, 200만 표본입니다.|Choose saved projects or standard CSVs. Pair part.csv with optional part.events.csv. Max 60 studies, 64 MiB total, 2 million samples.")}</p>
 <div class="lotConfig"><details><summary>${tr("관측 CSV의 공통 측정 조건|Common metadata for signal CSVs")}</summary><div class="lotFields">${metakeys.map((k) => number(k, v?.spec.meta[k])).join("")}</div><p class="sub">${tr("모르면 비워 두세요. 기기와 단위가 같은 CSV끼리만 묶으세요. JSON은 자체 측정값을 사용합니다. 조건이 다르면 개별 프로젝트로 먼저 저장하세요.|Leave unknowns blank. Group CSVs with the same calibration and unit. JSON keeps its own metadata. For mixed instruments save individual projects first.")}</p></details>
 <details><summary>${tr("추가 검토 기준 (선택)|Optional limits")}</summary><div class="lotFields">${Object.keys(
   T.batchLimits,
 )
   .map((k) => number(k, v?.spec.limits[k]))
   .join("")}</div></details></div>
 <p id="lotState" role="status" class="sub"></p><div id="lotOut"></div>`;
    if (U.lotFiles?.length)
      $("lotState").textContent =
        tr("선택 유지|Retained inputs") + " · " + U.lotFiles.length;
    const pending = () => {
      U.lotRev = (U.lotRev || 0) + 1;
      $("lotState").textContent =
        tr("선택한 파일|Files selected") +
        " " +
        (U.lotFiles?.length || 0) +
        "　" +
        tr(
          "입력이 바뀌었습니다. 실행 후 검토하세요.|Inputs changed. Run to refresh.",
        );
      $("lotOut").hidden = true;
      U.batch = null;
    };
    $("lotFiles").onchange = () => {
      U.lotFiles = [...$("lotFiles").files];
      pending();
    };
    for (const e of q(".lotConfig input")) e.oninput = pending;
    bind("lotChoose", () => $("lotFiles").click());
    async function execute(demo) {
      const selected = U.lotFiles || [],
        rev = U.lotRev;
      if (!demo && !selected.length) T.fail("file");
      if (
        !demo &&
        (selected.length > 120 ||
          selected.reduce((s, x) => s + x.size, 0) > 2 * T.MAX_FILE)
      )
        T.fail("size", "64 MiB");
      const meta = read(metakeys),
        limits = read(Object.keys(T.batchLimits)),
        base = U.c;
      const inputs = demo
        ? await examples()
        : await Promise.all(
            selected.map(async (f) => {
              try {
                return {
                  name: f.name,
                  text: await U.readFile(f, /\.json$/i.test(f.name)),
                };
              } catch (e) {
                return { name: f.name, text: "", readError: e.code || "file" };
              }
            }),
          );
      if (base !== U.c || rev !== U.lotRev || U.tab !== "lot" || !U.clean())
        return;
      const result = await U.work("batchReview", [base, inputs, limits, meta]);
      if (base !== U.c || rev !== U.lotRev || U.dirty) return;
      if (demo) U.lotFiles = [];
      U.batch = result;
      if (U.tab === "lot") lotPanel();
    }
    bind("lotRun", () => execute(false));
    if ($("lotDemo")) bind("lotDemo", () => execute(true));
    if (!v) return;
    $("lotOut").innerHTML =
      `${series(v)}<div class="toolbar"><select aria-label="Filter" id="lotScope">${U.options(
        [
          ["all", tr("전체 파일|All files")],
          ["loss", tr("악화 기록 있음|With regressions")],
          ["issues", tr("보류|On hold")],
          ["errors", tr("파일 오류|File errors")],
        ],
        "all",
      )}</select>
 <div class="actions">${btn("lotReport", "식별자 제외 보고서|Report without IDs", "border", "page")}${btn("lotCSV", "검토표 CSV|Summary CSV", "border", "down")}${btn("lotZIP", "전체 자료 ZIP|Review ZIP", "black", "down")}</div></div>
 <div class="scroll" id="lotTable"></div>${overview(v)}<div class="sub hash">SETTINGS SHA-256　${v.digest}</div>
 <p class="sub">${tr("프로젝트를 내려받아 열면 우선 기록으로 이동합니다. 보고서와 ZIP은 필터와 무관하게 전체 파일을 다룹니다. ZIP에는 원 신호·기준 프로젝트·메모가 포함됩니다. 외부 공유 전 확인하세요.|Download and open a project to inspect the priority record. Reports and ZIP cover all files. Check permissions before sharing signals, the reference study or notes.")}</p>`;
    const update = () => {
      $("lotTable").innerHTML = rows(v, false, $("lotScope").value, true);
      for (const e of q("[data-batch-save]"))
        e.onclick = async () => {
          if (!U.clean()) return;
          try {
            const i = +e.dataset.batchSave;
            download(itemName(i), await project(v.rows[i]), "application/json");
          } catch (err) {
            U.error(err);
          }
        };
    };
    $("lotScope").onchange = update;
    update();
    bind("lotReport", () =>
      download(
        "IL-TOUCH-summary.html",
        summary(v, true),
        "text/html;charset=utf-8",
      ),
    );
    bind("lotCSV", () => download("IL-TOUCH-summary.csv", T.batchCSV(v)));
    bind("lotZIP", () => pack(v));
  }
  Object.assign(U, { lotPanel });
})(globalThis.TouchUI, globalThis.ILTouch);
