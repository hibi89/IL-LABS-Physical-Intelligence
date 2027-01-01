"use strict";
((T) => {
  const fields = ["a", "b", "base", "tolerance", "deadline", "cost"];
  const unitOf = (c) =>
    c.data?.traces[0]?.unit ?? (c.mode === "slip" ? "mm/s" : "nm");
  function transfer(from, to) {
    T.validate(from);
    T.validate(to);
    if (from.mode !== to.mode || unitOf(from) !== unitOf(to))
      T.fail("unit", unitOf(from) + " / " + unitOf(to));
    if (from.changeSensor || to.changeSensor) T.fail("shared");
    const study = T.clone(to);
    for (let k of fields) study[k] = T.clone(from[k]);
    return T.validate(study);
  }
  function spec(c) {
    const gates = ({ method, threshold, hold, polarity, debounce }) => ({
      method,
      threshold,
      hold,
      polarity,
      debounce,
    });
    return {
      engine: T.ENGINE,
      mode: c.mode,
      unit: unitOf(c),
      a: gates(c.a),
      b: gates(c.b),
      base: c.base,
      tolerance: c.tolerance,
      deadline: c.deadline,
      cost: Object.fromEntries(
        Object.keys(T.limits.cost).map((k) => [k, c.cost[k]]),
      ),
    };
  }
  async function track(t) {
    // An intentionally conservative duplicate check. Ignore IDs, start times and labels.
    return T.sha(JSON.stringify(Array.from(t.values)));
  }
  async function fingerprints(s) {
    const output = [];
    for (let a = 0; a < s.list.length; a += 32) {
      output.push(
        ...(await Promise.all(s.list.slice(a, a + 32).map((r) => track(r.ta)))),
      );
    }
    return output;
  }
  async function overlap(first, second) {
    const a = await fingerprints(first),
      b = await fingerprints(second),
      set = new Set(a);
    return {
      overlap: b.map((h) => set.has(h)),
      internal: b.length - new Set(b).size,
    };
  }
  function compareFile(a, b, duplicates) {
    const metrics = [
      "all",
      "count",
      "exact",
      "rate",
      "direct",
      "fp",
      "fn",
      "late",
      "miss",
      "held",
      "quiet",
      "quietFalse",
      "recontact",
      "second",
      "fake",
      "badEcho",
      "p50",
      "p95",
      "mean",
      "power",
      "saturation",
    ];
    const out = [
      [
        "set",
        "reader",
        ...metrics,
        "wakes",
        "peak_buffer_bytes",
        "shared_signal_records",
      ],
    ];
    for (const [name, s] of [
      ["reference", a],
      ["retest", b],
    ])
      for (const k of ["a", "b"]) {
        let v = s[k];
        out.push([
          name,
          k.toUpperCase(),
          ...metrics.map((x) =>
            !v.count &&
            [
              "exact",
              "fp",
              "fn",
              "late",
              "miss",
              "quiet",
              "quietFalse",
              "recontact",
              "second",
              "fake",
              "badEcho",
              "direct",
            ].includes(x)
              ? null
              : v[x],
          ),
          v.stats.wakes,
          v.stats.bytes,
          name === "retest" ? duplicates.overlap.filter(Boolean).length : null,
        ]);
      }
    return T.csv(out);
  }
  function narrow(rows, a, priority = "loss", guard = false) {
    if (!["loss", "miss", "fp", "exact", "mean"].includes(priority))
      T.fail("format", "priority");
    if (!rows[0] || rows[0].loss === null) return rows.slice();
    const keys = {
      loss: (r) => r.loss,
      miss: (r) => r.miss,
      fp: (r) => r.fp,
      exact: (r) => -r.exact,
      mean: (r) => r.mean,
    };
    const allowed = rows.filter(
      (r) =>
        !(guard || priority === "mean") ||
        (r.fp <= a.fp &&
          r.miss <= a.miss &&
          r.held <= a.held &&
          r.late <= a.late &&
          r.saturation <= a.saturation &&
          r.exact >= a.exact),
    );
    return T.rankScan(allowed).sort(
      (x, y) => keys[priority](x) - keys[priority](y),
    );
  }
  Object.assign(T, {
    transfer,
    spec,
    fingerprints,
    overlap,
    compareFile,
    narrow,
  });
})(globalThis.ILTouch);
