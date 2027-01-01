"use strict";
// Apply one immutable A/B specification to separate acquisition files. Never pool partial scores.
((T) => {
  const checks = {
    minPct: [0, 100],
    maxMiss: [0, 500000, 1],
    maxExtra: [0, 500000, 1],
    maxLag: [0, 1e10],
    maxEnergy: [0, 1e12],
  };
  const optional = (data, limits) => {
    for (const k of Object.keys(limits))
      if (data[k] !== null)
        T.check({ [k]: data[k] }, { [k]: limits[k] }, "batch.");
  };
  const byName = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
  function splitFiles(inputs) {
    if (!Array.isArray(inputs) || !inputs.length || inputs.length > 120)
      T.fail("size", 120);
    const files = new Map(),
      jobs = [],
      seen = new Set();
    let bytes = 0;
    for (const { name, text, readError } of inputs) {
      if (
        typeof name !== "string" ||
        !name ||
        name.length > 255 ||
        typeof text !== "string" ||
        !/\.(csv|json)$/i.test(name) ||
        /[\r\n\\/]/.test(name)
      )
        T.fail("format", name);
      const key = name.normalize("NFC").toLowerCase();
      if (files.has(key)) T.fail("duplicate", name);
      let n = new TextEncoder().encode(text).length;
      bytes += n;
      if (
        n > (key.endsWith(".json") ? 2 : 1) * T.MAX_FILE ||
        bytes > 2 * T.MAX_FILE
      )
        T.fail("size", name);
      files.set(key, { name, text, readError });
    }
    for (const [key, f] of [...files].sort(([a], [b]) => byName(a, b))) {
      if (key.endsWith(".events.csv")) continue;
      const paired = key.endsWith(".csv")
        ? files.get(key.slice(0, -4) + ".events.csv")
        : null;
      if (paired) seen.add(paired.name);
      jobs.push({ ...f, paired, json: key.endsWith(".json") });
    }
    for (const [key, f] of files)
      if (key.endsWith(".events.csv") && !seen.has(f.name))
        T.fail("orphan", f.name);
    if (!jobs.length || jobs.length > 60) T.fail("size", 60);
    return jobs;
  }
  const dtKey = (s) =>
    [...new Set(s.list.map((x) => +x.ta.dt.toPrecision(8)))].sort(
      (a, b) => a - b,
    );
  function compact(x) {
    const scored = x.count > 0;
    return {
      all: x.all,
      count: x.count,
      exact: scored ? x.exact : null,
      rate: x.rate,
      miss: scored ? x.miss : null,
      late: scored ? x.late : null,
      fp: scored ? x.fp : null,
      held: x.held,
      alarms: x.alarms,
      p95: x.p95,
      saturation: x.saturation,
      mean: x.mean,
      wakes: x.stats.wakes,
      peak: x.stats.bytes,
    };
  }
  function rules(s, g) {
    const issues = s.issues.slice(),
      b = s.b;
    if (
      g.minPct !== null &&
      (b.rate === null || 100 * b.rate + 1e-10 < g.minPct)
    )
      issues.push("minPct");
    if (g.maxMiss !== null && b.miss > g.maxMiss) issues.push("maxMiss");
    if (g.maxExtra !== null && b.fp > g.maxExtra) issues.push("maxExtra");
    if (g.maxLag !== null && (b.p95 === null || b.p95 > g.maxLag))
      issues.push("maxLag");
    if (g.maxEnergy !== null && b.mean > g.maxEnergy) issues.push("maxEnergy");
    return issues;
  }
  function triage(s) {
    const status = (x) =>
      x.result.graded ? +(x.result.status === "ok") : null;
    let gained = 0,
      lost = 0,
      tied = 0;
    let priority = s.worst;
    const losses = [];
    for (const r of s.list) {
      const a = status(r.a),
        b = status(r.b);
      if (a === null || b === null) continue;
      if (a < b) gained++;
      else if (a > b) {
        lost++;
        losses.push(r);
      } else tied++;
    }
    if (losses.length)
      priority = losses.reduce((prev, v) => (v.rank > prev.rank ? v : prev));
    if (!priority.rank && s.b.unscored)
      priority = s.list.find((v) => !v.b.result.graded) ?? priority;
    return { gained, lost, tied, focus: priority.index, record: priority.id };
  }
  async function batchReview(reference, inputs, limits, meta) {
    const jobs = splitFiles(inputs);
    if (reference.changeSensor) T.fail("shared");
    optional(limits, checks);
    optional(meta, {
      band: [1e-12, 1e9],
      uncertainty: [0, 1e7],
      clip: [1e-12, 1e9],
    });
    const base = T.study(reference),
      baseGrid = dtKey(base),
      referenceKeys = await T.fingerprints(base),
      keys = new Set(referenceKeys);
    const spec = { ...T.spec(reference), intervals_us: baseGrid, limits, meta };
    const digest = await T.sha(JSON.stringify(spec));
    const rows = [],
      allKeys = new Map(),
      seedMap = new Map();
    let total = 0;
    for (const f of jobs) {
      const item = {
        name: f.name,
        reference: f.paired?.name ?? "",
        inputHash: f.readError ? null : await T.sha(f.text),
        labelsHash:
          f.paired && !f.paired.readError ? await T.sha(f.paired.text) : null,
        source: "",
        issues: [],
        peer: 0,
        match: 0,
        internal: 0,
      };
      rows.push(item);
      try {
        for (const part of [f, f.paired])
          if (part?.readError)
            T.fail(
              ["encoding", "size"].includes(part.readError)
                ? part.readError
                : "file",
              part.name,
            );
        let project;
        if (f.json) {
          const p = await T.restore(f.text);
          item.originalEngine = p.engine;
          project = p.config;
        } else {
          if (f.paired && !f.paired.text.trim()) T.fail("empty", f.paired.name);
          const parsed = T.toData(f.text, f.paired?.text || "", {
            name: f.name,
            ...meta,
          });
          parsed.data.signalHash = item.inputHash;
          parsed.data.referenceHash = item.labelsHash;
          project = { ...T.sample(parsed.mode), ...parsed };
        }
        item.source = project.data ? "csv" : "synthetic";
        const c = T.transfer(reference, project);
        const s = T.study(c);
        const more = s.a.stats.samples;
        if (total + more > 2000000) T.fail("batchCap", "2,000,000 · " + f.name + " (" + total + " + " + more + ")");
        total += more;
        const tracks = await T.fingerprints(s);
        const issues = rules(s, limits);
        const grid = dtKey(s);
        if (
          grid.length !== 1 ||
          baseGrid.length !== 1 ||
          grid[0] !== baseGrid[0]
        )
          issues.push("interval");
        item.match = tracks.filter((x) => keys.has(x)).length;
        item.internal = tracks.length - new Set(tracks).size;
        if (item.match) issues.push("reuse");
        if (item.internal) issues.push("repeat");
        if (!c.data) {
          const seed = c.source.seed;
          if (!reference.data && reference.source.seed === seed)
            issues.push("seed");
          if (!seedMap.has(seed)) seedMap.set(seed, []);
          seedMap.get(seed).push(item);
        }
        for (const h of tracks) {
          if (!allKeys.has(h)) allKeys.set(h, new Map());
          const group = allKeys.get(h);
          group.set(item, (group.get(item) || 0) + 1);
        }
        const pair = triage(s),
          row = s.list[pair.focus],
          t = row.ta;
        const cursor =
          row.b.result.extras?.[0]?.at ??
          row.b.result.misses?.[0]?.at ??
          row.b.hits[0]?.at ??
          t.start;
        item.view = {
          start: t.start,
          end: T.end(t),
          index: pair.focus,
          cursor: Math.min(T.end(t), Math.max(t.start, cursor)),
        };
        Object.assign(item, {
          issues,
          grid,
          a: compact(s.a),
          b: compact(s.b),
          ...pair,
          c,
          samples: more,
          channelCount: new Set(s.list.map((x) => x.ta.channel)).size,
        });
      } catch (err) {
        if (err.code === "batchCap") throw err;
        item.error = {
          code: err.code || "format",
          detail: String(err.detail ?? "").slice(0, 180),
        };
      }
    }
    for (const group of allKeys.values())
      if (group.size > 1) for (const [item, n] of group) item.peer += n;
    for (const group of seedMap.values())
      if (group.length > 1)
        for (const item of group)
          if (!item.issues.includes("seed")) item.issues.push("seed");
    for (const row of rows) if (row.peer) row.issues.push("peer");
    const valid = rows.filter((x) => !x.error);
    return {
      spec,
      digest,
      rows,
      total,
      complete: valid.length,
      held: valid.filter((x) => x.issues.length).length,
      records: valid.reduce((a, v) => a + v.b.all, 0),
      unscored: valid.reduce((a, v) => a + v.b.all - v.b.count, 0),
    };
  }
  function batchCSV(r) {
    const columns = [
      "all",
      "count",
      "exact",
      "rate",
      "miss",
      "late",
      "fp",
      "held",
      "alarms",
      "p95",
      "saturation",
      "mean",
      "wakes",
      "peak",
    ];
    const out = [
      [
        "file",
        "reference",
        "origin",
        "status",
        "reasons",
        "settings_sha256",
        "input_sha256",
        "reference_sha256",
        "samples",
        "dt_us",
        "baseline_overlap",
        "other_file_overlap",
        "duplicates",
        "gained",
        "lost",
        "unchanged",
        "priority_record",
        "reader",
        "n",
        "graded",
        "exact",
        "rate",
        "miss_incl_late",
        "late",
        "extra",
        "held",
        "detections",
        "p95_us",
        "clipped_records",
        "estimated_uJ_per_record",
        "wakes",
        "buffer_bytes",
      ],
    ];
    for (const x of r.rows)
      for (const k of x.error ? [""] : ["a", "b"])
        out.push([
          x.name,
          x.reference,
          x.source,
          x.error ? "error" : x.issues.length ? "hold" : "candidate",
          x.error ? x.error.code + " " + x.error.detail : x.issues.join("|"),
          r.digest,
          x.inputHash,
          x.labelsHash,
          x.samples,
          x.grid?.join("|"),
          x.match,
          x.peer,
          x.internal,
          x.gained,
          x.lost,
          x.tied,
          x.record,
          k.toUpperCase(),
          ...columns.map((y) => x[k]?.[y]),
        ]);
    return T.csv(out);
  }
  Object.assign(T, { batchReview, batchCSV, splitFiles, batchLimits: checks });
})(globalThis.ILTouch);
