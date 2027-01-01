"use strict";
// Frozen comparison on paired, labelled synthetic data. No labels enter T.read.
const T = require("./node.cjs");
const fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict"),
  crypto = require("node:crypto");
const file = path.resolve(__dirname, "../../configs/touch01.json");
const cfg = JSON.parse(fs.readFileSync(file, "utf8").replace(/^\ufeff/, ""));
const sha = (parts) => {
  const h = crypto.createHash("sha256");
  for (const s of parts) h.update(s);
  return h.digest("hex");
};
const fingerprint = () =>
  sha(
    [
      file,
      ...[
        "settings.js",
        "physics.js",
        "reader.js",
        "study.js",
        "trial.cjs",
      ].map((x) => path.join(__dirname, x)),
    ].map((f) => fs.readFileSync(f, "utf8").replace(/\r\n/g, "\n")),
  );
const modes = ["impact", "slip"];
assert.equal(T.ENGINE, cfg.engine);
function* scenario(mode, master, stress = false) {
  const c = T.sample(mode),
    d = cfg[mode];
  assert.deepEqual(c.cost, cfg.cost);
  assert.equal(c.tolerance, d.tolerance);
  assert.equal(c.deadline, d.deadline);
  if (mode === "impact") {
    Object.assign(c.source, d.source);
    Object.assign(c.sensorA, d.sensor);
    for (const [a, force] of d.force.entries())
      for (const [b, temp] of d.temp.entries())
        for (const [k, gap] of d.gap.entries()) {
          const seed = master + (a * 3 + b) * 20000000 + k * 1000000;
          Object.assign(c.source, { seed, force, temp, gap });
          for (const leak of stress ? [100] : d.leak)
            for (const coupling of stress ? [2] : d.coupling) {
              Object.assign(c.sensorA, { coupling, leak });
              T.validate(c);
              for (let rep = 0; rep < d.repeats; rep++) {
                let prev = null;
                for (const type of stress ? d.stress : d.primary) {
                  const t = T.impactTrace(c, c.sensorA, type, rep);
                  if (type === "twinE") assert.deepEqual(t.values, prev.values);
                  prev = t;
                  yield {
                    t,
                    c,
                    condition: { force, temp, gap, leak, coupling },
                    seed,
                  };
                }
              }
            }
        }
  } else {
    Object.assign(c.slip, d.source);
    let group = 0;
    for (const friction of d.friction)
      for (const noise of d.noise)
        for (const common of d.common)
          for (const points of d.points)
            for (const delay of d.delay) {
              const seed = master + 200000000 + group++ * 1000000;
              c.source.seed = seed;
              const condition = { friction, noise, common, points, delay };
              Object.assign(c.slip, condition);
              T.validate(c);
              for (let rep = 0; rep < d.repeats; rep++)
                for (const type of d.primary)
                  yield { c, t: T.slipTrace(c, type, rep), condition, seed };
            }
  }
}
function candidates(mode) {
  const d = cfg[mode];
  return cfg.methods.flatMap((method) =>
    d.debounce.flatMap((debounce) =>
      d.threshold.map((threshold) => ({
        ...T.gate(method, threshold, d.hold),
        debounce,
      })),
    ),
  );
}
function select(a, b) {
  return (
    a.loss - b.loss ||
    b.exact - a.exact ||
    a.miss - b.miss ||
    a.energy - b.energy ||
    a.threshold - b.threshold ||
    a.debounce - b.debounce ||
    cfg.methods.indexOf(a.method) - cfg.methods.indexOf(b.method)
  );
}
const fields = [
  "tp",
  "fp",
  "fn",
  "late",
  "held",
  "direct",
  "second",
  "recontact",
  "fake",
  "badEcho",
  "quiet",
];
function record(t, test, gate) {
  const x = T.one(t, { ...test, b: gate }, "b");
  const r = x.result;
  assert.ok(r.graded);
  assert.equal(r.direct, r.tp + r.late + r.fn);
  assert.equal(r.alarms, r.tp + r.fp + r.late);
  return x;
}
function box(mode, key, id, gate) {
  return {
    mode,
    key,
    id,
    ...gate,
    n: 0,
    exact: 0,
    fp: 0,
    fn: 0,
    late: 0,
    miss: 0,
    held: 0,
    holdRecords: 0,
    saturated: 0,
    tp: 0,
    direct: 0,
    second: 0,
    recontact: 0,
    fake: 0,
    badEcho: 0,
    quiet: 0,
    quietFP: 0,
    loss: 0,
    wakes: 0,
    cycles: 0,
    ops: 0,
    maxBuffer: 0,
    maxJobs: 0,
    energy: 0,
    span: 0,
    times: [],
    onlyReader: 0,
    onlyA: 0,
  };
}
function fold(b, x, base) {
  const r = x.result;
  b.n++;
  b.exact += +(r.status === "ok");
  b.saturated += +r.flags.includes("clip");
  b.onlyReader += +(r.status === "ok" && !base);
  b.onlyA += +(r.status !== "ok" && base);
  for (let key of fields) b[key] += +r[key];
  b.holdRecords += +(r.held > 0);
  b.quietFP += +(r.quiet && r.fp > 0);
  b.miss += r.fn + r.late;
  b.loss += r.fp + r.fn + r.late + r.held;
  const s = x.stats;
  b.wakes += s.wakes;
  b.cycles += s.cycles;
  b.ops += s.ops;
  b.maxBuffer = Math.max(b.maxBuffer, s.bytes);
  b.maxJobs = Math.max(b.maxJobs, s.peakQueue);
  b.energy += x.energy.total;
  b.span += s.span;
  b.times.push(...r.latencies);
}
function finish(b) {
  const { times, ...other } = b;
  times.sort((a, b) => a - b);
  const rate = b.exact / b.n,
    [lo, hi] = T.interval(b.n, b.exact),
    p50 = T.quantile(times, 0.5),
    p95 = T.quantile(times, 0.95);
  let out = {
    ...other,
    rate,
    lo,
    hi,
    p50,
    p95,
    mean: b.energy / b.n,
    power: (b.energy * 1e6) / b.span,
  };
  for (let u of cfg.wakeEnergySensitivity)
    out["mean_at_" + u] = (b.energy + (u - cfg.cost.wake) * b.wakes) / b.n;
  return out;
}
function group(
  mode,
  seed,
  readers,
  full = false,
  stress = false,
  audit = null,
) {
  const boxes = new Map();
  const acc = (key, id, g) => {
    const k = key + " " + id;
    if (!boxes.has(k)) boxes.set(k, box(mode, key, id, g));
    return boxes.get(k);
  };
  let inputs = 0,
    checksum = crypto.createHash("sha256");
  for (let { t, c, condition, seed: sub } of scenario(mode, seed, stress)) {
    inputs++;
    checksum.update(
      JSON.stringify([condition, sub, t.id, t.labels, t.clipped]),
    );
    checksum.update(new Uint8Array(t.values.buffer));
    const key = stress ? String(seed) + "/stress" : String(seed);
    const keys = [key];
    if (full) {
      keys.push(key + "/type=" + t.type);
      if (!stress) {
        for (let [k, v] of Object.entries(condition))
          keys.push(key + "/" + k + "=" + v);
        if (mode === "impact")
          keys.push(key + "/gap=" + condition.gap + "/leak=" + condition.leak);
      }
    }
    let base = false;
    for (let [id, gate] of readers) {
      const x = record(t, c, gate);
      if (id === "defaultA") base = x.result.status === "ok";
      for (const k of keys) fold(acc(k, id, gate), x, base);
      if (audit) {
        const r = x.result;
        audits(audit, [
          mode,
          seed,
          key,
          sub,
          JSON.stringify(condition),
          t.id,
          id,
          r.status,
          r.fp,
          r.fn,
          r.late,
          r.held,
          r.tp,
          x.stats.wakes,
          x.energy.total,
        ]);
      }
    }
  }
  return {
    inputs,
    checksum: checksum.digest("hex"),
    rows: [...boxes.values()].map(finish),
  };
}
function audits(a, row) {
  a.buf.push(row);
  if (a.buf.length > 2500) {
    fs.writeSync(a.fd, T.csv(a.buf));
    a.buf = [];
  }
}

