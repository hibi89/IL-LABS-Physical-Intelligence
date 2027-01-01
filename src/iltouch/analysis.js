"use strict";
((T) => {
  const TYPES = ["edge", "smooth", "cascade"];
  const GAPS = [
    100, 120, 125, 130, 135, 140, 145, 150, 155, 160, 165, 170, 175, 180, 200,
  ];
  const reduce = (s) => ({
    all: s.all,
    count: s.count,
    exact: s.exact,
    rate: s.rate,
    direct: s.direct,
    fp: s.fp,
    miss: s.miss,
    late: s.late,
    held: s.held,
    p95: s.p95,
    alarms: s.alarms,
    mean: s.mean,
    wakes: s.stats.wakes,
    energy: s.energy,
    saturation: s.saturation,
  });
  function sweep(c, records, grid) {
    const rows = [];
    const original = c.b;
    for (const method of TYPES) {
      for (const threshold of grid) {
        const test = { ...c, b: { ...original, method, threshold } };
        let n = 0;
        const outputs = records.map((x) => {
          const b = T.one(x.tb, test, "b");
          n += b.hits.length;
          if (n > 60000) T.fail("flood", n);
          return { b };
        });
        const b = T.summarize(outputs, "b");
        const complete = b.all === b.count && b.direct > 0;
        rows.push({
          method,
          threshold,
          ...reduce(b),
          loss: complete ? b.fp + b.miss + b.held : null,
        });
      }
    }
    return rows;
  }
  function rankScan(rows) {
    return rows
      .slice()
      .sort(
        (x, y) =>
          x.loss - y.loss ||
          y.exact - x.exact ||
          x.miss - y.miss ||
          x.energy - y.energy ||
          x.threshold - y.threshold ||
          TYPES.indexOf(x.method) - TYPES.indexOf(y.method),
      );
  }
  function scan(c, min, max, count = 11) {
    if (
      !(
        min >= 0.000001 &&
        max <= 1e6 &&
        max > min &&
        Number.isInteger(count) &&
        count >= 2 &&
        count <= 31
      )
    )
      T.fail("range", "scan");
    const all = T.study(c).list;
    const grid = Array.from(
      { length: count },
      (_, i) => +(min + ((max - min) * i) / (count - 1)).toPrecision(10),
    );
    if (new Set(grid).size !== grid.length) T.fail("range", "scan");
    const rows = sweep(c, all, grid);
    return rows[0].loss === null ? rows : rankScan(rows);
  }
  function matrix(c) {
    if (c.mode !== "impact" || c.data) T.fail("importSensor");
    const study = {
      ...c,
      source: { ...c.source, runs: Math.min(4, c.source.runs) },
      changeSensor: false,
    };
    const grid = [];
    for (const leak of [0, 50, 100]) {
      for (const gap of GAPS) {
        const run = {
          ...study,
          source: { ...study.source, gap },
          sensorA: { ...study.sensorA, leak },
        };
        const records = [];
        for (let k = 0; k < run.source.runs; k++) {
          for (let type of ["pair", "echo", "overlap", "single"]) {
            const obs = T.impactTrace(run, run.sensorA, type, k);
            const a = T.one(obs, run, "a"),
              b = T.one(obs, run, "b");
            records.push({ id: obs.id, a, b, rank: T.rank(b.result) });
          }
        }
        const a = reduce(T.summarize(records, "a")),
          b = reduce(T.summarize(records, "b"));
        const worst = records.reduce((x, y) => (x.rank >= y.rank ? x : y));
        grid.push({ gap, leak, a, b, id: worst.id });
      }
    }
    return grid;
  }
  function metricsCsv(s, c) {
    const out = [
      [
        "record_id",
        "channel",
        "reader",
        "method",
        "threshold",
        "unit",
        "hold_us",
        "dt_us",
        "n",
        "status",
        "flags",
        "events_ref",
        "on_time",
        "extras",
        "missed_unmatched",
        "late",
        "held",
        "alarms",
        "max_decision_lag_us",
        "wakes",
        "stage1",
        "stage2",
        "analog_uJ",
        "sample_uJ",
        "buffer_uJ",
        "gate_uJ",
        "cpu_uJ",
        "wakes_uJ",
        "idle_uJ",
        "calibration_uJ",
        "estimated_total_uJ",
        "duration_us",
        "span_us",
        "front_ops",
        "cpu_cycles",
        "buffer_bytes",
        "peak_jobs",
        "reads",
        "writes",
      ],
    ];
    for (const r of s.list)
      for (let k of ["a", "b"]) {
        const x = r[k],
          g = x.result,
          y = x.stats,
          v = x.energy.parts,
          t = k === "a" ? r.ta : r.tb;
        out.push([
          r.id,
          t.channel,
          k.toUpperCase(),
          c[k].method,
          c[k].threshold,
          t.unit,
          c[k].hold,
          t.dt,
          t.values.length,
          g.status,
          g.flags.join("|"),
          g.direct,
          g.tp,
          g.fp,
          g.fn,
          g.late,
          g.held,
          g.alarms,
          y.peakLag,
          y.wakes,
          y.stage1,
          y.stage2,
          v.front + v.conditioning + v.extra,
          v.adc,
          v.storage,
          v.gate,
          v.compute,
          v.wake,
          v.idle,
          v.calibration,
          x.energy.total,
          y.duration,
          y.span,
          y.ops,
          y.cycles,
          y.bytes,
          y.peakQueue,
          y.reads,
          y.writes,
        ]);
      }
    return T.csv(out);
  }
  function eventsCsv(s) {
    const out = [
      [
        "record_id",
        "reader",
        "event",
        "estimate_us",
        "decision_us",
        "delay_from_trigger_us",
        "score",
        "ref_id",
        "reference_us",
        "within_deadline",
        "status",
        "wake",
        "stage1_ready_us",
        "cpu_start_us",
        "queue_wait_us",
        "in_flight",
        "transferred_words",
      ],
    ];
    for (const r of s.list)
      for (let k of ["a", "b"]) {
        const x = r[k],
          g = x.result;
        const matches = new Map(g.matches?.map((m) => [m.hit, m]));
        for (const h of x.hits) {
          const m = matches.get(h);
          out.push([
            r.id,
            k.toUpperCase(),
            h.state,
            h.at,
            h.decision,
            h.decision - h.at,
            h.value,
            m?.event.id,
            m?.event.at,
            m ? +m.valid : null,
            m
              ? m.valid
                ? "matched"
                : "late"
              : !g.graded
                ? g.status
                : h.state === "hit"
                  ? "extra"
                  : h.state,
            +h.wake,
            h.release,
            h.begin,
            h.begin - h.release - (h.wake ? h.begin - h.release : 0),
            h.queued,
            h.transfer,
          ]);
        }
        if (g.graded)
          for (const e of g.misses)
            out.push([
              r.id,
              k.toUpperCase(),
              "miss",
              null,
              null,
              null,
              null,
              e.id,
              e.at,
              0,
              "miss",
              null,
              null,
              null,
              null,
              null,
              null,
            ]);
      }
    return T.csv(out);
  }
  function sweepCSV(arr) {
    const header = [
      "method",
      "threshold",
      "all",
      "count",
      "exact",
      "rate",
      "direct",
      "fp",
      "miss",
      "late",
      "held",
      "p95",
      "alarms",
      "mean",
      "wakes",
      "energy",
      "saturation",
      "loss",
    ];
    const labelled = new Set(["exact", "direct", "fp", "miss", "late"]);
    return T.csv([
      header,
      ...arr.map((r) =>
        header.map((k) => (!r.count && labelled.has(k) ? null : r[k])),
      ),
    ]);
  }
  function matrixCSV(arr) {
    const head = [
      "gap_us",
      "leak_pct",
      "id",
      "reader",
      "all",
      "exact",
      "fp",
      "miss",
      "held",
      "late",
      "mean_uJ",
    ];
    return T.csv([
      head,
      ...arr.flatMap((r) =>
        ["a", "b"].map((k) => [
          r.gap,
          r.leak,
          r.id,
          k,
          r[k].all,
          r[k].exact,
          r[k].fp,
          r[k].miss,
          r[k].held,
          r[k].late,
          r[k].mean,
        ]),
      ),
    ]);
  }
  Object.assign(T, {
    TYPES,
    GAPS,
    reduce,
    sweep,
    rankScan,
    scan,
    matrix,
    metricsCsv,
    eventsCsv,
    sweepCSV,
    matrixCSV,
  });
})(globalThis.ILTouch);
