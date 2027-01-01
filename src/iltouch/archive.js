"use strict";
((T) => {
  // ZIP32, UTF-8 file names, stored entries. No network, native library or file paths.
  const table = Uint32Array.from({ length: 256 }, (_, i) => {
    for (let j = 0; j < 8; j++) i = i & 1 ? 0xedb88320 ^ (i >>> 1) : i >>> 1;
    return i >>> 0;
  });
  const bytes = (s) => new TextEncoder().encode(s);
  function crc32(b) {
    let n = 0xffffffff;
    for (let v of b) n = table[(n ^ v) & 255] ^ (n >>> 8);
    return (n ^ 0xffffffff) >>> 0;
  }
  function record(arr) {
    let out = new Uint8Array(arr.reduce((s, [w]) => s + w, 0)),
      view = new DataView(out.buffer),
      k = 0;
    for (let [w, v] of arr) {
      if (w === 4) view.setUint32(k, v, true);
      else view.setUint16(k, v, true);
      k += w;
    }
    return out;
  }
  function zip(files) {
    let entries = [],
      directory = [],
      offset = 0,
      len = 0,
      n = 0;
    for (let [filename, content] of Object.entries(files)) {
      if (!/^[a-zA-Z0-9_-]+\.[a-z0-9]+$/.test(filename))
        T.fail("format", "filename");
      const path = bytes(filename),
        data = typeof content === "string" ? bytes(content) : content;
      const shared = [
        [2, 20],
        [2, 2048],
        [2, 0],
        [2, 0],
        [2, 33],
        [4, crc32(data)],
        [4, data.length],
        [4, data.length],
        [2, path.length],
        [2, 0],
      ];
      const local = record([[4, 0x04034b50], ...shared]);
      entries.push(local, path, data);
      const central = record([
        [4, 0x02014b50],
        [2, 20],
        ...shared,
        [2, 0],
        [2, 0],
        [2, 0],
        [4, 0],
        [4, offset],
      ]);
      directory.push(central, path);
      len += central.length + path.length;
      offset += local.length + path.length + data.length;
      n++;
      if (n >= 65535 || offset >= 2 ** 32) T.fail("size", "ZIP");
    }
    const tail = record([
      [4, 0x06054b50],
      [2, 0],
      [2, 0],
      [2, n],
      [2, n],
      [4, len],
      [4, offset],
      [2, 0],
    ]);
    return new Blob([...entries, ...directory, tail], {
      type: "application/zip",
    });
  }
  function makeInputs(s, different) {
    let files = {},
      chunk = [],
      samples = 0,
      index = 1;
    function add() {
      const part = { list: chunk },
        suffix =
          chunk.length === s.list.length
            ? ""
            : "-" + String(index++).padStart(3, "0");
      for (let k of different ? ["ta", "tb"] : ["ta"]) {
        let payload = T.tracesCSV(part, k);
        files[
          "signal" +
            (different ? "-" + k[1].toUpperCase() : "") +
            suffix +
            ".csv"
        ] = payload;
      }
      if (chunk.some((x) => x.ta.labels))
        files["events-reference" + suffix + ".csv"] = T.labelsCSV(part);
      samples = 0;
      chunk = [];
    }
    for (let r of s.list) {
      if (samples + r.ta.values.length > 500000) add();
      chunk.push(r);
      samples += r.ta.values.length;
    }
    if (chunk.length) add();
    return files;
  }
  function evidence(s, c) {
    const rows = [
      [
        "record_id",
        "reader",
        "start_us",
        "interval_us",
        "unit",
        "bandwidth_hz",
        "timing_uncertainty_us",
        "clip_limit",
        "clipped_samples",
        "labelled",
      ],
    ];
    for (let r of s.list)
      for (let k of ["ta", "tb"]) {
        let t = r[k];
        rows.push([
          t.id,
          k[1].toUpperCase(),
          t.start,
          t.dt,
          t.unit,
          t.band,
          t.uncertainty,
          t.clip ??
            (c && !c.data && c.mode === "impact" ? c.source.clip : null),
          t.clipped,
          +!!t.labels,
        ]);
      }
    return T.csv(rows);
  }
  Object.assign(T, { crc32, zip, makeInputs, evidence });
})(globalThis.ILTouch);
