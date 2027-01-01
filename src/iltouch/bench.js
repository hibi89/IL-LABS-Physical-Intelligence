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
    options,
    table,
    btn,
    svg,
    L,
    kind,
    status,
    modal,
    bind,
    both,
    met,
    stamp,
    download,
  } = U;
  const panel = $("workspace");
  const buttons = (label, tools) =>
    `<div class="toolbar"><b>${label}</b><div class="actions">${tools}</div></div>`;
  function go(i) {
    U.select(i);
    $("chart").focus({ preventScroll: true });
    q(".scope")[0].scrollIntoView({ block: "nearest" });
  }
  function recordTable() {
    const { s, c } = U;
    const choices = [
      ["all", tr("전체 기록|All records")],
      ["problem", tr("오류 또는 보류|Errors / holds")],
      ["b", tr("B만 실패|B failed only")],
      ["a", tr("A만 실패|A failed only")],
      ["false", tr("오경보|Extra alarms")],
      ["miss", tr("누락·지연|Miss / late")],
      ["hold", L("hold")],
      ["clip", L("saturated")],
      ["blind", L("unlabelled")],
      ["diff", tr("판정 불일치|Disagreement")],
    ];
    panel.innerHTML =
      buttons(
        `<span id="loaded"></span>`,
        `<input type="search" id="search" aria-label="${tr("기록 검색|Search")}" value="${esc(U.search)}" placeholder="${tr("이름 · ID 검색|Name or ID")}"><select id="filter" aria-label="${tr("필터|Filter")}">${options(choices, U.filter)}</select>` +
          btn("worst", "최악 사례 열기|Open worst", "border", "right") +
          btn("stats", "지표 상세|Metrics", "black"),
      ) +
      `<div id="resultList"></div><div class="toolbar"><span id="pageInfo" class="muted"></span><div class="actions">${btn("pBack", "이전|Prev", "border", "left")}${btn("pNext", "다음|Next", "border", "right")}</div></div>`;
    function renderTable() {
      const matches = s.list.filter((x) => {
        if (
          U.search &&
          !U.rowName(x.ta).toLowerCase().includes(U.search.toLowerCase())
        )
          return false;
        let a = x.a.result,
          b = x.b.result;
        const bad = (y) => y.graded && y.status !== "ok";
        return {
          all: true,
          problem: bad(a) || bad(b),
          b: bad(b) && a.status === "ok",
          a: bad(a) && b.status === "ok",
          false: a.fp || b.fp,
          miss: a.fn || b.fn || a.late || b.late,
          hold: a.held || b.held,
          clip: x.ta.clipped || x.tb.clipped,
          blind: !b.graded,
          diff:
            a.status !== b.status || a.alarms !== b.alarms || a.held !== b.held,
        }[U.filter];
      });
      let n = matches.length,
        per = 15,
        max = Math.max(0, Math.ceil(n / per) - 1);
      U.page = Math.min(U.page, max);
      $("loaded").textContent =
        tr("기록|Records") + " " + n + " / " + s.list.length;
      const start = U.page * per,
        rows = matches.slice(start, start + per).map((x) => {
          const g = (k) => x[k].result,
            f = (k) => {
              let y = g(k);
              return y.graded
                ? [y.fp, y.fn + y.late, y.held].join(" / ")
                : "— / — / " + y.held;
            };
          let cells = [
            `<button class="recordLink">${esc(U.rowName(x.ta))}</button>`,
            x.ta.labels
              ? x.ta.labels.filter((e) => e.kind !== "echo").length
              : "—",
            status(g("a").status),
            status(g("b").status),
            f("a"),
            f("b"),
            x.a.stats.wakes + " / " + x.b.stats.wakes,
            fmt(x.a.energy.total, 4) + " / " + fmt(x.b.energy.total, 4),
          ];
          return `<tr data-row="${x.index}" class="linkRow ${U.focus.index === x.index ? "selected" : ""}">${cells.map((y) => `<td>${y}</td>`).join("")}</tr>`;
        });
      const key = tr("오경보/누락/보류|Extra/miss/held");
      $("resultList").innerHTML = n
        ? `<div class="scroll">${table([tr("기록 ID|Record ID"), tr("기준 사건|Targets"), "A", "B", "A " + key, "B " + key, tr("기상 A/B|Wakes A/B"), "µJ　A / B"], rows)}</div>`
        : `<p class="callout">${tr("이 조건에 맞는 기록이 없습니다.|No records match the filter.")}</p>`;
      q("[data-row]", $("resultList")).forEach(
        (e) => (e.onclick = () => go(+e.dataset.row)),
      );
      $("pageInfo").textContent =
        (n ? start + 1 + "–" + Math.min(n, start + per) + " / " + n : "") +
        "　" +
        tr(
          "누락에는 시간 초과 포함 · 에너지는 가정값|Misses include late decisions · energy is estimated",
        );
      $("pBack").disabled = U.page === 0;
      $("pNext").disabled = U.page >= max;
    }
    $("pBack").onclick = () => {
      U.page--;
      renderTable();
    };
    $("pNext").onclick = () => {
      U.page++;
      renderTable();
    };
    $("filter").onchange = (e) => {
      U.filter = e.target.value;
      U.page = 0;
      renderTable();
    };
    $("search").oninput = (e) => {
      U.search = e.target.value;
      U.page = 0;
      renderTable();
    };
    $("worst").disabled = !s.a.count || !s.worst.rank;
    $("worst").onclick = () => {
      U.search = "";
      U.filter = "all";
      U.page = Math.floor(s.worst.index / 15);
      go(s.worst.index);
    };
    bind("stats", metrics);
    renderTable();
  }
  function metrics() {
    const s = U.s,
      divide = (x, y) => (y ? x + " / " + y + "　" + pct(x / y) : "—");
    const rows = [
      met(s, "완전 일치 / 채점|Exact / scored", (x) =>
        divide(x.exact, x.count),
      ),
      met(s, "참고 Wilson 95%|Descriptive Wilson 95%", (x) =>
        x.ci ? x.ci.map((z) => pct(z)).join(" – ") : "—",
      ),
      met(s, "채점 제외 / 전체|Excluded / total", (x) =>
        divide(x.unscored, x.all),
      ),
      met(s, "기한 내 검출 / 사건|On time / targets", (x) =>
        divide(x.tp, x.direct),
      ),
      met(s, "미대응 / 시간 초과|Unmatched / late", (x) =>
        x.count ? x.fn + " / " + x.late : "—",
      ),
      met(s, "오경보 / 전체 경보 (채점)|Extras / alarms (scored)", (x) =>
        divide(x.fp, x.fp + x.tp + x.late),
      ),
      met(s, "무입력 경보 기록|Quiet records with alarms", (x) =>
        divide(x.quietFalse, x.quiet),
      ),
      met(s, "두 번째 사건 누락|Missed second event", (x) =>
        divide(x.recontact, x.second),
      ),
      met(
        s,
        "반사 동반 단일 충격 중 복수 검출|Multiple alarms on single + echo",
        (x) => divide(x.badEcho, x.fake),
      ),
      met(s, "보류 포함 / 전체|With holds / total", (v) =>
        divide(
          s.list.filter((r) => r[v === s.a ? "a" : "b"].result.held).length,
          v.all,
        ),
      ),
      met(s, "포화 / 전체|Clipped / total", (x) => divide(x.saturation, x.all)),
      met(
        s,
        "지연 p50 / p95 (µs)|Lag p50 / p95 (µs)",
        (x) => fmt(x.p50) + " / " + fmt(x.p95),
      ),
      met(s, "최대 처리 시간 (µs)|Longest trigger-to-decision (µs)", (x) =>
        x.stats.stage1 ? fmt(x.stats.peakLag) : "—",
      ),
      met(s, "기록당 에너지 (µJ)|Energy / record (µJ)", (x) => fmt(x.mean, 5)),
      met(s, "완전 일치 1건당 에너지 (µJ)|Energy / exact record (µJ)", (x) =>
        fmt(x.perCorrect, 5),
      ),
    ];
    modal(
      tr("전체 지표|Study metrics"),
      `<div class="scroll">${table([tr("지표|Metric"), "A", "B"], rows)}</div><p class="sub">${tr("시간 허용차 안에서 순서대로 1대1 대응합니다. 기한 내 결정 지연은 정답 시각 기준으로 이른 검출 시 음수가 될 수 있습니다. 반복과 대조 쌍이 있어 신뢰구간은 참고치입니다.|One-to-one chronological matching. On-time lag can be negative when a decision precedes the reference within tolerance. Repeated cases and twins are correlated. Intervals are descriptive.")}</p>`,
    );
  }
  function scan() {
    const { c, scanned: allRows } = U;
    const rows = allRows ? T.narrow(allRows, U.s.a, U.priority, U.guard) : null;
    const { min, max, count } = U.lastScan || {
      min: Math.max(0.000001, +(c.b.threshold * 0.3).toPrecision(5)),
      max: Math.min(1e6, +(c.b.threshold * 1.8).toPrecision(5)),
      count: 11,
    };
    const n = (id, v, label) =>
      `<label>${tr(label)} <input type="number" id="${id}" value="${v}" step="any"></label>`;
    panel.innerHTML =
      buttons(
        tr("후보 B · 3가지 방식|Candidate B · 3 readers") +
          " (" +
          U.unit() +
          ")",
        n("lo", min, "최소|Min") +
          n("hi", max, "최대|Max") +
          n("steps", count, "단계|Steps") +
          btn("explore", "탐색 실행|Scan", "black") +
          (rows ? btn("downScan", "CSV", "border", "down") : ""),
      ) +
      `<p class="blurb">${tr("입력한 범위를 2~31단계로 나눕니다. 손실은 오경보 + 누락(기한 초과 포함) + 보류입니다. 동률은 완전 일치 수, 누락, 비용 순으로 비교합니다. 선택한 값은 별도 기록으로 재시험하세요.|Choose 2–31 steps. Loss adds extras, missed or late events, and holds. Ties favor exact records, fewer misses, then lower energy. Retest selections on independent data.")}</p>`;
    const fields = ["lo", "hi", "steps"].map($);
    let edited = 0;
    const end = panel.lastElementChild;
    for (const field of fields)
      field.oninput = () => {
        edited++;
        if (!allRows) return;
        U.scanned = null;
        while (end.nextElementSibling) end.nextElementSibling.remove();
        $("downScan").disabled = true;
        panel.insertAdjacentHTML(
          "beforeend",
          `<p class="callout">${tr("범위가 달라졌습니다. 다시 탐색하세요.|The grid changed. Run the scan again.")}</p>`,
        );
      };
    bind("explore", async () => {
      const id = edited,
        min = +$("lo").value,
        max = +$("hi").value,
        count = +$("steps").value;
      const result = await U.work("scan", [c, min, max, count]);
      if (id !== edited || U.c !== c || U.dirty) return;
      U.lastScan = { min, max, count };
      U.scanned = result;
      if (U.tab === "scan") scan();
    });
    if (rows) {
      const sealed = allRows[0].loss !== null;
      if (sealed)
        panel.insertAdjacentHTML(
          "beforeend",
          `<div class="toolbar"><div class="actions"><label>${tr("우선 기준|Priority")} <select id="priority">${options(
            [
              ["loss", tr("합계 손실 최소|Fewest total errors")],
              ["miss", tr("누락 최소|Fewest misses")],
              ["fp", tr("오경보 최소|Fewest extra alarms")],
              ["exact", tr("완전 일치 최대|Most exact records")],
              [
                "mean",
                tr("A 이상 조건에서 에너지 최소|Lowest energy within guard"),
              ],
            ],
            U.priority,
          )}</select></label><label style="display:flex;align-items:center;gap:4px"><input type="checkbox" id="guard" ${U.guard || U.priority === "mean" ? "checked" : ""} ${U.priority === "mean" ? "disabled" : ""}>${tr("A보다 악화된 후보 제외|Exclude regressions vs A")}</label></div><span class="muted">${tr("표시|Showing")} ${rows.length} / ${allRows.length} · ${tr("일치·누락·초과·오경보·보류·포화 건수 비교|Checks exacts, misses, late, extras, holds and clipping")}</span></div>`,
        );
      if (sealed) {
        $("priority").onchange = (e) => {
          U.priority = e.target.value;
          scan();
        };
        $("guard").onchange = (e) => {
          U.guard = e.target.checked;
          scan();
        };
      }
      if (!rows.length) {
        panel.insertAdjacentHTML(
          "beforeend",
          `<p class="callout">${tr("비교 조건을 모두 지킨 후보가 없습니다. 기준 A를 유지하고 실패 사례를 확인하세요.|No candidate met all constraints. Retain A and inspect the failures.")}</p>`,
        );
        bind("downScan", () => download("scan-all.csv", T.sweepCSV(allRows)));
        return;
      }
      panel.insertAdjacentHTML(
        "beforeend",
        `<p class="callout">${tr(sealed ? "현재 데이터에서 고른 탐색값입니다. 일반화 성능은 미확인입니다.|Exploration on current data. Generalization is unverified." : "정답 누락, 불충분한 시간 정보 또는 기준 사건 부족으로 순위를 매기지 않습니다.|No ranking without complete, time-qualified references and a target event.")}</p><div class="scroll">${table(
          [
            tr("방식|Reader"),
            tr("문턱|Level"),
            tr("손실|Loss"),
            tr("완전 일치|Exact"),
            tr("오경보|Extras"),
            tr("누락|Miss"),
            tr("보류|Hold"),
            tr("검출|Hits"),
            "P95 µs",
            "µJ / " + tr("기록|record"),
            "",
          ],
          rows.map((r, i) => [
            L(r.method),
            r.threshold,
            r.loss ?? "—",
            pct(r.rate),
            r.count ? r.fp : "—",
            r.count ? r.miss : "—",
            r.held,
            r.alarms,
            fmt(r.p95),
            fmt(r.mean, 4),
            `<button data-adopt="${i}" class="swB">${tr("B에 적용|Apply B")} →</button>`,
          ]),
        )}</div>`,
      );
      q("[data-adopt]").forEach(
        (e) =>
          (e.onclick = async () => {
            if (!U.clean()) return;
            try {
              let r = rows[+e.dataset.adopt];
              let next = T.clone(c);
              next.b.method = r.method;
              next.b.threshold = r.threshold;
              await U.compute(next, { keep: true, tab: "all" });
              U.toast(
                tr(
                  "적용했습니다. 독립 기록에서 재시험하세요.|Applied. Retest independently.",
                ),
              );
              go(U.focus.index);
            } catch (e) {
              U.error(e);
            }
          }),
      );
      bind("downScan", () => download("scan.csv", T.sweepCSV(rows)));
    }
  }

  function map() {
    const { grid, c } = U;
    if (c.data || c.mode !== "impact") {
      panel.innerHTML = `<p>${tr("충격 합성 예제에서 간격과 반사 위치를 바꿀 수 있습니다. 측정 CSV와 미끄럼 속도에는 이 물리 변환을 적용하지 않습니다.|Only synthetic impacts have adjustable gap and path. Recorded CSV and slip velocity bypass this model.")}</p>`;
      return;
    }
    panel.innerHTML =
      buttons(
        tr(
          "두 충격 간격 (µs) × 같은 쪽 반사 비율|Gap (µs) × near-side echo fraction",
        ),
        btn("runMap", "45개 조건 계산|Run 45 conditions", "black") +
          (grid ? btn("downGrid", "CSV", "border", "down") : ""),
      ) +
      `<p class="blurb">${tr("A 센서를 공통으로 씁니다. 조건별로 재접촉·반사·중첩·단일 4종을 최대 4회 반복합니다. 칸 위는 B, 아래는 A의 완전 일치율입니다. 칸을 누르면 사례를 검토합니다.|Sensor A is shared. Four cases, up to four repeats each. Top is B exact rate, bottom is A. Select a cell for details.")}</p>`;
    bind("runMap", async () => {
      U.grid = await U.work("matrix", [c]);
      map();
    });
    if (!grid) return;
    panel.insertAdjacentHTML(
      "beforeend",
      `<div class="scroll" style="margin-top:16px"><div class="matrix"><b>µs →</b>${T.GAPS.map((k) => `<b>${k}</b>`).join("")}${grid.map((r, i) => `${i % 15 === 0 ? `<b>${r.leak}%</b>` : ""}<button data-cell="${i}" style="background:rgba(${r.b.rate >= r.a.rate ? "12,157,132" : "250,109,40"},${0.09 + Math.abs(r.b.rate - r.a.rate) * 0.45})">${pct(r.b.rate, 1)}<small>${pct(r.a.rate, 1)}</small></button>`).join("")}</div></div><p class="sub">${tr("녹색은 B의 일치율이 A 이상인 칸, 주황색은 낮은 칸입니다. 비용과 실패 유형도 확인하세요.|Green means B matched at least as often as A. Orange indicates lower exact rate. Check errors and costs too.")}</p>`,
    );
    bind("downGrid", () => download("gap-map.csv", T.matrixCSV(grid)));
    for (let e of q("[data-cell]"))
      e.onclick = () => {
        if (!U.clean()) return;
        const r = grid[+e.dataset.cell];
        modal(
          r.gap + " µs　/　" + r.leak + "%",
          `<p>${tr("선택 조건의 B 최악 사례|Worst B record in this cell")} · ${esc(r.id)}</p>${table(
            [
              "",
              tr("일치|Exact"),
              tr("오경보|Extra"),
              tr("누락|Miss"),
              tr("보류|Held"),
              "µJ",
            ],
            ["a", "b"].map((k) => [
              k.toUpperCase(),
              r[k].exact + " / " + r[k].all,
              r[k].fp,
              r[k].miss,
              r[k].held,
              fmt(r[k].mean, 4),
            ]),
          )}<p class="sub">${tr("적용하면 A 센서를 공유하고 대조 쌍, 무입력, 과부하도 포함한 전체 기록으로 다시 분석합니다.|Applying shares sensor A and restores all case types, including twins, quiet, and overload.")}</p>`,
          btn("done", "닫기|Close") +
            btn("applyCell", "조건 적용 후 열기|Apply & inspect", "black"),
        );
        bind("applyCell", async () => {
          let copy = T.clone(c);
          copy.source.gap = r.gap;
          copy.sensorA.leak = r.leak;
          copy.changeSensor = false;
          await U.compute(copy);
          go(U.s.list.findIndex((x) => x.id === r.id));
        });
      };
  }
  const costs = {
    front: "센서 구동|Sensor drive",
    conditioning: "신호 조절|Conditioning",
    extra: "B 추가 회로|B overhead",
    adc: "측정·변환|Conversion",
    storage: "저장 및 이동|Buffer I/O",
    gate: "상시 연산|Front-end math",
    compute: "CPU 처리와 재판정|CPU and review",
    wake: "기상|Wake",
    idle: "유휴|Idle",
    calibration: "교정 배분|Calibration share",
  };
  const ops = {
    samples: "표본|Samples",
    ops: "상시 연산 수|Front-end ops",
    writes: "쓰기|Writes",
    reads: "읽기|Reads",
    bytes: "버퍼 최대 (B)|Peak buffer (B)",
    peakQueue: "동시 미완료 최대|Peak jobs in flight",
    stage1: "검사 시작|Triggers",
    stage2: "2차 판정|Reviews",
    wakes: "CPU 기상|Wakes",
    cycles: "CPU 주기|CPU cycles",
    duration: "기록 길이 (µs)|Input (µs)",
    span: "처리 포함 (µs)|Window (µs)",
  };
  function cost() {
    const { s, c } = U;
    const delta = s.b.mean - s.a.mean,
      even = s.breakEven;
    const cols = (arr, pick) =>
      Object.entries(arr).map(([k, v]) => met(s, v, (x) => fmt(pick(x, k), 5)));
    panel.innerHTML =
      buttons(
        tr("내장 회로 추정 비용|Embedded cost model"),
        btn(
          "costEdit",
          "단가와 기상 시간|Energy & timing",
          "black",
          "sliders",
        ) + btn("costCSV", "CSV", "border", "down"),
      ) +
      `<p class="blurb">${tr("가정한 기상비와 전력을 사용한 모형입니다. 비용은 미채점 기록과 처리 대기, 오경보까지 포함합니다. PC가 분석에 쓴 시간과 구분하세요.|Assumed rates include unscored records, queues, and false alarms. Host-side runtime is separate.")}</p><p class="sub">${tr("실기 미교정 · 가정값|Uncalibrated assumptions")} CPU ${c.cost.clock} MHz · ${c.cost.wakeTime} µs · ${c.cost.wake} µJ / wake</p><div class="costs">${both((k) => `<div>${k.toUpperCase()} · ${tr("기록당 에너지|Per record")}<b>${fmt(s[k].mean, 5)} µJ</b>${fmt(s[k].power, 3)} µW</div>`)}<div>B − A<b>${delta > 0 ? "+" : ""}${fmt(delta, 5)} µJ</b>${s.a.mean ? pct(delta / s.a.mean, 2) : "—"}</div><div>${tr("기상비 손익분기|Break-even per wake")}<b>${even == null ? "—" : fmt(even, 5) + " µJ"}</b>${tr("현재 가정|Assumed")} ${c.cost.wake} µJ</div></div><div class="pair"><div class="scroll">${table([tr("누적 µJ|Total µJ"), "A", "B"], [...cols(costs, (x, k) => x.costs[k]), met(s, "합계|Total", (x) => fmt(x.energy, 5))])}</div><div class="scroll">${table(
        [tr("작업량|Work"), "A", "B"],
        cols(ops, (x, k) => x.stats[k]),
      )}</div></div><p class="sub">${tr("기록마다 CPU 수면 상태로 시작합니다. 실행 중 추가 호출은 합칩니다. 기상 시간이 고정일 때 두 비용이 같아지는 비음수 기상비만 표시합니다. 버퍼는 표본 저장 공간이며 전체 RAM이 아닙니다.|Each record starts asleep. Calls during service merge. Break-even requires a non-negative crossover at fixed wake latency. Buffer excludes other RAM.")}</p>`;
    bind("costEdit", () => U.settingsDialog(true));
    bind("costCSV", () => download("costs.csv", U.costCSV()));
  }
  function note() {
    const { c } = U,
      g = c.grip;
    panel.innerHTML =
      buttons(
        tr("동료에게 남길 내용|Review notes"),
        btn(
          "grip",
          "IL GRIP 품목표 연결|Link IL GRIP item",
          "border",
          "folder",
        ) + (g ? btn("unlink", "연결 해제|Unlink") : ""),
      ) +
      `<p class="blurb">${g ? esc(g.id) + "　" + g.mass + " kg　μ " + g.mu + "　" + g.area + " mm²　" + g.cap + " kPa　" + g.acc + " m/s²" : tr("품목표는 참고 자료로만 보관합니다. 질량과 악력만으로 파형을 만들지 않습니다.|Item details are for context only. A mass and grip force cannot determine a waveform.")}</p><textarea id="notes" maxlength="2000" class="note" placeholder="${tr("센서 모델, 시험 조건, 정답 출처, 의심 원인과 다음 시험을 적으세요.|Describe instrument, test settings, reference source, suspected cause and next test.")}"></textarea><small>${tr("메모는 프로젝트에 포함됩니다. 원본은 별도로 보관하세요.|Notes travel with the project. Retain originals separately.")}</small>`;
    $("notes").value = c.notes;
    $("notes").oninput = (e) => {
      c.notes = e.target.value;
      U.changed = true;
    };
    bind("grip", () => U.grip());
    if (g)
      bind("unlink", () => {
        c.grip = null;
        U.changed = true;
        note();
      });
  }
  function bench() {
    for (let el of q("[data-tab]")) {
      el.classList.toggle("active", el.dataset.tab === U.tab);
      el.setAttribute("aria-pressed", el.dataset.tab === U.tab);
    }
    ({
      all: recordTable,
      scan,
      matrix: map,
      retest: U.retestPanel,
      lot: U.lotPanel,
      cost,
      note,
    })[U.tab]();
  }
  function costCSV() {
    const { s, c } = U;
    const out = [["group", "key", "A", "B", "unit"]];
    for (let k of Object.keys(c.cost))
      out.push([
        "assumption",
        k,
        k === "extra" ? 0 : c.cost[k],
        c.cost[k],
        U.units.cost[k],
      ]);
    for (let k of Object.keys(costs))
      out.push(["energy", k, s.a.costs[k], s.b.costs[k], "uJ"]);
    for (let k of Object.keys(ops))
      out.push([
        "work",
        k,
        s.a.stats[k],
        s.b.stats[k],
        ["span", "duration"].includes(k) ? "us" : k === "bytes" ? "B" : "count",
      ]);
    return T.csv([
      ...out,
      ["energy", "total", s.a.energy, s.b.energy, "uJ"],
      ["energy", "per_record", s.a.mean, s.b.mean, "uJ"],
      ["power", "average", s.a.power, s.b.power, "uW"],
    ]);
  }
  Object.assign(U, { bench, costs, ops, costCSV, go });
})(globalThis.TouchUI, globalThis.ILTouch);
