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
    btn,
    modal,
    table,
    options,
    bind,
    download,
  } = U;
  const credit =
    "R. Khalifeh, M. Yaacoub, C. Gianoglio, M. Valle & Y. Abbass · IntelliMan, https://doi.org/10.5281/zenodo.23949914 (2026) · CC BY 4.0 · IEEE Sensors Letters https://doi.org/10.1109/LSENS.2026.3714000";
  const terms = "https://creativecommons.org/licenses/by/4.0/";
  const explanation =
    "제공된 구간의 가운데 40표본을 사용하고 중복·불완전 번호를 제외했습니다. 번호 1–50, 51–100, 101–153 순서로 나눴습니다. 사전 구분된 구간의 유형 시험입니다. 실시간 검출 지연과 새 장비의 성능은 미확인입니다.|Uses 40 center samples from preselected segments. Duplicate or incomplete groups excluded. Three blocks by ID at 1–50, 51–100 and 101–153. This assesses segment type only. Online timing and transfer to new hardware are unverified.";
  let state = null;
  const method = (i) =>
    tr(
      [
        "실효값 중심|RMS center",
        "파형 중심|Shape center",
        "선형 판별|Linear discriminant",
      ][i],
    );
  const wsHeader = "window_id,group_id,split,label,t_us,sensor_1,sensor_2";
  function demo() {
    const head = wsHeader,
      rows = [head],
      r = T.random(3381);
    for (let j = 0; j < 10; j++)
      for (let k = 0; k < 3; k++)
        for (let i = 0; i < 40; i++) {
          const phi = ((2 * Math.PI * i) / 40) * (2 + 5 * k);
          const amp = 0.9 + 0.09 * j;
          rows.push(
            [
              "w" + (j * 3 + k),
              "set" + j,
              j < 6 ? "train" : "test",
              ["contact", "slip", "release"][k],
              i * 500,
              (amp * Math.sin(phi) + 0.2 * r.normal()).toFixed(6),
              (Math.cos(phi) * amp + 0.18 * r.normal()).toFixed(6),
            ].join(","),
          );
        }
    return rows.join("\n") + "\n";
  }
  function help() {
    return `<details id="wTutorial"><summary>${tr("입력 양식과 분류 기준|Format and decision rules")}</summary><div class="pair"><div><p class="blurb">${tr("학습은 train, 평가는 test로 씁니다. 평가의 label 열만 비워둘 수 있습니다. 그룹은 한쪽에만 배정하세요. 교차검증은 train/test 대신 모든 구간에 fold1, fold2 등 2~10개 묶음을 부여합니다. 각 묶음을 한 번씩 평가하고 나머지로 학습합니다. 최소 2종류, 종류당 최소 2개 학습 구간이 필요합니다. 저장한 모형은 test 행만 있는 CSV와 사용합니다.|Use train and test in split. Labels are optional only for test. Assign groups to one side only. For cross-validation use 2–10 named blocks, fold1, fold2, etc. instead of train/test. Each is tested once after fitting on the others. Use two or more classes, each with at least two training windows. A saved model takes a test-only CSV.")}</p>
 <pre>${wsHeader}
w1,g1,train,contact,0,0.008,0.012
w1,g1,train,contact,500,0.005,0.015
…
w9,g5,test,,0,0.013,0.008
…</pre><p class="sub">${tr("1~16채널 · 8~4,096표본 · 최대 5,000구간 · 50만 행 · 200만 값 · 32 MiB. 같은 채널 순서와 표본 간격, 동일 길이, 동일한 교정 및 단위를 사용하세요.|1–16 channels · 8–4,096 samples · up to 5,000 windows, 500k rows, 2M values and 32 MiB. Use equal channel order, interval, length, calibration and units.")}</p></div>
 <div><p class="blurb">${tr("구간마다 채널 평균을 제거합니다. 실효값 방식은 전체 log RMS 한 개를 사용합니다. 파형 중심과 선형 판별은 채널별 log RMS, 차분 비율, 파고율과 1·3표본 지연의 자기상관을 봅니다. 평균과 표준편차는 학습 자료에서만 구합니다. 선형 판별은 공분산에 0.25 수축을 적용합니다.|Remove the mean per channel and window. RMS center uses one log RMS feature. The other two methods use per-channel log RMS, normalized difference, crest factor, and autocorrelation at lags 1 and 3. Standardization uses training data only. Linear discriminant uses 0.25 shrinkage.")}</p>
 <p class="blurb">${tr("종류별 재현율의 평균은 평가에 모든 종류가 있어야 계산합니다. 점수 차이는 같은 모형 안에서 1위와 2위의 차이입니다. 단위나 모형이 달라지면 직접 비교하지 마세요. 확률은 계산하지 않습니다.|Mean recall requires every class in the labelled test set. The gap is the top score minus the runner-up within one model. Gaps are not probabilities or comparable between models.")}</p>
 <p class="sub">${tr("구간 분류 결과는 본 화면에서 따로 내보냅니다. 기본 프로젝트에는 포함되지 않습니다.|Export window results here. The main project is separate.")}</p></div></div></details>`;
  }
  function form() {
    const example = Boolean($("windowData")?.textContent.trim());
    return `<div id="wMain"><div class="toolbar"><div><div class="over">MULTICHANNEL　/　${T.ENGINE}</div><h2>${tr("같은 길이의 촉각 구간을 세 방식으로 비교합니다|Compare three readouts on equal-length tactile windows")}</h2></div><div class="actions">${example ? btn("wExample", "실측 교차검증|Measured cross-validation", "orange") + btn("wHoldout", "실측 3번 묶음|Measured block 3") : ""}${btn("wTemplate", "연습 CSV|Practice CSV", "border", "down")}</div></div>
 <div class="wInputs"><label>${tr("구간 CSV|Window CSV")}<input type="file" id="wInput" accept=".csv"></label><label>${tr("기존 모형 JSON (선택)|Saved model JSON (optional)")}<input type="file" id="wModel" accept=".json"></label>${btn("wRun", "파일 분석|Analyze files", "black", "arrow")}</div>
 ${help()}
 <p class="sub">${tr("원시험 하나는 한 분할에만 두세요. t_us 다음에 trial_id를 넣거나 group_id로 시험을 구분하세요. 1.0 모형은 원본으로 다시 학습하세요.|Keep each trial in one split. Add trial_id after t_us or use group_id as trial. Refit 1.0 models from source.")}</p><div id="wResult"></div>
 <div class="sub sourceNote">${state?.example ? esc(credit) + " · " + terms + "<br>" + tr(explanation) : ""}</div></div>`;
  }
  function clear() {
    state = null;
    open();
  }
  function open() {
    const actions =
      btn("done", "닫기|Close") +
      (state
        ? btn("wClear", "메모리 비우기|Clear data") +
          (state.r.folds
            ? ""
            : btn("wModelSave", "모형 저장|Save model", "border", "down")) +
          btn("wDownload", "분석 ZIP|Export ZIP", "black", "down")
        : "");
    modal(tr("구간 분류|Window classification"), form(), actions, true);
    $("dialog").classList.add("windowDialog");
    if (state) {
      show();
      bind("wClear", clear);
      if ($("wModelSave"))
        bind("wModelSave", async () =>
          download(
            "window-model.json",
            await T.manifest(state.r.p),
            "application/json",
          ),
        );
      bind("wDownload", deliver);
    } else $("wTutorial").open = !$("windowData")?.textContent.trim();
    for (const id of ["wInput", "wModel"])
      $(id).onchange = () => {
        const pending = !!(
          $("wInput").files.length || $("wModel").files.length
        );
        $("dError").hidden = !pending || !state;
        $("dError").textContent = tr(
          "새 파일을 분석하기 전입니다. 화면에 이전 결과가 남아 있습니다.|New input selected. Results still refer to the previous files.",
        );
        for (const k of ["wModelSave", "wDownload"])
          if ($(k)) $(k).disabled = pending;
      };
    for (const id of ["wExample", "wHoldout"])
      if ($(id))
        bind(id, async () => {
          const src = $("windowData").textContent.trim();
          const bytes = Uint8Array.from(atob(src), (x) => x.charCodeAt(0));
          const text = await new Response(
            new Blob([bytes])
              .stream()
              .pipeThrough(new DecompressionStream("gzip")),
          ).text();
          const source =
            id === "wExample"
              ? text.replace(
                  /,g(\d+),(?:train|test),/g,
                  (_, k) =>
                    ",g" +
                    k +
                    ",fold" +
                    (+k <= 50 ? "1" : +k <= 100 ? "2" : "3") +
                    ",",
                )
              : text;
          await run(source, "", "IntelliMan", true);
        });
    bind("wTemplate", () => download("window-training.csv", demo()));
    bind("wRun", async () => {
      const file = $("wInput").files[0],
        second = $("wModel").files[0];
      const input = await U.readFile(file);
      let weights = second ? await U.readFile(second) : "";
      if (second && !weights.trim()) T.fail("empty");
      await run(input, weights, file.name, false);
    });
  }
  async function run(text, model, name, example) {
    $("dError").hidden = true;
    const hash = await T.sha(text);
    let r;
    try {
      r = await U.work("windows", [text, model]);
    } catch (e) {
      if (!$("dialog").open) open();
      throw e;
    }
    state = {
      r,
      text,
      model,
      hash,
      name,
      example,
      index: 0,
      which: 0,
      from: -1,
      to: -1,
      fold: -1,
    };
    open();
  }
  function current() {
    return state.fold === -1 ? state.r : state.r.folds[state.fold];
  }
  function audit(r, paper = false) {
    const skipped = r.test.filter(v => v.exclusion);
    const counts = r.summaries.map((s,i) => {
      return s.matrix.map((row,j) => {
        const hit = row[j], miss = row.reduce((a,b) => a+b,0)-hit;
        const extra = s.matrix.reduce((a,b) => a+b[j],0)-hit;
        return [method(i),esc(r.p.labels[j]),hit,miss,extra];
      });
    }).flat();
    return '<div class="callout"><b>'+tr("학습 파형과 유사해 채점 제외|Unscored training matches")+' '+skipped.length+' / '+r.test.length+'</b> · '+
      tr("평균 제거 후 동일·반올림 후보. 원본 독립성은 별도 확인하세요. 미채점 행도 파형과 review.csv에 남습니다.|Centered or rounded candidate. Check trial independence separately. Unscored traces remain in review.csv.")+
      (skipped.length ? '<br>'+skipped.slice(0,6).map(v => esc(v.id)+' · '+v.exclusion).join(', ') : '')+'</div>'+
      (!paper && r.summaries[0].total ? '<div class="scroll">'+table([tr("판독기|Method"),tr("정답 종류|Class"),tr("검출|Hits"),tr("누락|Miss"),tr("오탐|False positives")],counts)+'</div>' : "");
  }
  function show() {
    const { name, example, hash } = state,
      { folds } = state.r,
      { p, test, summaries: ss, duplicates } = current();
    const scored = ss[0].total;
    const choices = ss
      .map(
        (a, i) =>
          `<button class="wChoice" data-method="${i}"><span>${method(i)}</span><strong>${pct(a.balanced, 2)}</strong><small>${tr("평균 재현율|Mean recall")}　·　${scored ? a.correct + " / " + scored : tr("미채점|Unscored")}</small></button>`,
      )
      .join("");
    $("wResult").innerHTML =
      `<div class="toolbar"><div class="actions">${tag(example ? tr("공개 실측|Measured") : tr("파일 입력|CSV input"), example ? "ok" : "")}<b>${esc(name)}</b></div><span class="muted">${p.names.length} ${tr("채널|channels")} × ${p.n} · Δt ${fmt(p.dt, 6)} µs　·　${p.seen ? tr("학습|Train") + " " + p.seen.length : tr("교차검증|Cross-validation") + " × " + folds.length}　${tr("평가|Test")} ${test.length}　${tr("채점|Scored")} ${scored}</span></div>
 ${folds ? `<div id="wBlocks"><b>${tr("평가 묶음|Test block")}</b>${[tr("전체|Pooled"), ...folds.map((x) => x.role)].map((v, k) => `<button class="border ${state.fold === k - 1 ? "chosen" : ""}" data-fold="${k - 1}">${esc(v)}</button>`).join("")}<span class="muted">${tr("모든 구간은 평가에 한 번씩만 사용합니다.|Each window is tested exactly once.")}</span></div>` : example ? `<p class="callout">${tr("101–153번만 평가했습니다. 다른 묶음의 성능도 실측 교차검증으로 확인하세요.|Only IDs 101–153 were tested. Check other blocks with measured cross-validation.")}</p>` : ""}
 <div class="wChoices">${choices}</div>
 ${duplicates ? `<p class="callout">${tr("같은 분할 안에 중복 신호가 있습니다.|Repeated signals within a split.")} ${duplicates}</p>` : ""}
 ${audit(current())}<div id="wView"></div><span class="sub hash">SHA-256　${hash}</span>`;
    for (let e of q("[data-fold]"))
      e.onclick = () => {
        state.fold = +e.dataset.fold;
        state.index = 0;
        state.from = state.to = -1;
        show();
      };
    for (let e of q("[data-method]"))
      e.onclick = () => {
        state.which = +e.dataset.method;
        state.from = state.to = -1;
        view();
      };
    view();
  }
  function confusion(i) {
    const { p, summaries: ss } = current(),
      a = ss[i];
    if (!a.total)
      return `<p>${tr("채점 가능 구간이 없습니다. 구간별 예측만 제공합니다.|No scoreable windows. Predictions only.")}</p>`;
    const body = p.labels.map((v, j) => [
      esc(v),
      ...a.matrix[j].map(
        (n, k) =>
          `<button class="wCell ${j === k ? "ok" : n ? "bad" : ""}" data-j="${j}" data-k="${k}" aria-label="${esc(v)} → ${esc(p.labels[k])}　${n}" aria-pressed="${j === state.from && k === state.to}" ${!n ? "disabled" : ""}>${n}</button>`,
      ),
      pct(a.recall[j], 1),
    ]);
    return `<div class="scroll">${table([tr("실제 ↓ 예측 →|True ↓ predicted →"), ...p.labels.map(esc), tr("재현율|Recall")], body)}</div>`;
  }
  function view() {
    const { which: w, from, to } = state,
      { p, summaries: ss, test } = current(),
      m = ss[w];
    for (const e of q("[data-method]"))
      e.classList.toggle("active", +e.dataset.method === w);
    const allowed = test
      .map((v, i) => i)
      .filter(
        (i) =>
          from === -1 ||
          (!test[i].exclusion && test[i].label === p.labels[from] &&
            m.predictions[i].answer === p.labels[to]),
      );
    if (!allowed.includes(state.index)) state.index = allowed[0];
    const counts = tr("전체 일치율|Accuracy") + " " + pct(m.rate, 2);
    $("wView").innerHTML =
      `<div class="wPair"><div><div class="line"><h3>${tr("혼동행렬|Confusion matrix")}</h3><b>${counts}</b></div>${confusion(w)}<p class="sub">${tr("숫자를 누르면 해당 파형만 표시됩니다. 차이는 1위와 2위의 점수 차이며 확률이 아닙니다.|Select a count to filter the traces. Gap is a score difference, not a probability.")}</p>${btn("wRelease", "필터 해제|Clear filter")}</div>
 <div><div class="toolbar"><b>${allowed.length} ${tr("구간|windows")}</b><select id="wTrace" aria-label="Window">${options(
   allowed.map((i) => [
     i,
     test[i].id + " · " + test[i].trial + " @ " + test[i].start + " µs " + test[i].exclusion +
       " · " +
       test[i].group +
       (test[i].role.startsWith("fold") ? " · " + test[i].role : ""),
   ]),
   state.index,
 )}</select></div><canvas id="wChart" tabindex="0" role="img" aria-label="${tr("선택한 구간의 채널별 신호|Signals by channel")}"></canvas><p id="wDetails"></p><div id="wRaw" class="sub"></div></div></div>`;
    for (const e of q("[data-j]"))
      e.onclick = () => {
        state.from = +e.dataset.j;
        state.to = +e.dataset.k;
        view();
      };
    $("wRelease").onclick = () => {
      state.from = state.to = -1;
      view();
    };
    $("wTrace").onchange = (e) => {
      state.index = +e.target.value;
      draw();
    };
    draw();
  }

  function draw() {
    const { which, index } = state,
      { test, summaries, p } = current();
    const row = test[index],
      x = summaries[which].predictions[index],
      a = row.channels;
    const K = a.length,
      canvas = $("wChart"),
      W = 800,
      H = Math.max(260, 42 * K + 60),
      L = 110,
      R = W - 24;
    canvas.width = W * 2;
    canvas.height = H * 2;
    const ctx = canvas.getContext("2d");
    ctx.scale(2, 2);
    ctx.fillStyle = "#20262e";
    ctx.fillRect(0, 0, W, H);
    const span = (H - 56) / K,
      n = p.n;
    const means = a.map((x) => x.reduce((s, v) => s + v / n, 0));
    let max = 1e-15;
    for (let k = 0; k < K; k++)
      for (let v of a[k]) max = Math.max(max, Math.abs(v - means[k]));
    ctx.font = "16px Consolas,monospace";
    for (let k = 0; k < K; k++) {
      const y = 23 + (k + 0.5) * span;
      ctx.strokeStyle = "#414c58";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(L, y);
      ctx.lineTo(R, y);
      ctx.stroke();
      ctx.fillStyle = "#d9e2ef";
      ctx.fillText(p.names[k].slice(0, 11), 13, y + 5, 88);
      ctx.strokeStyle = k % 2 ? "#6de5d5" : "#ff9851";
      ctx.lineWidth = 1.9;
      ctx.beginPath();
      for (let i = 0; i < n; i++)
        ctx.lineTo(
          L + ((R - L) * i) / (n - 1),
          y - ((a[k][i] - means[k]) * span * 0.46) / max,
        );
      ctx.stroke();
    }
    ctx.fillStyle = "#d7e0ee";
    ctx.fillText(fmt(row.start, 6), L, H - 10);
    ctx.textAlign = "right";
    ctx.fillText(fmt(row.start + (n - 1) * p.dt, 5) + " µs", R, H - 10);
    ctx.fillText(
      "±" + fmt(max, 6) + " · " + tr("채널 평균 제거|channel means removed"),
      R,
      18,
    );
    const raw = $("wRaw");
    raw.textContent = tr(
      "신호를 누르거나 방향키로 이동하면 원래 측정값을 읽습니다.|Select a signal or use arrow keys to read raw values.",
    );
    let col = 0,
      ch = 0;
    const initial = ctx.getImageData(0, 0, canvas.width, canvas.height);
    const read = () => {
      col = Math.min(n - 1, Math.max(0, col));
      ch = Math.min(K - 1, Math.max(0, ch));
      ctx.putImageData(initial, 0, 0);
      const x = L + ((R - L) * col) / (n - 1),
        y = 23 + (ch + 0.5) * span;
      ctx.fillStyle = "#ffffff15";
      ctx.fillRect(0, y - span / 2, W, span);
      ctx.strokeStyle = "#ffffff9e";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(x, 20);
      ctx.lineTo(x, H - 25);
      ctx.stroke();
      ctx.fillStyle = "#fff";
      ctx.beginPath();
      ctx.arc(
        x,
        y - ((a[ch][col] - means[ch]) * span * 0.46) / max,
        4.2,
        0,
        Math.PI * 2,
      );
      ctx.fill();
      raw.textContent =
        p.names[ch] +
        "　" +
        fmt(row.start + col * p.dt, 6) +
        " µs　·　" +
        tr("원래 값|Raw") +
        " " +
        String(a[ch][col]);
    };
    canvas.onpointerdown = (e) => {
      const box = canvas.getBoundingClientRect();
      col = Math.round(
        ((((e.clientX - box.left) * W) / box.width - L) / (R - L)) * (n - 1),
      );
      ch = Math.floor((((e.clientY - box.top) * H) / box.height - 23) / span);
      canvas.focus({ preventScroll: true });
      read();
    };
    canvas.onkeydown = (e) => {
      if (
        ![
          "ArrowRight",
          "ArrowLeft",
          "ArrowUp",
          "ArrowDown",
          "Home",
          "End",
        ].includes(e.key)
      )
        return;
      e.preventDefault();
      if (e.key === "Home") col = 0;
      if (e.key === "End") col = n - 1;
      col += Number(e.key === "ArrowRight") - Number(e.key === "ArrowLeft");
      ch += Number(e.key === "ArrowDown") - Number(e.key === "ArrowUp");
      read();
    };
    $("wDetails").innerHTML =
      `<span>${tr("정답|True")}　<b>${esc(row.label || "—")}</b></span>　<span>${tr("예측|Predicted")}　${tag(x.answer, !row.label ? "" : row.label === x.answer ? "ok" : "bad")}</span>　<span>Δ ${fmt(x.gap, 5)}</span>`;
  }

  function license(example) {
    if (!example) return tr("파일 입력 · 출처·단위·이용 권한·원시험 독립성 미확인|File input. Verify provenance, units, usage rights and trial independence.");
    const title = tr(
      "동봉 실측 예제에 한해 적용|Applies only to the supplied measurement example",
    );
    return [
      title,
      credit,
      terms,
      tr(explanation),
      tr(
        "저자와 기관이 이 제품을 보증하지 않습니다.|No endorsement by the authors or institutions.",
      ),
      example
        ? ""
        : tr(
            "이 분석에 별도로 넣은 파일의 사용 권한은 따로 확인하세요.|Check permissions for any separately supplied data.",
          ),
    ]
      .filter(Boolean)
      .join("\n");
  }
  function paper({ r, name, hash, example }) {
    const { p, folds, test, summaries } = r;
    const items = folds ? [r, ...folds] : [r];
    const header = [
      tr("평가|Test"),
      tr("학습 수|Train"),
      tr("채점 수|Scored"),
      ...[0, 1, 2].map(method),
    ];
    const stat = table(
      header,
      items.map((a) => [
        a.role || tr(folds ? "전체|Pooled" : "평가|Test"),
        a.p.seen?.length ?? "—",
        a.summaries[0].total,
        ...a.summaries.map((b) => pct(b.balanced, 2)),
      ]),
    );
    const matrices = summaries
      .map(
        (
          a,
          i,
        ) => `<section><h2>0${i + 1}　${method(i)}　 <span>${tr("전체 일치율|Accuracy")}　${pct(a.rate, 2)}　·　${a.correct} / ${a.total}</span></h2>
 ${
   a.total
     ? table(
         [
           tr("정답 ↓ 예측 →|True ↓ predicted →"),
           ...p.labels.map(esc),
           tr("재현율|Recall"), tr("누락|Miss"), tr("오탐|False positives"),
         ],
         p.labels.map((k, j) => [
           esc(k),
           ...a.matrix[j].map(
             (v, z) =>
               `<b class="${j === z ? "match" : v ? "loss" : ""}">${v}</b>`,
           ),
           pct(a.recall[j], 2), a.matrix[j].reduce((x,y)=>x+y,0)-a.matrix[j][j], a.matrix.reduce((x,y)=>x+y[j],0)-a.matrix[j][j],
         ]),
       )
     : tr(
         "채점 가능 구간 없음. predictions.csv에 미채점 추정값이 있습니다.|No scoreable windows. See predictions.csv for unscored predictions.",
       )
 }</section>`,
      )
      .join("");
    return `<!doctype html><html lang="${U.lang}"><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none'"><meta name="viewport" content="width=device-width,initial-scale=1"><title>IL TOUCH · ${tr("구간 분류|Classification")}</title>
 <style>*{box-sizing:border-box}body{font:14px/1.55 "Segoe UI","Malgun Gothic",sans-serif;max-width:1050px;margin:3vw auto;padding:0 2.5vw;color:#20252d;overflow-wrap:anywhere}h1{font-size:28px;line-height:1.25;margin:12px 0}h2{font-size:17px;margin:20px 0 7px}span,small{font-size:12px;color:#525e6b}header{border-bottom:3px solid #212832;padding:9px 0;display:flex;justify-content:space-between;font:bold 13px monospace;letter-spacing:.12em}header b{border-left:6px solid #ff702e;padding-left:10px}table{border-collapse:collapse;width:100%;text-align:right;font-variant-numeric:tabular-nums}th,td{padding:5px 7px;border-bottom:1px solid #dce1e3}th{background:#f3f4f6;font-size:90%}th:first-child,td:first-child{text-align:left}section,footer{break-inside:avoid}b.match{color:#006550}b.loss{color:#ae340a}footer{white-space:pre-line;color:#5b6671;margin-top:18px;border-top:1px solid #ced7df;padding-top:10px;font-size:11px}p{margin:8px 0}code{font-size:11px}@page{size:A4 ${p.labels.length > 7 ? "landscape" : "portrait"};margin:13mm}@media print{body{font-size:10.5px;padding:0;margin:0}h1{font-size:21px}h2{font-size:13px;margin:12px 0 5px}th,td{padding:2px 4px}span,small,footer,code{font-size:9px}*{print-color-adjust:exact}}</style>
 <header><b>IL TOUCH　 /　 ${T.ENGINE}</b>WINDOW ANALYSIS</header>
 <h1>${esc(name)}</h1><div>${p.names.length} ${tr("채널|channels")} × ${p.n}　·　Δt ${fmt(p.dt, 6)} µs　·　${test.length} ${tr("평가 구간|test windows")}　·　${esc(p.names.join(" · "))}</div>
 <code>SHA-256　${hash}</code>
 <h2>${tr("종류별 재현율의 평균|Mean recall across classes")}</h2>${stat}${audit(r,true)}
 <p>${tr("평가에 없는 종류가 있으면 평균을 비웁니다. 한 구간은 한 번만 채점합니다. 이미 잘라낸 신호의 유형을 비교합니다. 실시간 검출 성능과 장비의 안전 여부를 판단할 수 없습니다.|Mean recall needs every class. Each window is scored at most once. This evaluates preselected signal windows only. It does not measure online detection or machine safety.")}</p>
 ${r.duplicates ? `<p>${tr("같은 분할 안의 중복 파형 수|Repeated signals within splits")}　${r.duplicates}</p>` : ""}
 ${matrices}
 <footer>${tr("원본 구간과 예측을 window_id로 연결하세요. 점수 차이는 확률이 아닙니다. CSV와 이 문서에는 입력 자료가 포함되므로 공유 범위를 확인하세요.|Join predictions to windows by window_id. Score gaps are not probabilities. Check sharing permissions for input data and reports.")}
 ${esc(license(example))}</footer></html>`;
  }
  async function deliver() {
    const saved = state;
    const { r, text, model, hash, example } = saved;
    const files = { "windows.csv": text, "report.html": paper(saved) };
    const { predictions, confusion } = T.windowOutput(r);
    const review = [["window_id","trial_id","group_id","split","start_us","end_us","method","truth","prediction","status","missed_class","false_positive_class","gap","reviewer_note"]];
    r.test.forEach((v,j) => r.summaries.forEach((s,i) => {
      const h = s.predictions[j], wrong = !v.exclusion && v.label && v.label !== h.answer;
      review.push([v.id,v.trial,v.group,v.role,v.start,v.start+(r.p.n-1)*v.dt,["rms","shape","lda"][i],v.label,h.answer,
        v.exclusion || (!v.label ? "unlabelled" : wrong ? "error" : "hit"),wrong ? v.label : "",wrong ? h.answer : "",h.gap,""]);
    }));
    files["review.csv"] = T.csv(review);
    files["predictions.csv"] = predictions;
    files["confusion.csv"] = confusion;
    if (r.folds) {
      for (const fold of r.folds) {
        const k = fold.role;
        files[k + "-confusion.csv"] = T.windowOutput(fold).confusion;
        files[k + "-model.json"] = await T.manifest(fold.p);
        const rows = [[...wsHeader.split(",").slice(0, 5), "trial_id", ...fold.p.names]];
        for (const v of fold.test)
          for (let j = 0; j < fold.p.n; j++)
            rows.push([
              v.id,
              v.group,
              "test",
              v.label,
              v.start + j * v.dt, v.trial,
              ...v.channels.map((c) => c[j]),
            ]);
        files[k + "-test.csv"] = T.csv(rows);
      }
    } else {
      files["model.json"] = await T.manifest(r.p);
      files["test.csv"] =
        text
          .replace(/^\uFEFF/, "")
          .trimEnd()
          .split(/\r\n|\r|\n/)
          .filter((line, i) => !i || T.cells(line, i + 1)[2] === "test")
          .join("\n") + "\n";
    }
    files["README.txt"] = [
      "IL TOUCH " + T.ENGINE,
      "INPUT SHA-256 " + hash,
      tr(
        "report.html은 브라우저에서 열고 인쇄하세요. windows.csv에 입력 전체가 들어 있습니다. 공유 권한을 확인하세요.|Open and print report.html in a browser. windows.csv contains the input. Verify rights before sharing.",
      ),
      r.folds
        ? tr(
            "구간 분류에서 windows.csv를 열면 전체 교차검증을 재현합니다. 한 묶음은 같은 번호의 foldN-test.csv와 foldN-model.json을 함께 여세요. 그 묶음의 시각은 첫 표본 0으로 통일했습니다.|Open windows.csv under Classify windows to reproduce cross-validation or load a matching foldN-test.csv and foldN-model.json to repeat one fold. Fold test timestamps start at zero.",
          )
        : tr(
            "구간 분류에서 test.csv와 model.json을 함께 고르면 고정 모형으로 결과를 재현합니다. 새 기록은 학습과 다른 그룹 ID를 사용하세요.|Use test.csv and model.json together in Classify windows. New trials need group IDs different from training.",
          ),
      model
        ? tr("기존 모형을 사용했습니다.|An existing model was used.")
        : tr(
            "windows.csv만 열면 다시 학습합니다.|Open windows.csv alone to refit.",
          ),
      tr(
        "구간별 세 가지 판정과 혼동행렬을 제공합니다. 가장 높은 점수와 두 번째 점수의 차이는 확률이 아닙니다. 입력 구간의 길이, 간격, 채널, 교정 상태를 확인하세요.|Per-method predictions and confusion tables. The top score gap is not a probability. Check input length, interval, channel order and calibration.",
      ),
      license(example),
    ].join("\n");
    const hashes = [];
    for (const [k, v] of Object.entries(files))
      hashes.push((await T.sha(v)) + "  " + k);
    files["SHA256SUMS.txt"] = hashes.join("\n") + "\n";
    download(
      "IL-TOUCH-windows-" + hash.slice(0, 10) + ".zip",
      T.zip(files),
      "application/zip",
    );
  }
  Object.assign(U, { windowOpen: open, windowDemo: demo });
})(globalThis.TouchUI, globalThis.ILTouch);
