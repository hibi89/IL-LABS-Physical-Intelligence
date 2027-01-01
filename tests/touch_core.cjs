"use strict";
const assert = require("node:assert/strict");
const T = require("../src/iltouch/node.cjs");
async function test() {
  const close = (a, b, eps = 1e-8) =>
    assert(Math.abs(a - b) < eps, a + " != " + b);
  const reject = (fn, code) => assert.throws(fn, (e) => e.code === code);
  for (let mode of ["impact", "slip"]) {
    let c = T.sample(mode),
      s = T.study(c),
      r = T.study(T.clone(c));
    assert.deepEqual(s.a, r.a);
    assert.deepEqual(s.b, r.b);
    for (const row of s.list) {
      assert.equal(row.ta, row.tb);
      for (let k of ["a", "b"]) {
        let t = row[k],
          g = t.result;
        assert.equal(g.direct, g.tp + g.fn + g.late);
        assert.equal(g.alarms, g.tp + g.late + g.fp);
        assert(
          t.hits.every(
            (h, i) =>
              h.decision >= h.ready &&
              h.ready >= h.at &&
              (!i || h.at > t.hits[i - 1].at),
          ),
        );
        assert(t.energy.total > 0);
      }
    }
    let csv = T.tracesCSV(s),
      labels = T.labelsCSV(s);
    let data = T.toData(csv, labels, {
      band: mode === "impact" ? 180000 : 80,
      clip: mode === "impact" ? 3 : null,
      uncertainty: 0,
    });
    let back = { ...c, ...data },
      same = T.study(back);
    assert.deepEqual(s.a, same.a);
    assert.deepEqual(s.b, same.b);
    let v = { index: 0, start: 2, end: 90, cursor: 75, lang: "ko" };
    const json = await T.save(back, v);
    const restored = await T.restore(json);
    assert.deepEqual(restored.view, v);
    assert.deepEqual(T.study(restored.config).b, s.b);
    await assert.rejects(
      T.restore(json.replace('"seed":7', '"seed":10')),
      /hash/,
    );
    let raw = T.study({ ...c, ...T.toData(csv) });
    assert.equal(raw.b.count, 0);
    assert.equal(raw.b.rate, null);
    assert.equal(T.study({ ...c, ...T.toData(csv, labels) }).a.count, 0);
    let alt = T.toData(csv, labels, {
      band: mode === "impact" ? 180000 : 80,
      uncertainty: 0,
    });
    alt.data.traces[0].labels = [];
    assert.deepEqual(T.study({ ...c, ...alt }).b.stats, s.b.stats);
    let hold = T.study({ ...c, cost: { ...c.cost, wakeTime: 4e4 } });
    if (mode === "impact") assert(hold.a.late > 0);
    let res = T.metricsCsv(s, c);
    assert.equal(res.trim().split(/\r\n/).length, s.list.length * 2 + 1);
    assert(T.eventsCsv(s).includes("decision_us"));
  }
  let c = T.sample(),
    s = T.study(c);
  for (let i = 0; i < c.source.runs; i++) {
    let d = s.list[i * 8 + 6],
      e = s.list[i * 8 + 7];
    assert.deepEqual(d.ta.values, e.ta.values);
    assert.deepEqual(d.a.hits, e.a.hits);
    assert.deepEqual(d.b.hits, e.b.hits);
    assert(!(d.b.result.status === "ok" && e.b.result.status === "ok"));
  }
  const c2 = T.clone(c);
  c2.changeSensor = true;
  let sensor = T.study(c2);
  for (let x of sensor.list) assert.deepEqual(x.ta, x.tb);
  c2.sensorB.leak = 0;
  sensor = T.study(c2);
  assert.notDeepEqual(sensor.list[1].ta.values, sensor.list[1].tb.values);
  assert.deepEqual(sensor.list[3].ta.values, sensor.list[3].tb.values);
  const h = T.SIGNAL + "\n",
    sig =
      h +
      Array.from(
        { length: 20 },
        (_, i) => "검사-1," + i + ",x," + i + ",nm",
      ).join("\n");
  function bad(old, v, code) {
    reject(() => T.toData(sig.replace(old, v)), code);
  }
  bad(",7,x", ",8,x", "grid");
  bad("x,5,nm", "y,5,nm", "channel");
  bad("x,5,nm", "x,,nm", "number");
  bad("x,2,nm", "x,Infinity,nm", "number");
  bad("nm", "m/s", "unit");
  bad("검사-1", "=1+2", "identifier");
  bad(",7,x", ",7.7,x", "grid");
  reject(() => T.toData(sig, T.EVENTS + "\nz,1,2,direct"), "unknown");
  reject(
    () => T.toData(sig, T.EVENTS + "\n검사-1,e,9,direct\n검사-1,e,10,direct"),
    "duplicate",
  );
  reject(() => T.toData(sig, T.EVENTS + "\n검사-1,e,9,slip"), "label");
  reject(() => T.toData(T.GRIP + "\nb,2,3,1,2,0"), "header");
  let grip = T.gripFile(T.GRIP + "\nBox-A,0.5,0.4,400,38,2");
  T.checkGrip(grip[0]);
  assert.equal(grip[0].mu, 0.4);
  let y = T.toData(
    "ms;position\n" +
      Array.from({ length: 30 }, (_, i) => [i / 1000, i / 100].join(";")).join(
        "\n",
      ),
    "",
    {
      map: {
        sep: ";",
        tcol: 0,
        ycol: 1,
        idcol: -1,
        mult: 1000,
        kind: "nm",
        scale: 1000,
        channel: "A",
      },
    },
  );
  assert.equal(y.data.traces[0].dt, 1);
  assert.equal(y.data.traces[0].values[5], 50);
  reject(() => T.study({ ...c, cost: { ...c.cost, clock: 0 } }), "range");
  reject(() => T.study({ ...c, a: { ...c.a, threshold: NaN } }), "range");
  reject(() => T.study({ ...c, source: { ...c.source, runs: 41 } }), "integer");
  reject(() => T.study({ ...c, base: 2000 }), "baseline");
  assert.deepEqual(T.csv([["=cmd", "-x", -5]]), "'=cmd,'-x,-5\r\n");
  for (let method of T.TYPES) {
    let trace = s.list[0].ta;
    let detector = { ...c.a, method };
    let f = (t) => T.read(t, trace.start, trace.dt, 0, detector, c.cost, true);
    let full = f(trace.values);
    for (let i of [15, 62, 65, 71, 121, 187, 197, 389, 420]) {
      const part = f(trace.values.slice(0, i));
      assert.deepEqual(part.score, full.score.slice(0, i));
      assert.deepEqual(
        part.hits.filter((x) => x.ready < i),
        full.hits.filter((x) => x.ready < i),
      );
    }
  }
  let r = T.read(
    [0, 1, 0, 1, 0, 1, 0],
    0,
    1,
    0,
    T.gate("edge", 0.2, 0),
    c.cost,
  );
  assert.equal(r.stats.wakes, 1);
  assert.equal(r.hits.length, 3);
  assert.equal(
    T.read([0, 1, 0, 1, 0, 1, 0], 0, 1, 0, T.gate("edge", 0.2, 5), c.cost).hits
      .length,
    1,
  );
  let q = T.grade({ labels: [{ kind: "direct", at: 1 }], clipped: 0 }, r, c);
  assert.equal(q.fp, 2);
  assert.equal(q.tp, 1);
  assert.equal(q.fn, 0);
  let budget = T.budget(r.stats, c.cost, false);
  close(
    T.budget(r.stats, { ...c.cost, wake: 1.5 }, false).total - budget.total,
    1,
  );
  let sc = T.scan(c, 0.1, 0.55);
  assert.equal(sc.length, 33);
  assert(sc[0].loss <= sc[sc.length - 1].loss);
  let map = T.matrix(c);
  assert.equal(map.length, 45);
  assert(map.every((r) => r.a.all === 16 && r.b.all === 16));
  console.log(
    "TOUCH core: blind/labelled, modes, timing, budget, sensors, projects, CSV and scans passed",
  );
}
test().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
