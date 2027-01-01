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
    L,
    kind,
    modal,
    bind,
    met,
    both,
    unit,
  } = U;
  const n = (x, d = 3) => fmt(x, d),
    div = (x, y) => (y ? x + " / " + y : "—");
  function graph(row, view) {
    let el = document.createElement("canvas");
    U.plot(el, row, view, 925, 326, 2, true);
    return `<img class="graph" alt="Signal / score" src="${el.toDataURL()}">`;
  }
  function next(s) {
    if (!s.a.count || s.a.unscored)
      return tr(
        "대역폭과 라벨 시각 오차를 확인하고 독립 정답 파일을 등록하세요.|Supply independent targets. Verify instrument bandwidth and time uncertainty.",
      );
    if (U.c.mode === "slip")
      return tr(
        "마찰 저하와 순간 잡음을 각각 기록하고 독립 속도 기준으로 시작 시각을 대조하세요.|Record friction loss and noise spikes separately. Compare onset against an independent velocity reference.",
      );
    if (s.a.saturation || s.b.saturation)
      return tr(
        "포화 범위를 넓혀 재측정하고, 반사만 있을 때와 실제 재접촉을 독립 기준으로 구분하세요.|Repeat with extra headroom. Use an independent reference to separate echoes from recontact.",
      );
    if (s.b.late)
      return tr(
        "실제 CPU의 기상 및 처리 시간을 측정하고 연속 입력에서 지연을 확인하세요.|Measure wake and compute time on the target processor under bursts.",
      );
    return tr(
      "장착 위치를 바꾸고 같은 힘으로 반복하세요. 제2 관측으로 반사와 재접촉 시각을 독립 확인하세요.|Repeat under different mounting conditions. Verify echoes and recontacts with an independent observation.",
    );
  }
  function info() {
    const { c, s } = U,
      t = U.focus.ta,
      p = c.source,
      h = c.sensorA,
      v = c.slip;
    const sensor = (x) =>
      `m ${x.mass} µg · k ${x.stiffness} N/m · ζ ${x.damping} · kc/k ${x.coupling}% · ${tr("같은 쪽|near")} ${x.leak}%`;
    if (c.data)
      return [
        esc(c.data.name) +
          " · " +
          tr("외부 CSV · 출처 별도 확인|External CSV · verify provenance"),
        tr("선택 채널|Selected channel") +
          " " +
          esc(t.channel) +
          " · Δt " +
          n(t.dt, 7) +
          " µs · " +
          n(t.band) +
          " Hz · ±" +
          n(t.uncertainty) +
          " µs · " +
          tr("포화|Clip") +
          " ±" +
          n(t.clip) +
          " " +
          t.unit,
      ];
    return [
      tr("시드|Seed") + " " + p.seed + " × " + p.runs,
      ...(c.mode === "impact"
        ? [
            `${p.force} nN × ${p.width} µs · T ${p.temp} K · Δt ${p.dt} µs · ${p.bw} kHz · ${p.bits} bit · ±${p.clip} nm · σ ${p.noise} nm`,
            `${tr("충격 간격|Impact gap")} ${p.gap} µs × ${p.second} · ${tr("반사|Echo")} ${p.echoDelay} µs × ${p.echoRatio}`,
            (c.changeSensor ? "A " : "A / B ") + sensor(h),
            ...(c.changeSensor ? ["B " + sensor(c.sensorB)] : []),
          ]
        : [
            `${v.mass} kg · ${v.force} N · μ ${v.mu} → ${v.friction} @ ${v.delay} ms · τ ${v.tau} ms · Δt 1 ms`,
            `σ ${v.noise} mm/s · N ${v.points} · ${tr("공통|common")} σ ${v.common} mm/s`,
          ]),
    ];
  }
  function presentation(hash = "", includeNotes = true) {
    const { s, c, focus: r, view } = U,
      t = r.ta,
      g = c.grip;
    const source = tr(
      c.data
        ? "CSV 관측|Imported CSV"
        : c.mode === "impact"
          ? "합성 충격|Synthetic impacts"
          : "합성 속도|Synthetic velocity",
    );
    const title = esc(
      c.title ||
        tr(
          c.mode === "impact"
            ? "접촉 신호 설계 검토|Impact signal review"
            : "미끄럼 신호 설계 검토|Slip signal review",
        ),
    );
    const head = (page, word) =>
      `<div class="mast"><b>IL <i>TOUCH</i></b><span>${word}　 /　 ${page}</span></div>`;
    const footer = () =>
      `<div class="foot"><span>IL LABS　·　${T.ENGINE}</span><span class="digest">${hash ? "SHA-256　" + hash : tr("프로젝트 지문은 내보낸 ZIP에서 확인하세요.|See ZIP for project checksum.")}</span></div>`;
    const kheads = [
      "",
      "<span class='swA'>A　" + L(c.a.method) + "</span>",
      "<span class='swB'>B　" + L(c.b.method) + "</span>",
    ];
    const delta = s.b.mean - s.a.mean;
    const worst = s.worst;
    const conditions =
      tr("채점|Scored") +
      " " +
      s.a.count +
      " / " +
      s.a.all +
      "　·　±" +
      n(c.tolerance) +
      " µs　·　" +
      tr("기한|Deadline") +
      " " +
      n(c.deadline) +
      " µs　·　" +
      tr(
        c.changeSensor
          ? "서로 다른 센서|Different sensors"
          : "같은 관측|Shared signal",
      );
    let scope = `<section class="sheet">${head("01", "DESIGN REVIEW")}<div class="key">${source}　/　${conditions}</div><h1>${title}</h1>
 <div class="taken"><strong>${U.verdict(s)}</strong>${esc(s.issues.map(L).join(" · ") || tr("독립 검증 전까지 적용 보류|Pending independent confirmation"))}</div>
 <p class="miniature">${c.data ? esc(c.data.name.slice(0, 80)) : c.mode === "impact" ? info()[2] + " · " + c.source.force + " nN · " + c.source.temp + " K" : info()[1]}</p><div class="numbers">${both((k) => `<div>${k.toUpperCase()} · ${tr("완전 일치|Exact")}　${div(s[k].exact, s[k].count)}<b class="sw${k.toUpperCase()}">${pct(s[k].rate, 2)}</b></div>`)}<div>${tr("추정 에너지 차이 / 기록|Est. Δ / record")}　B − A<b>${delta > 0 ? "+" : ""}${n(delta, 5)} µJ</b></div></div>
 <div class="pair"><div>${table(kheads, [
   met(s, "오경보|Extra alarms", (x) => (x.count ? x.fp : "—")),
   met(s, "누락 + 초과|Miss + late", (x) => (x.count ? x.miss : "—")),
   met(s, "기한 초과|Late only", (x) => (x.count ? x.late : "—")),
   met(s, "보류|Holds", (x) => x.held),
   met(s, "검출 / 기준|Timely / targets", (x) => div(x.tp, x.direct)),
 ])}</div><div>${table(kheads, [
   met(s, "지연 p50 µs|Lag p50 µs", (x) => n(x.p50, 2)),
   met(s, "지연 p95 µs|Lag p95 µs", (x) => n(x.p95, 2)),
   met(s, "CPU 기상|CPU wakes", (x) => x.stats.wakes),
   met(s, "µJ / 기록|µJ / record", (x) => n(x.mean, 4)),
   met(s, "평균 µW|Mean µW", (x) => n(x.power, 2)),
 ])}</div></div>
 <h2>${tr("선택 기록|Selected record")}　${esc(t.id)}　<small>${n(view.start)}–${n(view.end)} µs · ${fmt(t.values.length)} × ${n(t.dt, 6)} µs</small></h2>
 ${graph(r, view)}<div class="miniature"><b class="swA">A　${L(r.a.result.status)}</b>　<b class="swB">B　${L(r.b.result.status)}</b>　 ·　${tr("위는 관측, 아래는 판독 점수 / 트리거　● 검출　□ 보류　× 기각　┤ 완료|Top signal, bottom score / trigger　● hit　□ held　× rejected　┤ done")}</div>
 <p>${esc(U.why(r))}</p>
 <h2>${tr("우선 검토 사례|Priority case")}　${s.worst.rank ? esc(worst.id) + "　A " + L(worst.a.result.status) + "　/　B " + L(worst.b.result.status) : "—"}</h2>
 <p>${s.worst.rank ? esc(U.why(worst)) : ""}</p>
 <p class="last"><b>${tr("다음 시험|Next test")}</b>　${next(s)}</p>
 <small class="last">${tr("판정은 설정한 모형과 참고 시각에 의존합니다. 비용은 가정값이며 실기 성능과 안전성을 보증하지 않습니다.|Results depend on the model and reference times. Estimated costs only. Hardware performance and safety remain unverified.")}</small>
 ${footer()}</section>`;

    const readers = both((k) => {
      let a = c[k];
      return `<p><b class="sw${k.toUpperCase()}">${k.toUpperCase()}　${L(a.method)}</b>　${L(a.polarity)} · ${a.threshold} ${t.unit} · ${tr("대기|Holdoff")} ${a.hold} µs · ${tr("연속 표본|Debounce")} ${a.debounce}</p>`;
    });
    const assumptions = Object.keys(c.cost)
      .map(
        (key) =>
          tr(U.names.cost[key]) + " " + c.cost[key] + " " + U.units.cost[key],
      )
      .join("　·　");
    const rows = Object.entries(U.costs).map(([k, name]) =>
      met(s, name, (v) => n(v.costs[k], 5)),
    );
    const stats = [
      met(s, "완전 일치 참고 95%|Exact 95% range", (x) =>
        x.ci ? x.ci.map((v) => pct(v)).join("–") : "—",
      ),
      met(s, "두 번째 사건 누락|Second miss", (x) =>
        div(x.recontact, x.second),
      ),
      met(s, "반사 동반 복수 경보|Echo multi-alarm", (x) =>
        div(x.badEcho, x.fake),
      ),
      met(s, "무입력 오경보|Quiet false", (x) => div(x.quietFalse, x.quiet)),
      met(s, "포화 기록|Clipped records", (x) => x.saturation),
      met(s, "처리 최대 µs|Max lag µs", (x) =>
        n(x.stats.stage1 ? x.stats.peakLag : null),
      ),
      met(
        s,
        "검사 / 재검사|Checks / reviews",
        (x) => x.stats.stage1 + " / " + x.stats.stage2,
      ),
      met(s, "표본 버퍼 B|Buffer B", (x) => x.stats.bytes),
      met(s, "CPU 주기|CPU cycles", (x) => n(x.stats.cycles)),
      met(s, "상시 연산|Gate ops", (x) => n(x.stats.ops)),
      met(s, "µJ / 완전 일치|µJ / exact", (x) => n(x.perCorrect, 5)),
    ];
    let more = `<section class="sheet">${head("02", "METHOD & COST")}<div class="key">${source}　/　${tr("재현 조건|Reproduction settings")}</div><h1>${tr("검토 근거와 비용 명세|Evidence and cost ledger")}</h1>
 <p>${info().join("<br>")}</p>${readers}<p>${tr("영점 표본|Zero samples")}　${c.base}　 ·　${conditions}</p>
 <div class="pair"><div><h2>${tr("비용 항목별 총합|Cumulative costs")}</h2>${table(["µJ", "A", "B"], [...rows, met(s, "합계|Total", (v) => n(v.energy, 5))])}</div><div><h2>${tr("오류와 작업량|Error and work details")}</h2>${table(["", "A", "B"], stats)}</div></div>
 <p class="miniature">${tr("가정한 기상 시간에서 기상비 손익분기|Break-even per wake at fixed latency")}　${n(s.breakEven, 6)} µJ　 ·　${tr("대응된 사건 중 기한 내 결정만 지연 통계에 포함|Lags use only on-time, matched events")}</p>
 <h2>${tr("내장 회로 단가 가정|Embedded device assumptions")}</h2>
 <p class="miniature">${esc(assumptions)}</p>
 <h2>${tr("판독과 해석 범위|Interpretation")}</h2>
 <p class="miniature">${tr("허용차 안에서 시각순으로 1대1 대응합니다. 충격은 첫 직접 충격부터, 미끄럼은 각 시작 시각부터 기한을 셉니다. 포화·보류·기한 초과는 완전 일치에서 제외합니다. 정답 미입력과 시각 조건 미충족은 채점하지 않습니다. 비용은 모든 기록에 적용합니다.|Chronological matching within tolerance. Deadlines start at the first direct impact or each slip onset. Clipping, holds and late decisions prevent exact matches. Missing targets or insufficient timing metadata prevent scoring. Costs include all records.")}</p>
 <p class="miniature">${tr("반복·대조 쌍은 독립이 아니므로 Wilson 95%는 참고치입니다. 우선 사례는 B의 누락·오경보·보류·포화 순 가중 점수로 고릅니다. 미측정 단가, 라벨 오류, 시험 밖 조건에 따라 결론은 달라집니다.|Wilson 95% intervals are descriptive. Repeats and twins are dependent. Priority uses weighted misses, extras, holds and clipping for B. Real rates, label errors and other conditions can change results.")}</p>
 ${g ? `<p>IL GRIP · ${esc(g.id)} · ${g.mass} kg · μ ${g.mu} · ${g.area} mm² · ${g.cap} kPa · ${g.acc} m/s²</p>` : ""}
 ${c.data?.signalHash ? `<div class="hash">INPUT SHA-256　${esc(c.data.signalHash)}</div>` : ""}
 <p class="miniature last">${tr("프로젝트 JSON과 CSV를 함께 보관하세요. 파일 지문은 내용 대조용입니다.|Retain the project JSON and CSV files. Fingerprints are for content comparison.")}</p>${footer()}</section>`;
    const notes =
      includeNotes && c.notes.trim()
        ? `<section class="sheet appendix">${head("03", "REVIEW NOTES")}<h1>${tr("검토 메모|Review notes")}</h1><div class="memo">${esc(c.notes)}</div>${footer()}</section>`
        : "";
    return scope + more + notes;
  }
  function prepare(hash = "", notes = true) {
    const el = $("printRoot");
    el.innerHTML = U.dirty
      ? `<p>${tr("변경한 조건을 다시 분석한 뒤 보고서를 인쇄하세요.|Analyze changed inputs before printing.")}</p>`
      : U.focus
        ? presentation(hash, notes)
        : "";
    return el.innerHTML;
  }
  let printing = false,
    ready = null;
  async function preview() {
    U.pause();
    const json = await U.snapshot(),
      hash = JSON.parse(json).sha256;
    const html = prepare(hash);
    ready = {
      c: U.c,
      view: JSON.stringify(U.view),
      title: U.c.title,
      notes: U.c.notes,
      grip: U.c.grip,
      truth: U.showTruth,
    };
    modal(
      tr("보고서 미리보기|Report preview"),
      `<p class="sub">${tr("A4 · 배율 100% · 브라우저 머리글과 바닥글 끄기 · PDF로 저장. 정답이 있으면 그래프에 표시합니다.|A4 · scale 100% · disable browser headers and footers · save as PDF. Available references are shown.")}</p><div id="previewReport">${html}</div>`,
      btn("done", "닫기|Close") +
        btn("doPrint", "인쇄 / PDF 저장|Print / Save PDF", "black", "page"),
      true,
    );
    bind("doPrint", async () => {
      await Promise.all(q("#printRoot img").map((img) => img.decode()));
      U.close();
      printing = true;
      try {
        window.print();
      } finally {
        printing = false;
      }
    });
  }
  function reportKeys() {
    bind("pdf", preview);
    bind("help", () => U.guide(), false);
    bind("self", () => U.selfCheck());
    window.addEventListener("beforeprint", () => {
      U.pause();
      if (
        !printing &&
        (U.dirty ||
          !ready ||
          ready.c !== U.c ||
          ready.view !== JSON.stringify(U.view) ||
          ready.title !== U.c.title ||
          ready.notes !== U.c.notes ||
          ready.grip !== U.c.grip ||
          ready.truth !== U.showTruth)
      )
        prepare();
    });
  }
  Object.assign(U, { prepare, presentation, reportKeys });
})(globalThis.TouchUI, globalThis.ILTouch);
