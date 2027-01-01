const { readBench, project } = require("../src/ilgrip/data.js"),
  assert = require("node:assert/strict");
const sample = require("node:fs").readFileSync(
  "src/ilgrip/example-synthetic.csv",
  "utf8",
);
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
const a = readBench(sample, p);
assert.equal(a.n, 3);
assert.deepEqual(readBench(sample.replace(/\r?\n/g, "\r\n"), p), a);
assert.equal(a.dropMiss, 1);
assert.equal(a.slipErrors, 1);
assert.deepEqual(a.p, readBench(sample.replace("21.6,0.46", "20.5,0.33"), p).p);
for (const bad of [
  sample.replace("example6", "example1"),
  sample.replace("0.34", ""),
  sample.replace("fit", "no"),
  sample.replace(/,0,0$/m, ",0,1"),
])
  assert.throws(() => readBench(bad, p));
const file = { version: "IL-GRIP-02", p: a.p, baseline: null };
assert.deepEqual(project(JSON.stringify(file)).p, a.p);
assert.throws(() =>
  project(JSON.stringify({ ...file, p: { ...a.p, force: "0" } })),
);
console.log("holdout and input checks OK");