function main() {
  const [stage, dir, locked, ledger] = process.argv.slice(2);
  if (!["development", "selection", "final"].includes(stage) || !dir)
    throw Error(
      "node trial.cjs development|selection|final out [locked.json] [audit.csv]",
    );
  fs.mkdirSync(dir, { recursive: true });
  const digest = fingerprint(),
    summary = { stage, digest, inputs: {}, selected: {} };
  const lock =
    stage === "final" ? JSON.parse(fs.readFileSync(locked, "utf8")) : null;
  if (lock) {
    assert.equal(lock.stage, "selection");
    assert.equal(lock.digest, digest);
  }
  const audit = ledger
    ? {
        fd: fs.openSync(ledger, "w"),
        buf: [
          [
            "mode",
            "master",
            "set",
            "seed",
            "params",
            "trace",
            "reader",
            "status",
            "fp",
            "fn",
            "late",
            "held",
            "tp",
            "wakes",
            "energy_uJ",
          ],
        ],
      }
    : null;
  const rows = [];
  for (const mode of modes) {
    const c = T.sample(mode),
      fixed = [
        ["defaultA", c.a],
        ["defaultB", c.b],
      ];
    let readers =
      stage === "selection"
        ? [...fixed, ...candidates(mode).map((g, i) => ["opt" + i, g])]
        : lock
          ? [...fixed, ...cfg.methods.map((m) => [m, lock.selected[mode][m]])]
          : fixed;
    for (const seed of cfg[stage]) {
      for (const stress of mode === "impact" && stage !== "selection"
        ? [false, true]
        : [false]) {
        let t = performance.now();
        const x = group(mode, seed, readers, !!lock, stress, audit);
        const label = mode + "-" + seed + (stress ? "-stress" : "");
        rows.push(...x.rows);
        summary.inputs[label] = { n: x.inputs, sha256: x.checksum };
        console.log(
          label,
          x.inputs,
          "signals",
          readers.length,
          "readers",
          ((performance.now() - t) / 1000).toFixed(2),
          "s",
        );
        if (stage === "selection") {
          let out = {};
          const all = x.rows.filter((r) => r.id.startsWith("opt")).sort(select);
          for (let m of cfg.methods) {
            let { method, threshold, hold, debounce, polarity } = all.find(
              (r) => r.method === m,
            );
            out[m] = { method, threshold, hold, debounce, polarity };
          }
          out.preferred = all[0].method;
          summary.selected[mode] = out;
          console.log(JSON.stringify(out));
        }
      }
    }
  }
  if (audit) {
    if (audit.buf.length) fs.writeSync(audit.fd, T.csv(audit.buf));
    fs.closeSync(audit.fd);
  }
  const keys = Object.keys(rows[0]);
  fs.writeFileSync(
    path.join(dir, stage + ".csv"),
    T.csv([keys, ...rows.map((r) => keys.map((k) => r[k]))]).replaceAll(
      "\r\n",
      "\n",
    ),
  );
  fs.writeFileSync(
    path.join(dir, stage + ".json"),
    JSON.stringify(summary, null, 2) + "\n",
  );
}
if (require.main === module) main();
module.exports = { scenario, select, candidates, record, fingerprint };
