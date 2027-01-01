const assert = require("node:assert/strict"),
  { envelope, reserve } = require("../src/ilgrip/model.js"),
  { screenItems, batchHeader } = require("../src/ilgrip/data.js");
const p = {
  mass: 0.5,
  mu: 0.4,
  area: 400,
  cap: 38,
  force: 15,
  max: 50,
  speed: 0.25,
  acc: 2,
  travel: 12,
  seed: 11601,
};
const rows = Array.from(
  { length: 5000 },
  (_, i) => "item" + i + ",0.5,0.4,400,38,2",
);
const csv = [batchHeader, ...rows].join("\n");
const start = performance.now();
const b = screenItems(csv, p);
console.log("5000 item ms", performance.now() - start);
assert.equal(b.first, 20.4);
assert.equal(b.last, 28.9);
assert.equal(b.count, 5000);
assert.throws(() => screenItems(csv + "\n" + rows[0], p));
assert.throws(() =>
  screenItems(batchHeader + "\n" + rows[0] + "\n" + rows[0], p),
);
assert.throws(() => screenItems(batchHeader + "\n=" + rows[0], p));
let seed = 20411;
const rnd = () =>
  (seed = (Math.imul(1664525, seed) + 1013904223) >>> 0) / 4294967296;
let passed = 0;
for (let i = 0; i < 2000; i++) {
  const q = {
    ...p,
    step: Math.floor(1 + rnd() * 150) / 100,
    max: 20 + 100 * rnd(),
    mu: 0.1 + 0.8 * rnd(),
    mass: 0.03 + rnd(),
    acc: 0.5 + 7 * rnd(),
    initial: 20 + rnd() * 80,
    dm: 10 * rnd(),
    du: 30 * rnd(),
    df: 20 * rnd(),
    gain: 0.5 + rnd(),
    area: 100 + 1000 * rnd(),
    cap: 10 + 40 * rnd(),
  };
  const z = envelope(q);
  const legal = [];
  for (let k = 1; k * q.step <= q.max; k++) {
    const f = k * q.step;
    if (
      (f * q.gain * (1 - q.df / 100) * q.mu * (1 - q.du / 100) * q.initial) /
        100 >=
        q.mass * (1 + q.dm / 100) * (9.81 + q.acc) &&
      f * q.gain * (1 + q.df / 100) * 500 <= q.cap * q.area
    )
      legal.push(f);
  }
  assert.equal(z.reason === "ok", legal.length > 0);
  if (legal.length) {
    passed++;
    const score = (f) => Math.min(f / z.lower, z.pressureMax / f);
    assert.ok(score(reserve(z, q)) >= Math.max(...legal.map(score)) - 1e-10);
    assert.ok(Math.abs(z.first - legal[0]) < 1e-9);
    assert.ok(Math.abs(z.last - legal.at(-1)) < 1e-9);
  }
}
console.log("exhaustive comparison 2000 / feasible", passed);

const { groupItems } = require("../src/ilgrip/data.js");
for (let i = 0; i < 1000; i++) {
  const windows = Array.from({ length: 8 }, () => {
    const first = 1 + Math.floor(8 * rnd()),
      last = first + Math.floor((9 - first) * rnd());
    return { first, last, lower: first, pressureMax: last, reason: "ok" };
  });
  const groups = groupItems(windows, 1);
  let minimum = 9;
  for (let mask = 1; mask < 256; mask++) {
    const points = Array.from({ length: 8 }, (_, j) => j + 1).filter(
      (x) => mask & (1 << (x - 1)),
    );
    if (
      points.length < minimum &&
      windows.every((w) => points.some((x) => x >= w.first && x <= w.last))
    )
      minimum = points.length;
  }
  assert.equal(groups.length, minimum);
  assert.ok(windows.every((w) => w.command >= w.first && w.command <= w.last));
}
console.log("1000 minimum grouping checks OK");
