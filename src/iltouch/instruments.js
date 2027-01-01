"use strict";
((U, T) => {
  const { $, q, tr, esc, fmt, tag, btn, modal, bind, table, options } = U;
  const labels = {
    n: "표본 수|Samples",
    first: "첫 표본 µs|First µs",
    last: "마지막 µs|Last µs",
    span: "Δt µs",
    startValue: "시작값|First value",
    endValue: "종료값|Last value",
    change: "변화량|Change",
    min: "최소|Min",
    minAt: "최소 시각 µs|Min µs",
    max: "최대|Max",
    maxAt: "최대 시각 µs|Max µs",
    ptp: "최대−최소|Peak to peak",
    peak: "절댓값 최대 표본|Largest magnitude sample",
    peakAt: "해당 시각 µs|Peak µs",
    mean: "평균|Mean",
    sd: "표준편차 σ|Population SD",
    rms: "실효값 RMS|RMS",
    impulse_Ns: "힘 적분 N·s|Force integral N·s",
    travel_mm: "관측 속도 적분 mm|Integrated velocity mm",
    rmse: "파형 차이 RMS|Difference RMS",
    at: "최대 차이 시각 µs|Time of max difference µs",
    correlation: "상관계수|Correlation",
  };
  function plot(canvas, x, y, lo, hi, unit, divisor = 1) {
    const W = 720,
      H = 264,
      L = 76,
      R = W - 25,
      P = 30,
      Q = 222,
      N = x.length;
    let low = 0,
      high = 0;
    for (let s of [x, y])
      if (s)
        for (let v of s) {
          low = Math.min(low, v);
          high = Math.max(high, v);
        }
    if (low === high) high = 1;
    canvas.width = W * 2;
    canvas.height = H * 2;
    const c = canvas.getContext("2d");
    c.scale(2, 2);
    c.fillStyle = "#20262e";
    c.fillRect(0, 0, W, H);
    c.lineWidth = 1;
    c.font = "15px Consolas,monospace";
    function title(s, x, y, align) {
      c.textAlign = align;
      c.fillStyle = "#c5d0df";
      c.fillText(s, x, y);
    }
    for (let i = 0; i <= 4; i++) {
      let t = L + ((R - L) * i) / 4,
        h = P + ((Q - P) * i) / 4;
      c.beginPath();
      c.strokeStyle = "#3c4653";
      c.moveTo(L, h);
      c.lineTo(R, h);
      c.moveTo(t, P);
      c.lineTo(t, Q);
      c.stroke();
      const a = fmt(high - ((high - low) * i) / 4, 4);
      title(
        a.length > 8 ? (high - ((high - low) * i) / 4).toExponential(1) : a,
        L - 7,
        h + 5,
        "right",
      );
      title(
        fmt((lo + ((hi - lo) * i) / 4) / divisor, 3),
        t,
        Q + 22,
        i === 0 ? "left" : i === 4 ? "right" : "center",
      );
    }
    title(unit, L, 20, "left");
    function stroke(data, color, dash) {
      let step = Math.max(1, Math.floor(N / 1300));
      c.beginPath();
      c.lineWidth = 2;
      c.strokeStyle = color;
      c.setLineDash(dash);
      function point(i) {
        c.lineTo(
          L + ((R - L) * i) / (N - 1),
          Q - ((Q - P) * (data[i] - low)) / (high - low),
        );
      }
      for (let i = 0; i < N; i += step) {
        let min = i,
          max = i;
        for (let k = i + 1; k < Math.min(N, i + step); k++) {
          if (data[k] > data[max]) max = k;
          if (data[k] < data[min]) min = k;
        }
        if (min === max) point(min);
        else {
          point(Math.min(min, max));
          point(Math.max(min, max));
        }
      }
      c.stroke();
    }
    stroke(x, "#ffac66", []);
    if (y) stroke(y, "#5de1cd", [7, 4]);
  }
  function inspect(t, r, start, end) {
    const m = T.measure(t, start, end),
      spec = T.spectrum(t, start, end);
    const compare = r ? T.compareSignals(t, r, start, end) : null;
    const other = compare
      ? T.measure(
          r,
          r.start + compare.first - t.start,
          r.start + compare.last - t.start,
        )
      : null;
    return { m, spec, compare, other };
  }
  function measurement() {
    const { s, c, focus, view } = U;
    const t = focus.ta,
      first = view.start,
      last = view.end;
    const choices = [
      ["none", tr("비교 안 함|None")],
      ...s.list
        .filter((x) => x.index !== focus.index)
        .map((x) => [x.index, U.rowName(x.ta)]),
    ];
    if (c.changeSensor)
      choices.splice(1, 0, [
        "B",
        tr("같은 자극의 B 센서|Sensor B, same input"),
      ]);
    const initial = c.changeSensor
      ? "B"
      : !c.data
        ? ({
            pair: focus.index + 1,
            echo: focus.index - 1,
            twinE: focus.index - 1,
            twinD: focus.index + 1,
          }[t.type] ?? "none")
        : "none";
    const time = (id, label, v) =>
      `<label>${tr(label)} <input type="number" step="any" value="${v}" id="${id}"></label>`;
    modal(
      tr("구간 계측|Window measurements") + " · " + t.id,
      `<div class="toolbar"><div class="actions">${time("mStart", "시작 µs|From µs", first)}${time("mEnd", "끝 µs|To µs", last)}${btn("mGo", "계산|Calculate", "black")}${btn("mAll", "전체|Full")}</div><label>${tr("대조|Compare")}　<select id="mOther" style="max-width:245px">${options(choices, initial)}</select></label></div><div id="meterBody"></div>`,
      btn("done", "닫기|Close") +
        btn("mNote", "메모에 추가|Append to notes") +
        btn("mCSV", "계측 CSV|Metrics CSV", "border", "down") +
        btn("mFFT", "주파수 CSV|Spectrum CSV", "border", "down") +
        btn("mZoom", "구간 열기|Open range", "orange"),
      true,
    );
    let saved = null;
    function invalidate() {
      saved = null;
      for (const id of ["mNote", "mCSV", "mFFT", "mZoom"])
        $(id).disabled = true;
      $("meterBody").innerHTML = "";
    }
    function update() {
      invalidate();
      $("dError").hidden = true;
      try {
        const start = $("mStart").valueAsNumber,
          end = $("mEnd").valueAsNumber,
          id = $("mOther").value;
        if (
          !Number.isFinite(start) ||
          !Number.isFinite(end) ||
          start < t.start - 1e-6 ||
          end > T.end(t) + 1e-6
        )
          T.fail("window");
        const r =
          id === "none" ? null : id === "B" ? focus.tb : s.list[Number(id)].ta;
        const { m, spec, compare, other } = inspect(t, r, start, end);
        const desc = id === "B" ? t.id + " (B)" : r?.id;
        const firstLabel = t.id + (c.changeSensor ? " (A)" : "");
        const caption = r
          ? tr(
              "첫 표본 기준 정렬 · 같은 표본 간격|Aligned at sample zero · equal intervals",
            )
          : tr("선택 기록|Selected record");
        const rows = Object.keys(m)
          .filter((k) => m[k] != null)
          .map((k) => [
            tr(labels[k]),
            fmt(m[k], 6),
            ...(other ? [fmt(other[k], 6)] : []),
          ]);
        const f = spec?.fs > 4000 ? 1000 : 1,
          hz = f === 1000 ? "kHz" : "Hz";
        $("meterBody").innerHTML =
          `<p><b class="swA">● ${esc(firstLabel)}</b>　${r ? `<b class="swB">┄ ${esc(desc)}</b>　` : ""}<small>${caption}</small></p><div class="pair meterGrid"><div><canvas id="overlay"></canvas>${compare ? `<p class="blurb">${tr("공통 표본|Shared samples")} ${compare.n}　·　Δ RMS ${fmt(compare.rmse, 6)} ${t.unit}　·　r ${fmt(compare.correlation, 6)}<br>${tr("가장 큰 차이|Largest difference")}　${fmt(compare.max, 6)} ${t.unit} @ ${fmt(compare.at, 5)} µs</p>` : ""}<h3>${tr("선택 신호의 주파수 성분|Spectrum of selected signal")}</h3>${spec ? `<canvas id="freq"></canvas><p class="blurb">${tr("DC 제외 최대|Largest non-DC bin")} ${fmt(spec.peakHz, 3)} Hz　·　${fmt(spec.maximum, 6)} ${t.unit}</p>${edge(spec)}<p class="sub">${tr("평균 제거 · Hann 창 · 단면 진폭 · 원 구간 간격|Mean removed · Hann · single-sided amplitude · original bin spacing")} ${fmt(spec.spacing, 4)} Hz · FFT ${fmt(spec.size)}. ${tr("짧은 충격의 최대 성분을 고유주파수로 단정하지 마세요.|A transient peak does not establish a natural frequency.")}</p>` : `<p>${tr("주파수 분석은 최소 16표본이 필요합니다.|Spectrum requires 16 samples.")}</p>`}</div><div>${table([t.unit, tr("선택|Input"), ...(r ? [tr("대조|Compare")] : [])], rows)}<p class="sub">${tr("표본 양 끝 포함 · 대조는 공통 구간만 사용합니다. 계측과 FFT는 사후 분석이며 판독기 비용에 포함되지 않습니다.|Endpoints included. Comparison uses the shared portion. Measurements and FFT are offline diagnostics outside the detector budget.")}</p></div></div>`;
        const [a, b] = T.bounds(t, start, end),
          n = compare?.n ?? b - a + 1;
        plot(
          $("overlay"),
          t.values.slice(a, a + n),
          r?.values.slice(a, a + n),
          m.first,
          m.first + (n - 1) * t.dt,
          t.unit + " / µs",
        );
        if (spec)
          plot(
            $("freq"),
            spec.amp,
            null,
            0,
            spec.fs / 2,
            t.unit + " / " + hz,
            f,
          );
        saved = { t, r, desc, m, spec, compare, other, firstLabel };
        for (const id of ["mNote", "mCSV", "mFFT", "mZoom"])
          $(id).disabled = false;
        $("mFFT").disabled = !spec;
      } catch (e) {
        U.error(e);
      }
    }

    for (let k of ["mStart", "mEnd"]) $(k).oninput = invalidate;
    $("mGo").onclick = update;
    $("mOther").onchange = update;
    $("mAll").onclick = () => {
      $("mStart").value = t.start;
      $("mEnd").value = T.end(t);
      update();
    };
    bind("mCSV", () => {
      const { m, other, compare, desc, firstLabel } = saved;
      const rows = [["record", "unit", "metric", "value"]];
      for (let [name, obj] of [
        [firstLabel, m],
        [desc, other],
        ["difference", compare],
      ])
        if (obj)
          for (let [key, v] of Object.entries(obj))
            rows.push([
              name,
              key === "n" || key === "correlation"
                ? ""
                : key === "travel_mm"
                  ? "mm"
                  : key === "impulse_Ns"
                    ? "N s"
                    : key.endsWith("At") ||
                        ["first", "last", "span", "at"].includes(key)
                      ? "us"
                      : t.unit,
              key,
              v,
            ]);
      U.download("window.csv", T.csv(rows));
    });
    function edge(s) { return s && (s.peakHz <= 2*s.spacing || s.peakHz >= s.fs/2-2*s.spacing) ? tr("경계 주의 · Hann 창의 옆 칸이 더 클 수 있습니다. 표시값은 최대 빈입니다. 표본율을 바꿔 확인하세요.|Edge bin. Hann weighting may favor a neighbor. Recheck at another sampling rate.") + " Nyquist " + fmt(s.fs/2,4) + " Hz" : ""; }
    bind("mFFT", () => {
      const { spec } = saved;
      const lines = ["frequency_hz,amplitude,unit"];
      for (let i = 0; i < spec.amp.length; i++)
        lines.push([i * spec.step, spec.amp[i], t.unit].join(","));
      U.download("spectrum.csv", lines.join("\r\n") + "\r\n");
    });
    bind("mZoom", () => {
      const { m } = saved;
      U.close();
      U.locate((m.first + m.last) / 2, m.span);
    });
    bind("mNote", () => {
      const { m, spec, firstLabel, desc, compare } = saved;
      const line = `${firstLabel}　[${fmt(m.first, 5)}–${fmt(m.last, 5)} µs, N=${m.n}]　Δpp ${fmt(m.ptp, 6)} ${t.unit} · RMS ${fmt(m.rms, 6)} ${t.unit} · peak ${fmt(m.peak, 6)} @ ${fmt(m.peakAt, 6)} µs${spec?.peakHz ? " · FFT " + fmt(spec.peakHz, 4) + " Hz " + edge(spec) : ""}${compare ? " / " + desc + " · Δ RMS " + fmt(compare.rmse, 6) + " " + t.unit + " (N=" + compare.n + ")" : ""}`;
      const updated = c.notes ? c.notes + "\n" + line : line;
      if (updated.length > 2000) T.fail("size", "2,000");
      c.notes = updated;
      U.changed = true;
      U.close();
      if (U.tab === "note") U.bench();
      U.toast(
        tr("검토 메모에 계측값을 추가했습니다.|Measurement added to notes."),
      );
    });
    update();
  }
  Object.assign(U, { measurement, inspect });
})(globalThis.TouchUI, globalThis.ILTouch);
