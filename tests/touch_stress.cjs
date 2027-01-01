"use strict";
// Non-evaluation software checks. Values are chosen for coverage, never for tuning.
const assert = require("node:assert/strict");
const fs = require("node:fs"),
  zlib = require("node:zlib"),
  path = require("node:path");
const T = require("../src/iltouch/node.cjs");
const empty = () =>
  Object.fromEntries(Object.keys(T.batchLimits).map((k) => [k, null]));
const meta = { band: 120000, uncertainty: 0, clip: 3 };
const config = T.sample();
const reject = (code) => (e) => e.code === code;
const close = (x, y, d = 1e-8) =>
  assert(
    Math.abs(x - y) < d * Math.max(1, Math.abs(x), Math.abs(y)),
    String([x, y]),
  );
function stress() {
  let n = 0,
    emitted = 0;
  const rng = T.random(94701);
  const choice = (a) => a[Math.floor(rng.uniform() * a.length)];
  for (let i = 0; i < 1800; i++) {
    const dt = choice([0.25, 1, 5, 100, 1000]);
    const size = 10 + Math.floor(rng.uniform() * 440),
      base = Math.floor(rng.uniform() * 6);
    const gate = {
      method: T.TYPES[i % 3],
      polarity: choice(["positive", "negative", "absolute"]),
      threshold: choice([0.1, 0.7, 1, 2]),
      hold: choice([0, dt, 7 * dt, 1e4]),
      debounce: choice([1, 2, 3, 10]),
    };
    const cost = {
      ...config.cost,
      wakeTime: choice([0, 2, 80, 6000]),
      clock: choice([0.1, 1, 80, 1200]),
      recheck: choice([0, 30, 70000]),
    };
    const start = choice([-50000, 0, 1e7]);
    const values = Array.from({ length: size }, () => rng.normal());
    const one = T.read(values, start, dt, base, gate, cost, true);
    const at = base + 1 + Math.floor(rng.uniform() * (size - base - 1));
    const prefix = T.read(
      values.slice(0, at),
      start,
      dt,
      base,
      gate,
      cost,
      true,
    );
    assert.deepEqual(prefix.score, one.score.slice(0, at));
    const before = (x) => x.hits.filter((h) => h.ready < start + (at - 1) * dt);
    assert.deepEqual(before(prefix), before(one));
    let busy = -Infinity,
      wakes = 0,
      jobs = [],
      peak = 0,
      cycles = 0;
    for (const h of one.hits) {
      assert(
        h.at <= h.release && h.release <= h.begin && h.decision >= h.ready,
      );
      const second = !!h.second;
      const wake = h.release > busy;
      assert.equal(h.wake, wake);
      wakes += +wake;
      const first = gate.method === "cascade" ? 120 : 28,
        extra = second ? 640 + cost.recheck : 0;
      cycles += first + extra;
      const time = Math.max(h.release, busy) + (wake ? cost.wakeTime : 0);
      close(time, h.begin);
      busy = Math.max(h.ready, time + first / cost.clock) + extra / cost.clock;
      close(busy, h.decision);
      jobs = jobs.filter((end) => end > h.release);
      jobs.push(busy);
      peak = Math.max(peak, jobs.length);
      assert.equal(h.queued, jobs.length);
      emitted++;
    }
    const s = one.stats;
    assert.equal(s.cycles, cycles);
    assert.equal(s.wakes, wakes);
    assert.equal(s.peakQueue, peak);
    const e = T.budget(s, cost, false);
    assert(Number.isFinite(e.total) && e.total >= 0);
    close(
      T.budget(s, { ...cost, wake: cost.wake + 1 }, false).total - e.total,
      wakes,
    );
    const t0 = start + dt * (base + 2);
    const ref = [
      { kind: "direct", at: t0 },
      { kind: "direct", at: t0 + dt * 5 },
    ];
    const g = T.grade({ clipped: 0, labels: ref }, one, {
      ...config,
      deadline: 100,
      tolerance: 10,
    });
    assert.equal(g.fn + g.tp + g.late, 2);
    assert.equal(
      g.fp + g.tp + g.late,
      one.hits.filter((h) => h.state === "hit").length,
    );
    n++;
  }
  console.log(
    "PASS",
    n,
    "stream prefixes, matching, charge and independent queues with",
    emitted,
    "triggers",
  );
}
function physical() {
  let n = 0;
  for (let dt of [0.25, 0.5, 1, 2])
    for (let coupling of [0, 100])
      for (let damping of [0.03, 0.95])
        for (let select of [0, 1])
          for (let off of [false, true]) {
            const c = T.sample();
            Object.assign(c.source, {
              dt,
              runs: 1,
              gap: select ? 20 : 500,
              width: select ? 40 : 3,
              bits: select ? 6 : 20,
              temp: off ? 0 : 500,
              noise: off ? 0 : 0.5,
              clip: select ? 0.01 : 100,
              force: select ? 1 : 1000,
              bw: select ? 1 : Math.min(500, 500 / dt),
            });
            Object.assign(c.sensorA, {
              coupling,
              damping,
              mass: select ? 0.1 : 10,
              stiffness: select ? 500 : 5,
            });
            const s = T.study(c);
            for (const r of s.list) {
              assert(
                r.ta.values.every(
                  (v) =>
                    Number.isFinite(v) && Math.abs(v) <= c.source.clip + 1e-12,
                ),
              );
              assert(r.ta.dt === dt);
              assert.equal(
                Array.from(r.ta.values).filter(
                  (x) => Math.abs(x) >= c.source.clip,
                ).length,
                r.ta.clipped,
              );
              n++;
            }
            assert.deepEqual(s.list[6].ta.values, s.list[7].ta.values);
            assert.deepEqual(s.list[6].a.hits, s.list[7].a.hits);
            const e = T.evidence(s, c).trim().split("\r\n");
            assert.equal(+e[1].split(",")[7], c.source.clip);
          }
  console.log(
    "PASS",
    n,
    "sensor boundary traces, clipping metadata and identical-input controls",
  );
}
async function batch() {
  const x = (name, v = 1, unit = "nm", step = 1) => ({
    name,
    text:
      T.SIGNAL +
      "\n" +
      Array.from({ length: 80 }, (_, i) =>
        ["A", i * step, "c", i === 10 ? v : 0, unit].join(","),
      ).join("\n"),
  });
  const y = (name) => ({ name, text: T.EVENTS + "\nA,e,10,direct\n" });
  const p = [
    x("C1.csv"),
    y("C1.events.csv"),
    x("C2.csv"),
    x("SHORT.csv", 0.25, "nm", 2),
    x("not-N.csv", 1, "N"),
    { name: "=cmd.csv", text: "something" },
    { name: "corrupt.json", text: "{" },
  ];
  const v = await T.batchReview(config, p, empty(), meta);
  assert.deepEqual(
    [v.complete, v.held, v.rows.length, v.records, v.unscored],
    [3, 3, 6, 3, 2],
  );
  assert.equal(v.rows.filter((r) => r.peer === 1).length, 2);
  assert(
    v.rows.find((r) => r.name === "SHORT.csv").issues.includes("interval"),
  );
  const unscored = v.rows.find((x) => x.name === "C2.csv");
  const wide = T.sweepCSV(T.scan(unscored.c, 0.01, 0.7, 3))
    .trim()
    .split("\r\n");
  const [head, ...data] = wide.map((line) => T.cells(line, 1));
  for (const k of [
    "direct",
    "exact",
    "rate",
    "fp",
    "late",
    "miss",
    "loss",
    "p95",
  ])
    assert(
      data.every((row) => row[head.indexOf(k)] === ""),
      k,
    );
  const csv = T.batchCSV(v);
  assert(csv.includes("'=cmd.csv"));
  for (const line of csv.trim().split("\r\n"))
    assert.equal(T.cells(line, 1).length, 32);
  await assert.rejects(
    () => T.batchReview(config, [y("x.events.csv")], empty(), meta),
    reject("orphan"),
  );
  await assert.rejects(
    () => T.batchReview(config, [x("x.csv"), x("X.csv")], empty(), meta),
    reject("duplicate"),
  );
  await assert.rejects(
    () => T.batchReview(config, [x("x.csv")], { ...empty(), minPct: -1 }, meta),
    reject("range"),
  );
  const good = { ...config, b: config.a, a: { ...config.b, threshold: 0.1 } };
  const candidate = await T.batchReview(
    good,
    [x("G.csv"), y("G.events.csv")],
    empty(),
    meta,
  );
  const a = candidate.rows[0];
  assert.deepEqual(a.issues, []);
  assert.equal(a.b.rate, 1);
  const strict = await T.batchReview(
    good,
    [x("G.csv"), y("G.events.csv")],
    { ...empty(), maxEnergy: 0 },
    meta,
  );
  assert.deepEqual(strict.rows[0].issues, ["maxEnergy"]);
  const rows = Array.from({ length: 60 }, (_, i) => [
    x(i + ".csv", 0.4 + i / 200),
    y(i + ".events.csv"),
  ]).flat();
  const many = await T.batchReview(good, rows, empty(), meta);
  assert.equal(many.complete, 60);
  assert.equal(many.rows.filter((x) => x.peer).length, 0);
  assert.equal(many.held, 0);
  const restored = await Promise.all(
    many.rows.map(async (x, i) => ({
      name: i + ".json",
      text: await T.save(x.c, { ...x.view, lang: "en" }),
    })),
  );
  const repeat = await T.batchReview(good, restored, empty(), meta);
  assert.deepEqual(
    repeat.rows.map((r) => r.b),
    many.rows.map((r) => r.b),
  );
  console.log(
    "PASS 60 studies and 60 references, transfer, limits, overlap, bad inputs, consistent CSV and replay",
  );
}

