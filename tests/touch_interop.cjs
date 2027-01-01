"use strict";
// Verify parameter, decision and margin agreement across a packaged Chromium fit and a fresh Node.js fit.
const T = require("../src/iltouch/node.cjs");
const fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const read = (k) =>
  fs.readFileSync(
    path.join(process.argv[2], "03_Windows", "IntelliMan-" + k),
    "utf8",
  );
(async () => {
  const base = await T.windows(read("windows.csv")),
    external = read("model.json");
  const test = await T.windows(read("blind.csv"), external);
  const params = await T.loadModel(external);
  const browser = JSON.parse(external).sha256;
  const node = JSON.parse(await T.manifest(base.p)).sha256;
  const diff = (x, y) => {
    assert.equal(x.length, y.length);
    return Math.max(...x.map((e, i) => Math.abs(e - y[i])));
  };
  const entries = [];
  for (let k in params)
    if (k !== "models") assert.deepEqual(params[k], base.p[k]);
  for (let i = 0; i < 3; i++) {
    const a = base.p.models[i],
      b = params.models[i];
    let errors = 0,
      gap = 0,
      correct = 0;
    for (const [j, x] of base.test.entries()) {
      assert.equal(x.id, test.test[j].id);
      const own = base.summaries[i].predictions[j],
        saved = test.summaries[i].predictions[j];
      errors += +(own.answer !== saved.answer);
      correct += +(x.label === saved.answer);
      gap = Math.max(gap, Math.abs(own.gap - saved.gap));
    }
    const max = Math.max(diff(a.b, b.b), diff(a.w.flat(), b.w.flat()));
    assert(
      max < 1e-9 && gap < 1e-9 && errors === 0 && correct === [80, 77, 107][i],
    );
    assert.equal(test.summaries[i].total, 0);
    entries.push({
      method: a.method,
      max_abs_coefficient_difference: max,
      max_abs_score_gap_difference: gap,
      changed_classes: errors,
      correct,
    });
  }
  console.log(
    JSON.stringify(
      {
        n: base.test.length,
        packaged_payload: browser,
        node_payload: node,
        entries,
      },
      null,
      2,
    ),
  );
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
