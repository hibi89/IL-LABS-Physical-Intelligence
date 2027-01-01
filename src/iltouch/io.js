"use strict";
((T) => {
  const RAW_UNITS = ["nm", "mm/s", "N", "mV", "count"];
  const { fail } = T,
    MAX = 500000,
    COUNT = 2000,
    MAX_FILE = 32 * 1024 * 1024;
  const SIGNAL = "record_id,t_us,channel,value,unit",
    EVENTS = "record_id,event_id,onset_us,kind",
    GRIP = "id,mass_kg,mu,area_mm2,limit_kPa,acc_m_s2";
  function cells(line, no, sep = ",") {
    // One physical line per row. Do not infer decimal separators, missing values or time units.
    const out = [];
    let i = 0;
    while (i <= line.length) {
      let s = "";
      if (line[i] === '"') {
        i++;
        let found = false;
        for (; i < line.length; i++) {
          if (line[i] !== '"') s += line[i];
          else if (line[i + 1] === '"') {
            s += '"';
            i++;
          } else {
            i++;
            found = true;
            break;
          }
        }
        if (!found || (i < line.length && line[i] !== sep)) fail("csv", no);
      } else {
        const j = line.indexOf(sep, i);
        s = line.slice(i, j < 0 ? line.length : j);
        if (s.includes('"')) fail("csv", no);
        i = j < 0 ? line.length : j;
      }
      out.push(s.trim());
      i++;
      if (out.length > 128) fail("csv", no);
    }
    return out;
  }
  function number(s, no) {
    if (
      !/^[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i.test(s) ||
      !Number.isFinite(+s) ||
      Math.abs(+s) > 1e12
    )
      fail("number", no);
    return +s;
  }
  function safe(id, no) {
    if (
      typeof id !== "string" ||
      !/^[\p{L}\p{N}_][\p{L}\p{N}_. ()-]{0,79}$/u.test(id)
    )
      fail("identifier", no ?? id);
    return id;
  }
  function lines(text) {
    if (typeof text !== "string" || !text.length) fail("empty");
    if (text.length > MAX_FILE) fail("size");
    let rows = text
      .replace(/^\uFEFF/, "")
      .replace(/[\n\r]+$/, "")
      .split(/\r\n|\r|\n/);
    if (rows.length < 2) fail("empty");
    if (rows.length > MAX + 1) fail("size", MAX);
    return rows;
  }
  function readTable(text, header, fn) {
    const rows = lines(text),
      head = cells(rows[0], 1);
    if (head.join(",") !== header || head.length !== header.split(",").length)
      fail("header", header);
    for (let i = 1; i < rows.length; i++) {
      const cols = cells(rows[i], i + 1);
      if (cols.length !== head.length) fail("csv", i + 1);
      fn(cols, i + 1);
    }
  }
  function instrument(band, uncertainty, clip) {
    for (const [v, max, allow] of [
      [band, 1e9, false],
      [uncertainty, 1e7, true],
      [clip, 1e9, false],
    ]) {
      if (
        v !== null &&
        (!Number.isFinite(v) || (allow ? v < 0 : v <= 0) || v > max)
      )
        fail("instrument");
    }
  }
  function toData(signal, labels = "", options = {}) {
    const {
      name = "CSV",
      band = null,
      uncertainty = null,
      clip = null,
      map = null,
    } = options;
    instrument(band, uncertainty, clip);
    let unit = null;
    const records = new Map();
    function row([id, time, channel, value, u], no) {
      safe(id, no);
      safe(channel, no);
      if (!RAW_UNITS.includes(u) || (unit && unit !== u)) fail("unit", no);
      unit = u;
      let t = number(time, no),
        v = number(value, no);
      if (Math.abs(v) > 1e9) fail("number", no);
      if (!records.has(id)) {
        if (records.size >= COUNT) fail("size", COUNT);
        records.set(id, {
          id,
          channel,
          unit,
          start: t,
          dt: 0,
          values: [],
          labels: null,
          band,
          uncertainty,
          clip,
          clipped: 0,
        });
      }
      let r = records.get(id);
      if (channel !== r.channel) fail("channel", no);
      let i = r.values.length;
      if (i === 1) r.dt = t - r.start;
      if (
        i &&
        (r.dt < 0.001 ||
          r.dt > 1e7 ||
          Math.abs(t - (r.start + r.dt * i)) >
            Math.max(0.0000001, r.dt * 0.000001))
      )
        fail("grid", no + " / " + id);
      r.values.push(v);
      if (clip !== null && Math.abs(v) >= clip) r.clipped++;
    }
    if (!map) readTable(signal, SIGNAL, row);
    else {
      const rs = lines(signal);
      const { sep, mult, scale, kind, tcol, ycol, idcol, dt, channel } = map;
      if (
        ![",", ";", "\t"].includes(sep) ||
        !Number.isFinite(scale) ||
        scale <= 0 ||
        ![1, 1000, 1e6].includes(mult)
      )
        fail("mapping");
      const head = cells(rs[0], 1, sep);
      const columns = [tcol, ycol, idcol].filter((k) => k !== -1);
      if (
        ycol === -1 ||
        columns.some(
          (k) => !Number.isInteger(k) || k < 0 || k >= head.length,
        ) ||
        columns.length !== new Set(columns).size
      )
        fail("mapping");
      if (tcol === -1 && (!Number.isFinite(dt) || dt <= 0)) fail("mapping");
      const lengths = new Map();
      for (let i = 1; i < rs.length; i++) {
        const col = cells(rs[i], i + 1, sep);
        if (col.length !== head.length) fail("csv", i + 1);
        let id = idcol === -1 ? "record-1" : col[idcol],
          index = lengths.get(id) || 0;
        const t = tcol === -1 ? dt * index : number(col[tcol], i + 1) * mult;
        row(
          [
            id,
            String(t),
            channel,
            String(number(col[ycol], i + 1) * scale),
            kind,
          ],
          i + 1,
        );
        lengths.set(id, index + 1);
      }
    }
    const mode = unit === "mm/s" ? "slip" : "impact";
    attachLabels(records, mode, labels);
    let data = { name, traces: [...records.values()] };

    validateData(data, mode);
    return { mode, data };
  }
  function attachLabels(records, mode, labels) {
    for (let r of records.values()) r.labels = null;
    if (labels) {
      const ids = new Set();
      readTable(labels, EVENTS, ([id, event_id, onset, kind], no) => {
        const r = records.get(id);
        if (!r) fail("unknown", no + " / " + id);
        safe(event_id, no);
        let key = id + "\n" + event_id;
        if (ids.has(key)) fail("duplicate", no);
        ids.add(key);
        if (kind === "none") {
          if (r.labels !== null || onset !== "") fail("label", no);
          r.labels = [];
          return;
        }
        if (r.labels && r.labels.length === 0) fail("label", no);
        if (!r.labels) r.labels = [];
        const at = number(onset, no);
        if (
          !validKind(mode, kind) ||
          at < r.start - r.dt - 1e-8 ||
          at > end(r) + 1e-8
        )
          fail("label", no);
        r.labels.push({ id: event_id, kind, at });
      });
    }
    for (let r of records.values()) r.labels?.sort((a, b) => a.at - b.at);
  }
  const end = (r) => r.start + (r.values.length - 1) * r.dt;
  const validKind = (mode, kind) =>
    mode === "impact" ? ["direct", "echo"].includes(kind) : kind === "slip";
  function validateData(d, mode) {
    if (
      typeof d?.name !== "string" ||
      d.name.length > 260 ||
      !Array.isArray(d.traces) ||
      !d.traces.length ||
      d.traces.length > COUNT
    )
      fail("format", "data");
    let total = 0,
      labels = 0;
    const ids = new Set();
    for (const r of d.traces) {
      if (!r || !Array.isArray(r.values) || r.values.length < 8)
        fail("short", r?.id);
      total += r.values.length;
      if (total > MAX) fail("size", MAX);
      safe(r.id);
      safe(r.channel);
      if (ids.has(r.id)) fail("duplicate", r.id);
      ids.add(r.id);
      if (
        !RAW_UNITS.includes(r.unit) ||
        r.unit !== d.traces[0].unit ||
        (mode === "slip") !== (r.unit === "mm/s")
      )
        fail("unit", r.id);
      if (r.type !== undefined || r.rep !== undefined) fail("format", r.id);
      if (
        !Number.isFinite(r.start) ||
        Math.abs(r.start) > 1e12 ||
        !Number.isFinite(r.dt) ||
        r.dt < 0.001 ||
        r.dt > 1e7 ||
        Math.abs(end(r)) > 1e12
      )
        fail("grid", r.id);
      instrument(r.band, r.uncertainty, r.clip);
      let sat = 0;
      for (let v of r.values) {
        if (!Number.isFinite(v) || Math.abs(v) > 1e9) fail("number", r.id);
        if (r.clip !== null && Math.abs(v) >= r.clip) sat++;
      }
      if (sat !== r.clipped) fail("instrument", r.id);
      if (r.labels === null) continue;
      if (!Array.isArray(r.labels) || (labels += r.labels.length) > 50000)
        fail("label", r.id);
      let prev = -Infinity;
      const used = new Set(),
        seen = new Set();
      for (let e of r.labels) {
        if (
          !validKind(mode, e?.kind) ||
          !Number.isFinite(e.at) ||
          e.at < prev ||
          e.at < r.start - r.dt - 1e-8 ||
          e.at > end(r) + 1e-8
        )
          fail("label", r.id);
        safe(e.id);
        if (used.has(e.id) || seen.has(e.kind + " " + e.at))
          fail("duplicate", r.id);
        prev = e.at;
        used.add(e.id);
        seen.add(e.kind + " " + e.at);
      }
    }
  }
  function gripFile(text) {
    const out = [],
      ids = new Set();
    readTable(text, GRIP, ([id, ...fields], no) => {
      if (ids.has(id)) fail("duplicate", no);
      ids.add(id);
      const [mass, mu, area, cap, acc] = fields.map((x) => number(x, no));
      let g = { id, mass, mu, area, cap, acc };
      checkGrip(g);
      out.push(g);
    });
    if (out.length > 5000) fail("size", "5000");
    return out;
  }
  function checkGrip(g) {
    safe(g.id);
    T.check(
      g,
      {
        mass: [0.01, 20],
        mu: [0.02, 2],
        area: [1, 10000],
        cap: [1, 5000],
        acc: [0.5, 9],
      },
      "GRIP.",
    );
  }
  function escapeCsv(x) {
    if (typeof x === "number") {
      if (!Number.isFinite(x)) fail("number");
      return String(x);
    }
    let s = String(x ?? "");
    if (/^\s*[=+\-@\t\r]/.test(s)) s = "'" + s;
    return /[",\r\n]/.test(s) ? '"' + s.replaceAll('"', '""') + '"' : s;
  }
  const csv = (rows) =>
    rows.map((row) => row.map(escapeCsv).join(",")).join("\r\n") + "\r\n";
  function tracesCSV(study, which = "ta") {
    let out = [SIGNAL];
    for (let row of study.list) {
      const r = row[which];
      for (let i = 0; i < r.values.length; i++) {
        out.push(
          [
            r.id,
            +(r.start + r.dt * i).toFixed(9),
            r.channel,
            r.values[i],
            r.unit,
          ].join(","),
        );
      }
    }
    return out.join("\r\n") + "\r\n";
  }
  function labelsCSV(study) {
    let out = [EVENTS];
    for (let row of study.list) {
      let r = row.ta;
      if (!r.labels) continue;
      if (!r.labels.length) out.push(r.id + ",zero,,none");
      else
        for (let e of r.labels) out.push([r.id, e.id, e.at, e.kind].join(","));
    }
    return out.join("\r\n") + "\r\n";
  }
  async function sha(s) {
    const a = await globalThis.crypto.subtle.digest(
      "SHA-256",
      new TextEncoder().encode(s),
    );
    return Array.from(new Uint8Array(a), (b) =>
      b.toString(16).padStart(2, "0"),
    ).join("");
  }
  function ensureView(v) {
    if (
      !v ||
      !Number.isInteger(v.index) ||
      v.index < 0 ||
      v.index >= COUNT ||
      !["ko", "en"].includes(v.lang) ||
      ![v.start, v.end, v.cursor].every(Number.isFinite) ||
      v.start >= v.end ||
      v.cursor < v.start ||
      v.cursor > v.end
    )
      fail("format", "view");
  }
  async function save(c, v) {
    T.validate(c);
    ensureView(v);
    const payload = {
      version: T.VERSION,
      engine: T.ENGINE,
      config: c,
      view: v,
    };
    return JSON.stringify({
      payload,
      sha256: await sha(JSON.stringify(payload)),
    });
  }
  async function restore(text) {
    if (typeof text !== "string" || text.length > MAX_FILE * 2) fail("size");
    let obj;
    try {
      obj = JSON.parse(text);
    } catch {
      fail("format", "JSON");
    }
    const p = obj?.payload;
    if (p?.version !== T.VERSION || ![T.ENGINE, "1.0.0"].includes(p.engine))
      fail("version");
    if ((await sha(JSON.stringify(p))) !== obj.sha256) fail("hash");
    ensureView(p.view);
    T.validate(p.config);
    return p;
  }
  Object.assign(T, {
    RAW_UNITS,
    SIGNAL,
    EVENTS,
    GRIP,
    MAX_FILE,
    end,
    cells,
    number,
    gripFile,
    checkGrip,
    validateData,
    toData,
    attachLabels,
    csv,
    labelsCSV,
    tracesCSV,
    sha,
    save,
    restore,
  });
})(globalThis.ILTouch);
