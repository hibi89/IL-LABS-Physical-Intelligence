"use strict";
((U, T) => {
  const { $, q, tr, esc, fmt, pct, table, btn, modal, bind, download, L, tag } =
    U;
  function tableRetest(r) {
    const rows = [];
    for (const [key, s] of [
      [tr("현재|Current"), U.s],
      [tr("재시험|Retest"), r.s],
    ]) {
      for (let k of ["a", "b"]) {
        let v = s[k];
        rows.push([
          key + "　" + k.toUpperCase(),
          v.count + " / " + v.all,
          v.count ? v.exact : "—",
          pct(v.rate, 2),
          v.count ? v.fp : "—",
          v.count ? v.miss : "—",
          v.held,
          v.count ? v.late : "—",
          fmt(v.p95, 3),
          fmt(v.mean, 5),
          v.stats.bytes,
        ]);
      }
    }
    return table(
      [
        tr("데이터|Source"),
        tr("채점|Scored"),
        tr("일치|Exact"),
        tr("일치율|Rate"),
        tr("오경보|Extra"),
        tr("누락|Miss"),
        tr("보류|Held"),
        tr("초과|Late"),
        "p95 µs",
        "µJ / " + tr("기록|record"),
        tr("버퍼 (B)|Buffer (B)"),
      ],
      rows,
    );
  }
  async function pack(r) {
    const reference = await U.snapshot(),
      test = await T.save(r.c, r.view);
    const files = {
      "reference.json": reference,
      "retest.json": test,
      "comparison.csv": T.compareFile(U.s, r.s, r.dups),
      "retest-metrics.csv": T.metricsCsv(r.s, r.c),
      "retest-decisions.csv": T.eventsCsv(r.s),
      "duplicates.csv": T.csv([
        ["record_id", "exact_signal_in_reference"],
        ...r.s.list.map((x, i) => [x.id, +r.dups.overlap[i]]),
      ]),
      "settings.json": JSON.stringify(T.spec(r.c), null, 2),
      "README.txt": [
        tr(
          "기준 파일을 열고 별도 기록 검증에서 재시험 프로젝트를 선택하세요.|Open reference.json, then select retest.json under Retest.",
        ),
        tr(
          "계산 설정은 양쪽에 같게 적용했습니다. 지문은 기록 간 독립성을 증명하지 않습니다. 정답과 평가 데이터의 출처를 따로 확인하세요.|Both use the same settings. Fingerprints do not prove independence. Verify source and references separately.",
        ),
        "SETTINGS SHA-256 = " + r.id,
        "IL TOUCH " + T.ENGINE,
      ].join("\n"),
    };
    const hashes = [];
    for (const [name, value] of Object.entries(files))
      hashes.push((await T.sha(value)) + "  " + name);
    files["SHA256SUMS.txt"] = hashes.join("\n") + "\n";
    return T.zip(files);
  }
  function retestPanel() {
    const { c, retest: r } = U,
      panel = $("workspace");
    panel.innerHTML = `<h2>${tr("현재 판독 조건으로 다른 기록 재시험|Retest current settings on a second study")}</h2><p class="blurb">${tr("다른 실험으로 저장한 프로젝트 JSON을 선택하세요. 단위가 같아야 합니다. 현재 A/B 판독기와 영점·허용차·기한·비용은 고정하고 두 번째 입력과 정답만 바꿉니다. 한 검토 안에서는 두 판독기가 같은 신호를 사용해야 합니다.|Select another saved project with matching units. Readers, baseline, tolerance, deadline and cost stay fixed. Each study must share the observation between A and B.")}</p>`;
    if (c.changeSensor) {
      panel.insertAdjacentHTML(
        "beforeend",
        `<p class="callout">${tr("B의 별도 센서 사용을 해제하세요.|Disable the separate sensor for B first.")}</p>`,
      );
      return;
    }
    panel.insertAdjacentHTML(
      "beforeend",
      `<div class="toolbar"><div class="actions"><input type="file" accept=".json" id="challenge" hidden>${btn("compareProject", "다른 프로젝트 선택|Choose project", "black", "folder")}${c.data ? "" : `<label>${tr("새 합성 시드|New synthetic seed")} <input type="number" id="altSeed" min="1" max="2147483647" step="1" value="${((c.source.seed + 1008) % 2147483647) + 1}"></label>${btn("otherSeed", "재시험 실행|Run retest")}`}</div><span class="muted">A　${L(c.a.method)} ${c.a.threshold}　·　B　${L(c.b.method)} ${c.b.threshold} ${U.unit()}</span></div>
 <div id="vResult"></div><p class="sub">${tr("재시험 결과는 조건을 바꾸면 사라집니다. 재시험 ZIP으로 두 프로젝트를 함께 저장하세요. 같은 실험을 잘라 만든 기록은 중복 검사를 통과해도 독립 표본으로 쓸 수 없습니다.|Changing settings clears the comparison. Save both studies with the retest ZIP. Segments from the same trial may be dependent even if exact duplicate checks pass.")}</p>`,
    );
    async function test(config, loadedView) {
      let current = U.s;
      const next = T.transfer(c, config);
      const id = await T.sha(JSON.stringify(T.spec(next)));
      const result = await U.work("study", [next]);
      const dups = await T.overlap(current, result);
      if (U.c !== c || current !== U.s || U.dirty) return;
      const t = result.list[loadedView?.index || 0]?.ta;
      if (
        !t ||
        (loadedView &&
          (loadedView.start < t.start - 1e-7 ||
            loadedView.end > T.end(t) + 1e-7))
      )
        T.fail("view");
      const view = loadedView
        ? { ...loadedView, lang: U.lang }
        : { ...U.view, lang: U.lang };
      U.retest = { c: next, s: result, id, dups, view };
      if (U.tab === "retest") retestPanel();
    }
    bind("compareProject", () => {
      $("challenge").value = "";
      $("challenge").click();
    });
    $("challenge").onchange = async () => {
      try {
        if (!$("challenge").files.length) return;
        const p = await T.restore(
          await U.readFile($("challenge").files[0], true),
        );
        await test(p.config, p.view);
      } catch (e) {
        U.error(e);
      }
    };
    if (!c.data)
      bind("otherSeed", async () => {
        let alt = T.clone(c);
        alt.source.seed = $("altSeed").valueAsNumber;
        alt.notes = "";
        alt.title = "Seed " + alt.source.seed;
        await test(alt);
      });
    if (!r) return;
    const common = r.dups.overlap.filter(Boolean).length,
      sharedSeed = !r.c.data && !c.data && r.c.source.seed === c.source.seed;
    const title = r.c.data
      ? r.c.data.name
      : tr("합성 시드|Synthetic seed") + " " + r.c.source.seed;
    const block = common || sharedSeed || r.s.a.unscored;
    $("vResult").innerHTML =
      `<div class="toolbar"><b>${esc(title)}</b><div class="actions">${btn("testBundle", "재시험 ZIP|Retest ZIP", "border", "down")}${btn("testCSV", "비교표 CSV|Comparison CSV", "border", "down")}${btn("inspectTest", "재시험 결과 열기|Inspect retest", "black", "right")}</div></div>${tag(tr(block ? "독립 평가로 사용 보류|Do not treat as independent" : "정확히 같은 파형 없음|No exact waveform reuse"), block ? "warn" : "ok")}　${tr("기존과 동일한 파형|Matching records")} ${common} / ${r.s.list.length}　·　${tr("재시험 내부 중복|Internal duplicates")} ${r.dups.internal} ${sharedSeed ? "　·　" + tr("같은 시드|Shared seed") : ""}<div class="scroll" style="margin:12px 0">${tableRetest(r)}</div><p class="blurb"><b>${tr("재시험 검토|Retest review")}</b>　${r.s.issues.map(L).join(" · ") || U.verdict(r.s)}　·　${tr("우선 기록|Priority")} ${r.s.worst.rank ? esc(r.s.worst.id) : "—"}</p><p class="muted">${tr("고정 조건|Fixed settings")} SHA-256　${r.id}</p>`;
    bind("testCSV", () =>
      download("comparison.csv", T.compareFile(U.s, r.s, r.dups)),
    );
    bind("testBundle", async () =>
      download("IL-TOUCH-retest.zip", await pack(r), "application/zip"),
    );
    bind("inspectTest", async () => {
      if (!U.unsaved()) return;
      await U.compute(r.c, { view: r.view });
      U.go(r.s.worst.rank ? r.s.worst.index : r.view.index);
    });
  }
  Object.assign(U, { retestPanel });
})(globalThis.TouchUI, globalThis.ILTouch);
