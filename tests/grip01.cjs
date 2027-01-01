const assert = require("node:assert/strict"),
  test = require("../src/ilgrip/model.js");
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
const a = test(p);
assert.deepEqual(a.rows, test(p).rows);
assert.equal(a.rows.length, 100);
assert.ok(Math.abs(a.min - 14.7625) < 1e-9);
assert.equal(a.current.drop, 2847);
assert.equal(a.current.slip, 4741);
assert.equal(a.current.pressure, 18.75);
assert.equal(a.displacement(1), 0);
assert.ok(
  a.best.fail <= 100 && a.best.F >= a.lower && a.best.F - 0.1 < a.lower,
);
assert.equal(test({ ...p, cap: 1 }).best, undefined);
assert.equal(test({ ...p, force: 1 }).current.drop, 10000);
assert.equal(test({ ...p, force: 50 }).current.press, 10000);
for (const x of a.rows)
  assert.ok(x.drop <= x.slip && x.fail >= Math.max(x.slip, x.press));
console.log(a.current, a.best);
