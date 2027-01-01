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
    const files = {},
      keys = different ? ["ta", "tb"] : ["ta"];
    const map = [
      [
        "part",
        "saved_record_id",
        "saved_channel",
        "original_record_id",
        "original_channel",
      ],
    ];
    let index = 1,
      chunk = [],
      samples = 0,
      estimated = 0;
    function emit(rows) {
      const part = { list: rows },
        whole = rows.length === s.list.length;
      const suffix = whole ? "" : "-" + String(index++).padStart(3, "0");
      for (const k of keys) {
        const payload = T.tracesCSV(part, k);
        if (bytes(payload).length > T.MAX_FILE) T.fail("size", "CSV");
        files[
          "signal" +
            (different ? "-" + k[1].toUpperCase() : "") +
            suffix +
            ".csv"
        ] = payload;
      }
      if (rows.some((x) => x.ta.labels)) {
        const payload = T.labelsCSV(part);
        if (bytes(payload).length > T.MAX_FILE) T.fail("size", "reference");
        files["events-reference" + suffix + ".csv"] = payload;
      }
    }
    function flush() {
      if (chunk.length) emit(chunk);
      chunk = [];
      samples = estimated = 0;
    }
    for (const r of s.list) {
      const n = r.ta.values.length;
      // Allow for two round-tripped JS numbers, delimiters, CRLF and the unit.
      const bound =
        Math.max(...keys.map((k) => bytes(r[k].id + r[k].channel).length)) + 64;
      const weight = bound * n + (r.ta.labels?.length || 0) * 688;
      if (samples + n > 500000 || estimated + weight + 128 > T.MAX_FILE)
        flush();
      if (weight + 128 > T.MAX_FILE) {
        const original = { list: [r] };
        const big =
          keys.some(
            (k) =>
              bytes(r[k].id + r[k].channel).length * n >= T.MAX_FILE ||
              bytes(T.tracesCSV(original, k)).length > T.MAX_FILE,
          ) || bytes(T.labelsCSV(original)).length > T.MAX_FILE;
        if (big) {
          const id = "R" + String(index),
            channel = "x";
          map.push([
            s.list.length === 1 ? "signal" : String(index),
            id,
            channel,
            r.ta.id,
            r.ta.channel,
          ]);
          const compact = { ...r };
          for (const k of keys) compact[k] = { ...r[k], id, channel };
          emit([compact]);
        } else emit([r]);
        continue;
      }
      chunk.push(r);
      samples += n;
      estimated += weight;
    }
    flush();
    if (map.length > 1) files["identifiers.csv"] = T.csv(map);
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
