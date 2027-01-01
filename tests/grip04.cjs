const assert = require("node:assert/strict");
const model = require("../src/ilgrip/model");
const { riskModel } = require("../src/ilgrip/risk");
const p = model.settings({
  mass: 1,
  mu: 1,
  area: 500,
  cap: 20,
  force: 12,
  max: 100,
  speed: 0.5,
  acc: 2.19,
  travel: 10,
  seed: 11601,
  dm: 0,
  du: 0,
  df: 0,
  step: 1,
});
function risk(o, F = p.force) {
  const x = { ...p, ...o };
  return riskModel(x, model.motion(x)).evaluate(F);
}
assert.deepEqual(risk({}), { slip: 0, press: 0, drop: 0, fail: 0 });
for (const key of ["du", "df", "dm"])
  assert.ok(Math.abs(risk({ [key]: 10 }).slip - 0.5) < 1e-10);
const joint = risk({ df: 20, cap: 12 });
assert.ok(
  Math.abs(joint.fail - 1) < 1e-10 && Math.abs(joint.press - 0.5) < 1e-10,
);
assert.equal(
  risk({ speed: 0.01, acc: 9, cruise: 0, hold: 0, travel: 1 }, 0.01).drop,
  0,
);
assert.equal(risk({ kinetic: 5 }, 11.99).drop, 1);
assert.equal(model.envelope({ ...p, cap: 19.99999999999 }).last, 19);
assert.equal(model.envelope({ ...p, acc: 2.19000000001 }).first, 13);
assert.equal(model.envelope({ ...p, max: 19.99999999999 }).last, 19);
assert.equal(model.envelope(p).first, 12);
assert.equal(model.envelope(p).last, 20);
const x = { ...p, df: 70, du: 90, dm: 45, kinetic: 75, initial: 70 };
assert.deepEqual(
  model(x).current.probability,
  model({ ...x, seed: 742 }).current.probability,
);
for (const dm of [0, 5, 90])
  for (const df of [0, 5, 90])
    for (const du of [0, 5, 90]) {
      let prev = 1,
        drop = 1;
      for (let i = 1; i <= 100; i++) {
        const a = risk({ dm, df, du }, i);
        assert.ok(
          a.slip <= prev + 1e-10 && a.drop <= drop + 1e-10 && a.drop <= a.slip,
        );
        assert.ok(
          a.fail >= Math.max(a.slip, a.press) - 1e-10 &&
            a.fail <= Math.min(1, a.slip + a.press) + 1e-10,
        );
        prev = a.slip;
        drop = a.drop;
      }
    }
console.log("Risk and decimal grid checks OK");