async function windows() {
  const zip = path.join(__dirname, "data/touch/IntelliMan-windows.csv.gz");
  const source = zlib.gunzipSync(fs.readFileSync(zip)).toString("utf8");
  assert.equal(
    await T.sha(source),
    "67a7e1575237ac528800aba6a69c81558f8b56b130e758de079d288b1053eaae",
  );
  const w = await T.windows(source);
  assert.deepEqual(
    w.summaries.map((a) => a.correct),
    [80, 77, 107],
  );
  const test = source
    .split("\n")
    .filter((s, i) => !i || s.includes(",test,"))
    .join("\n");
  const file = await T.manifest(w.p);
  const blank = test.replaceAll(/,(?:slip|release|contact),/g, ",,");
  const blind = await T.windows(blank, file);
  assert(blind.summaries.every((t) => t.balanced === null && t.total === 0));
  assert.deepEqual(
    blind.summaries.map((t) => t.predictions),
    w.summaries.map((t) => t.predictions),
  );
  const first = source
    .split("\n")
    .filter((s, i) => !i || s.startsWith("w0001,"))
    .join("\n");
  await assert.rejects(
    () => T.windows(first.replaceAll("g001,train", "g600,test"), file),
    reject("leak"),
  );
  await assert.rejects(
    () => T.windows(test.replaceAll("g101", "g001"), file),
    reject("leak"),
  );
  await assert.rejects(
    () => T.windows(test.replace("sensor_8", "sensor_1"), file),
    reject("header"),
  );
  await assert.rejects(
    () => T.windows(test.replace("sensor_8", "sensor_9"), file),
    reject("equalWindows"),
  );
  await assert.rejects(() => T.windows(source, file), reject("externalModel"));
  await assert.rejects(
    () => T.windows(source.replace(",test,", ",fold1,")),
    reject("split"),
  );
  await assert.rejects(
    () => T.windows(source.replace("w0001", "=test")),
    reject("identifier"),
  );
  await assert.rejects(
    () => T.windows(source.replace("train,contact,0,", "train,contact,1000,")),
    reject("grid"),
  );
  const names = source.replaceAll(
    /g(\d+),(?:train|test),/g,
    (_, n) => "g" + n + ",fold" + (1 + Math.floor((+n - 1) / 16)) + ",",
  );
  const cv = await T.windows(names);
  assert.equal(cv.folds.length, 10);
  assert.equal(cv.test.length, 420);
  assert.equal(new Set(cv.test.map((x) => x.id)).size, 420);
  for (const r of cv.summaries) assert.equal(r.total, 420);
  console.log(
    "PASS strict input, fixed blind replay, no cross-group reuse, 10-fold coverage",
  );
}

