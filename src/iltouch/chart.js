"use strict";
((U, T) => {
  const { $, q, tr, esc, fmt, L, kind, svg } = U;
  const C = $("chart"),
    A = "#ff975b",
    B = "#58dcca",
    white = "#f4f8ff",
    blue = "#9bb0cd",
    gray = "#b4c0cf";
  const clamp = (x, lo, hi) => Math.max(lo, Math.min(hi, x));
  const factor = () => (U.c.mode === "slip" ? 1000 : 1);
  const tunit = () => (factor() === 1 ? "µs" : "ms");
  const stamp = (x, d = 3) => fmt(x / factor(), d) + " " + tunit();
  const indexAt = (t, x) =>
    clamp(Math.round((x - t.start) / t.dt), 0, t.values.length - 1);
  function defaultView(row) {
    const t = row.ta,
      lo = t.start,
      hi = T.end(t);
    let start = lo,
      end = hi,
      cursor = t.start + Math.round(t.values.length / 3) * t.dt;
    if (!U.c.data) {
      if (U.c.mode === "impact") {
        let e =
          t.labels.find((e) => e.kind === "echo") || t.labels[1] || t.labels[0];
        start = 20;
        end = Math.min(hi, Math.max(245, (t.labels.at(-1)?.at ?? 210) + 60));
        cursor = (e?.at ?? 60) + 9;
      } else {
        start = Math.max(lo, (U.c.slip.delay - 55) * 1000);
        end = Math.min(hi, (U.c.slip.delay + 140) * 1000);
        cursor = (U.c.slip.delay + 5) * 1000;
      }
    } else cursor = (row.a.hits[0] || row.b.hits[0])?.at ?? cursor;
    return {
      start,
      end,
      cursor: clamp(cursor, start, end),
      index: row.index,
      lang: U.lang,
    };
  }
  function geometry(w, h) {
    const left = w < 480 ? 46 : 56,
      right = w - 16,
      top = 38,
      cut = Math.round(h * 0.5) - 8,
      base = h - 48;
    return { left, right, top, cut, base, bot: cut + 37, w, h };
  }
  function lines(data, lo, hi, pixels, fn) {
    // Order-preserving min/max decimation keeps isolated peaks visible.
    const stride = Math.max(1, Math.floor((hi - lo) / pixels));
    for (let i = lo; i <= hi; i += stride) {
      if (stride < 3) {
        fn(i);
        if (stride === 2 && i + 1 <= hi) fn(i + 1);
        continue;
      }
      let min = i,
        max = i;
      for (let j = i + 1; j < i + stride && j <= hi; j++) {
        if (data[j] < data[min]) min = j;
        if (data[j] > data[max]) max = j;
      }
      fn(i);
      fn(Math.min(min, max));
      fn(Math.max(min, max));
      fn(Math.min(hi, i + stride - 1));
    }
  }
  function tick(delta) {
    const ten = Math.pow(10, Math.floor(Math.log10(delta)));
    return ([1, 2, 2.5, 5, 10].find((n) => n * ten >= delta) || 10) * ten;
  }
  function plot(canvas, row, view, width, height, dpr = 1, print = false) {
    const { ta: t, tb, a, b } = row,
      { start: lo, end: hi, cursor } = view;
    const {
        left: l,
        right: r,
        top: p,
        cut: m,
        base: z,
        bot: g,
      } = geometry(width, height),
      W = r - l;
    if (W < 50 || z - g < 10) return;
    const ctx = canvas.getContext("2d");
    if (
      canvas.width !== Math.round(width * dpr) ||
      canvas.height !== Math.round(height * dpr)
    ) {
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const x = (k) => l + (W * (k - lo)) / (hi - lo),
      X = (i) => x(t.start + i * t.dt);
    const idx = (i) => Math.min(t.values.length - 1, Math.max(0, i));
    let u = idx(Math.floor((lo - t.start) / t.dt)),
      v = idx(Math.ceil((hi - t.start) / t.dt));
    const rect = (x, y, w, h, col) => {
      ctx.fillStyle = col;
      ctx.fillRect(x, y, w, h);
    };
    function line(x, y, X, Y, col, weight = 1, dash = []) {
      ctx.beginPath();
      ctx.setLineDash(dash);
      ctx.strokeStyle = col;
      ctx.lineWidth = weight;
      ctx.moveTo(x, y);
      ctx.lineTo(X, Y);
      ctx.stroke();
      ctx.setLineDash([]);
    }
    const font = width < 480 ? 10 : 11;
    function text(
      s,
      x,
      y,
      col = gray,
      align = "left",
      size = font,
      mono = true,
    ) {
      ctx.font = mono
        ? `${size}px Consolas,monospace`
        : `600 ${size}px "Segoe UI","Malgun Gothic",sans-serif`;
      ctx.textAlign = align;
      ctx.textBaseline = "middle";
      ctx.fillStyle = col;
      ctx.fillText(s, x, y);
    }
    const raw = t !== tb;
    let min = 0,
      max = 0,
      min2 = 0,
      max2 = 1.08;
    for (let i = u; i <= v; i++) {
      min = Math.min(min, t.values[i], tb.values[i]);
      max = Math.max(max, t.values[i], tb.values[i]);
      min2 = Math.min(min2, a.score[i] / a.trigger, b.score[i] / b.trigger);
      max2 = Math.max(max2, a.score[i] / a.trigger, b.score[i] / b.trigger);
    }
    const pad = Math.max(1e-8, (max - min) * 0.1);
    min -= pad;
    max += pad;
    min2 -= 0.09 * (max2 - min2);
    max2 += 0.1 * (max2 - min2);
    const Y = (h, j, min, max) => (val) =>
        j - ((val - min) * (j - h)) / (max - min),
      y = Y(p, m, min, max),
      y2 = Y(g, z, min2, max2);
    rect(0, 0, width, height, "#20262e");
    const f = factor(),
      step = tick((hi - lo) / Math.max(3, Math.floor(W / 66)));
    const offset =
      Math.max(Math.abs(lo), Math.abs(hi)) > 1e4 * (hi - lo) ? lo : 0;
    const count = Math.floor((hi - lo) / step) + 2;
    for (let n = 0; n < count; n++) {
      let at = (Math.ceil((lo - offset) / step) + n) * step + offset;
      if (at > hi + 1e-8) break;
      let j = x(at);
      line(j, p - 4, j, m, "#35404d");
      line(j, g, j, z, "#35404d");
      text(
        fmt(
          (at - offset) / f,
          Math.max(0, Math.min(9, 1 - Math.floor(Math.log10(step / f)))),
        ),
        j,
        z + 32,
        gray,
        "center",
      );
    }
    const caption = offset
      ? "Δ " + tunit() + "  ·  " + String(offset) + " µs"
      : tunit();
    text(caption, r, 16, gray, "right");
    function scale(low, high, fn, nice) {
      const step = tick((high - low) / nice);
      const start = Math.ceil(low / step);
      for (let k = 0; k <= nice; k++) {
        const level = (start + k) * step;
        if (level > high) break;
        const jj = fn(level);
        line(l, jj, r, jj, level === 0 ? "#5a697b" : "#35404d");
        const s = fmt(
          level,
          Math.min(6, Math.max(0, 2 - Math.floor(Math.log10(step)))),
        );
        text(
          s.length > 7 ? level.toExponential(0) : s,
          l - 8,
          jj,
          gray,
          "right",
        );
      }
    }
    scale(min, max, y, 4);
    scale(min2, max2, y2, 3);
    const ch = raw
      ? "A / B"
      : t.channel.length > 10
        ? t.channel.slice(0, 9) + "…"
        : t.channel;
    text(ch + "  ·  " + t.unit, 12, 16, white, "left", font + 1);
    text(
      tr("판독 점수 / 트리거|Score / trigger"),
      12,
      m + 18,
      white,
      "left",
      font + 1,
      false,
    );
    text(tr("점선 = 1×|Dashed = 1×"), r, m + 18, "#e2c996", "right");
    const active = print || U.showTruth;
    if (active && t.labels?.length) {
      let pos = width < 430 ? 87 : 108;
      for (const ev of t.labels) {
        if (ev.at < lo || ev.at > hi) continue;
        let j = x(ev.at),
          color = ev.kind === "echo" ? "#ceafff" : "#9ebcfa";
        line(j, p - 5, j, m, color, 0.9, [4, 4]);
        const txt = kind(ev.kind);
        const len = txt.length * (U.lang === "ko" ? 11 : 6) + 10;
        const where = Math.min(r - 25 - len / 2, Math.max(pos + len / 2, j));
        if (where - len / 2 >= pos && where + len / 2 < r - 20 && !offset) {
          line(j, p - 5, where, 24, color, 0.9);
          text(txt, where, 15, color, "center", font, false);
          pos = where + len / 2 + 4;
        }
      }
    }
    const base = U.c.base;
    if (base > 0) {
      let cut = Math.min(r, Math.max(l, X(base)));
      rect(l, p, cut - l, m - p, "#8199be29");
      rect(l, g, cut - l, z - g, "#8199be29");
    }
    function draw(
      data,
      Y,
      scale,
      col,
      top,
      end,
      weight = 1.8,
      area = false,
      dash = false,
    ) {
      ctx.save();
      ctx.beginPath();
      ctx.rect(l, top, W, end - top);
      ctx.clip();
      ctx.lineWidth = weight;
      ctx.lineJoin = "round";
      ctx.strokeStyle = col;
      if (dash) ctx.setLineDash([5, 3]);
      ctx.beginPath();
      lines(data, u, v, W, (i) => ctx.lineTo(X(i), Y(data[i] / scale)));
      ctx.stroke();
      if (area) {
        const fill = ctx.createLinearGradient(0, top, 0, end);
        fill.addColorStop(0, col + "48");
        fill.addColorStop(1, col + "04");
        ctx.lineTo(X(v), Y(0));
        ctx.lineTo(X(u), Y(0));
        ctx.closePath();
        ctx.fillStyle = fill;
        ctx.fill();
      }
      ctx.restore();
    }
    draw(t.values, y, 1, raw ? A : "#c7ddff", p, m, 1.8, true);
    if (raw) draw(tb.values, y, 1, B, p, m, 1.8, false, true);
    line(l, y2(1), r, y2(1), "#cbb381", 1, [5, 4]);
    draw(a.score, y2, a.trigger, A, g, z, 1.6, true);
    draw(b.score, y2, b.trigger, B, g, z, 1.8);
    for (const [i, o, col] of [
      [0, a, A],
      [1, b, B],
    ]) {
      const Y = z + 7 + 10 * i;
      let old = -999;
      for (const h of o.hits) {
        if (h.decision < lo || h.at > hi) continue;
        const at = x(h.at),
          d = x(h.decision);
        if (at - old < 1) continue;
        old = at;
        line(Math.max(l, at), Y, Math.min(r, d), Y, col, 1.4);
        if (d <= r) line(d, Y - 3, d, Y + 3, col, 1.4);
        if (at < l) continue;
        ctx.beginPath();
        ctx.fillStyle = col;
        ctx.strokeStyle = col;
        ctx.lineWidth = 1.5;
        if (h.state === "hit") {
          ctx.arc(at, Y, 3.25, 0, Math.PI * 2);
          ctx.fill();
        } else if (h.state === "hold") {
          ctx.rect(at - 3, Y - 3, 6, 6);
          ctx.stroke();
        } else {
          line(at - 3, Y - 3, at + 3, Y + 3, col, 1.5);
          line(at - 3, Y + 3, at + 3, Y - 3, col, 1.5);
        }
      }
      text(i ? "B" : "A", l - 8, Y, col, "right", 10);
    }
    const j = x(cursor),
      k = indexAt(t, cursor);
    line(j, p - 5, j, m, "#e6ecf7bd", 1);
    line(j, g, j, z, "#e6ecf7bd", 1);
    for (const [yy, col] of [
      [y(t.values[k]), raw ? A : white],
      [...(raw ? [y(tb.values[k]), B] : [null, null])],
      [y2(a.score[k] / a.trigger), A],
      [y2(b.score[k] / b.trigger), B],
    ]) {
      if (col) {
        ctx.beginPath();
        ctx.arc(j, yy, 3.3, 0, Math.PI * 2);
        ctx.fillStyle = col;
        ctx.fill();
        ctx.strokeStyle = "#1b232d";
        ctx.lineWidth = 1;
        ctx.stroke();
      }
    }
  }

  function paint() {
    let row = U.focus;
    if (!row) return;
    const v = U.view,
      t = row.ta,
      i = indexAt(t, v.cursor),
      w = C.clientWidth,
      h = C.clientHeight;
    if (w < 50 || !h) return;
    plot(C, row, v, w, h, Math.min(2.5, window.devicePixelRatio || 1));
    let val = (n) => fmt(n, 4);
    $("reading").innerHTML =
      `<span>${stamp(v.cursor)}</span><span>${val(t.values[i])}${t !== row.tb ? " / " + val(row.tb.values[i]) : ""} ${t.unit}</span><span style="color:${A}">A ${fmt(row.a.score[i] / row.a.trigger)}×</span><span style="color:${B}">B ${fmt(row.b.score[i] / row.b.trigger)}×</span>`;
    $("position").value = Math.round(
      ((v.cursor - t.start) / (T.end(t) - t.start)) * 10000,
    );
    $("position").setAttribute("aria-valuetext", stamp(v.cursor));
    $("rangeText").textContent =
      fmt(v.start / factor(), 3) + " – " + stamp(v.end);
    $("plus").disabled = v.end - v.start <= t.dt * 7;
    $("minus").disabled = v.start <= t.start && v.end >= T.end(t);
    C.setAttribute("aria-label", U.rowName(t) + " · " + $("reading").innerText);
  }
  let frame = null;
  function schedule() {
    if (!frame)
      frame = requestAnimationFrame(() => {
        frame = null;
        paint();
      });
  }
  function setWindow(mid, len, pos) {
    const t = U.focus.ta,
      lo = t.start,
      hi = T.end(t),
      v = U.view;
    len = clamp(len, Math.min(hi - lo, 7 * t.dt), hi - lo);
    v.start = clamp(mid - len / 2, lo, Math.max(lo, hi - len));
    v.end = Math.min(hi, v.start + len);
    const i = indexAt(t, clamp(pos, v.start, v.end));
    v.cursor = clamp(t.start + i * t.dt, v.start, v.end);
    schedule();
  }
  function move(pos, follow = true) {
    const v = U.view,
      len = v.end - v.start;
    let center =
      follow && (pos < v.start || pos > v.end) ? pos : (v.start + v.end) / 2;
    setWindow(center, len, pos);
  }
  function zoom(k, at = U.view.cursor) {
    const v = U.view;
    setWindow(
      at + ((v.start + v.end) * 0.5 - at) * k,
      (v.end - v.start) * k,
      at,
    );
  }
  function locate(t, length) {
    pause();
    const v = U.view;
    setWindow(
      t,
      length ||
        Math.min(
          v.end - v.start,
          Math.max(32 * U.focus.ta.dt, U.c.mode === "impact" ? 105 : 100000),
        ),
      t,
    );
  }
  function centerSignal() {
    const r = U.focus,
      ev = U.showTruth ? r.ta.labels?.[1] : null;
    const pos =
      ev?.at ??
      r.a.hits[1]?.at ??
      r.b.hits[1]?.at ??
      r.a.hits[0]?.at ??
      r.b.hits[0]?.at ??
      U.view.cursor;
    const len = Math.max(32 * r.ta.dt, U.c.mode === "impact" ? 125 : 100000);
    setWindow(pos + 0.13 * len, len, pos);
  }
  let raf = null;
  function pause() {
    if (raf) cancelAnimationFrame(raf);
    raf = null;
    $("play").innerHTML = svg("play");
    $("play").setAttribute("aria-pressed", "false");
  }
  function play() {
    if (raf) return pause();
    const v = U.view,
      from = v.cursor >= v.end - U.focus.ta.dt ? v.start : v.cursor,
      to = v.end,
      t0 = performance.now(),
      speed = (v.end - v.start) / 6500;
    $("play").innerHTML = svg("pause");
    $("play").setAttribute("aria-pressed", "true");
    function tick(now) {
      let pos = from + speed * (now - t0);
      move(Math.min(pos, to), false);
      if (pos < to) raf = requestAnimationFrame(tick);
      else pause();
    }
    raf = requestAnimationFrame(tick);
  }
  function expand(force) {
    const k = $("app").classList.toggle("expanded", force);
    $("expand").dataset.i = k ? "collapse" : "expand";
    $("expand").innerHTML = svg($("expand").dataset.i);
    $("expand").dataset.tip = k ? "원래 크기|Restore" : "크게 보기|Expand";
    $("expand").title = tr($("expand").dataset.tip);
    $("expand").setAttribute("aria-label", $("expand").title);
    for (const el of q(
      ".nav,.control,.insight,.titleRow,.bench,footer,#banner",
    ))
      el.inert = k;
    schedule();
  }
  function chartKeys() {
    pause();
    new ResizeObserver(schedule).observe(C);
    $("play").onclick = play;
    $("plus").onclick = () => {
      pause();
      zoom(0.65);
    };
    $("minus").onclick = () => {
      pause();
      zoom(1 / 0.65);
    };
    $("fit").onclick = () => {
      pause();
      let t = U.focus.ta;
      setWindow((t.start + T.end(t)) / 2, Infinity, U.view.cursor);
    };
    $("position").oninput = (e) => {
      pause();
      const t = U.focus.ta;
      move(t.start + ((T.end(t) - t.start) * Number(e.target.value)) / 1e4);
    };
    $("truth").onclick = () => {
      U.showTruth = !U.showTruth;
      U.syncRecord();
      paint();
    };
    $("expand").onclick = () => expand();
    document.addEventListener("keydown", (e) => {
      if (
        e.key === "Escape" &&
        !$("dialog").open &&
        $("app").classList.contains("expanded")
      )
        expand(false);
    });
    $("zoomTarget").onclick = () => {
      pause();
      centerSignal();
    };
    function pos(e, view = U.view) {
      let rect = C.getBoundingClientRect(),
        { left, right } = geometry(rect.width, rect.height);
      return (
        view.start +
        clamp((e.clientX - rect.left - left) / (right - left), 0, 1) *
          (view.end - view.start)
      );
    }
    let drag = null;
    C.onpointerdown = (e) => {
      if (!e.isPrimary) return;
      pause();
      C.setPointerCapture(e.pointerId);
      drag = { ...U.view, at: pos(e), x: e.clientX, pan: e.shiftKey };
      move(drag.at, false);
    };
    C.onpointermove = (e) => {
      if (!drag || !e.isPrimary) return;
      if (drag.pan) {
        const delta = drag.at - pos(e, drag);
        setWindow(
          (drag.start + drag.end) / 2 + delta,
          drag.end - drag.start,
          drag.cursor + delta,
        );
      } else move(pos(e), false);
    };
    C.onpointerup = (e) => {
      if (!drag || !e.isPrimary) return;
      if (!drag.pan && Math.abs(e.clientX - drag.x) > 22) {
        let a = drag.at,
          b = pos(e);
        setWindow((a + b) / 2, Math.abs(a - b), (a + b) / 2);
      }
      drag = null;
    };
    C.onpointercancel = () => (drag = null);
    C.onwheel = (e) => {
      if (e.ctrlKey) return;
      e.preventDefault();
      pause();
      zoom(e.deltaY > 0 ? 1.25 : 0.8, pos(e));
    };
    C.ondblclick = () => {
      pause();
      U.view = defaultView(U.focus);
      paint();
    };
    C.onkeydown = (e) => {
      if (
        ![
          "ArrowLeft",
          "ArrowRight",
          "ArrowUp",
          "ArrowDown",
          " ",
          "Home",
          "End",
        ].includes(e.key)
      )
        return;
      e.preventDefault();
      if (e.key === " ") return play();
      pause();
      if (e.key === "ArrowUp" || e.key === "ArrowDown")
        return zoom(e.key === "ArrowUp" ? 0.8 : 1.25);
      const t = U.focus.ta;
      move(
        e.key === "Home"
          ? t.start
          : e.key === "End"
            ? T.end(t)
            : U.view.cursor +
              (e.key === "ArrowLeft" ? -1 : 1) * (e.shiftKey ? 10 : 1) * t.dt,
      );
    };
  }
  Object.assign(U, {
    defaultView,
    plot,
    paint,
    schedule,
    move,
    locate,
    chartKeys,
    pause,
    stamp,
    expand,
    indexAt,
  });
})(globalThis.TouchUI, globalThis.ILTouch);