function preciseCSV() {
  const n = 25000;
  for (const dt of [1 / 3, 1 / 7, Math.PI / 10, 1e-3, 1.01]) {
    const prefix =
      T.SIGNAL +
      "\n" +
      Array.from(
        { length: n },
        (_, i) => "r," + i * dt + ",x," + (i % 7) + ",nm",
      ).join("\n");
    const original = T.toData(prefix).data.traces[0];
    const file = T.makeInputs({ list: [{ ta: original }] }, false);
    const after = T.toData(file["signal.csv"]).data.traces[0];
    assert.deepEqual(original, after);
  }
  const long = {
    id: "긴".repeat(80),
    channel: "길".repeat(80),
    unit: "nm",
    start: 0,
    dt: 1,
    values: Array(73000).fill(0),
    labels: [{ id: "event", kind: "direct", at: 20 }],
  };
  const data = T.makeInputs({ list: [{ ta: long }] }, false);
  assert(data["identifiers.csv"].includes(long.id));
  const round = T.toData(data["signal.csv"], data["events-reference.csv"]).data
    .traces[0];
  assert.deepEqual(round.values, long.values);
  assert.deepEqual(round.labels, long.labels);
  assert.equal(long.id, "긴".repeat(80));
  const many = Array.from({ length: 130 }, (_, i) => ({
    ta: { ...long, id: "r" + i, channel: "x", values: Array(4000).fill(i) },
  }));
  const papers = T.makeInputs({ list: many }, false);
  let count = 0;
  for (const [name, csv] of Object.entries(papers)) {
    if (!name.startsWith("signal")) continue;
    assert(Buffer.byteLength(csv) <= T.MAX_FILE);
    const v = T.toData(csv, papers[name.replace("signal", "events-reference")]);
    count += v.data.traces.length;
  }
  assert.equal(count, many.length);
  console.log(
    "PASS 125,000 fractional-time rows, oversize labels and 520,000 split samples",
  );
}
(async () => {
  preciseCSV();
  stress();
  physical();
  await batch();
  await windows();
})().catch((x) => {
  console.error(x);
  process.exitCode = 1;
});
