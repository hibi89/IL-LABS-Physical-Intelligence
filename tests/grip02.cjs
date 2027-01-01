const assert = require("node:assert/strict"),
  engine = require("../src/ilgrip/model.js");
let seed = 20411;
const rnd = () =>
  (seed = (Math.imul(1664525, seed) + 1013904223) >>> 0) / 4294967296;
const base = {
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
function ref(p) {
  const dt = 0.00005,
    t = p.speed / p.acc,
    end = 2 * t + p.cruise + p.hold;
  let v = 0,
    x = 0;
  for (let i = 0; i * dt < end; i++) {
    const h = Math.min(dt, end - i * dt),
      now = i * dt + h / 2;
    const a =
      now < t
        ? p.acc
        : now < t + p.cruise
          ? 0
          : now < 2 * t + p.cruise
            ? -p.acc
            : 0;
    const c =
      ((p.force * p.gain * p.mu) / p.mass) *
      (p.initial / 100 +
        (1 - p.initial / 100) * Math.min(1, (now * 1000) / p.ramp));
    if (!v && c >= 9.81 + a) continue;
    const w = Math.max(0, v + h * (9.81 + a - (c * p.kinetic) / 100));
    x += 500 * h * (v + w);
    v = w;
    if (x >= p.travel) return p.travel;
  }
  return x;
}
let worst = 0;
for (let i = 0; i < 200; i++) {
  const p = engine.settings({
    ...base,
    initial: 45 + 55 * rnd(),
    kinetic: 60 + 40 * rnd(),
    ramp: 10 + 300 * rnd(),
    force: 12 + 25 * rnd(),
    acc: 1 + 4 * rnd(),
    speed: 0.1 + 0.45 * rnd(),
    travel: 100,
  });
  const a = engine.motion(p).path((p.force * p.mu) / p.mass);
  worst = Math.max(worst, Math.abs(a - ref(p)));
}
console.log("200 paths max mm error", worst);
assert.ok(worst < 0.1);
const nominal = {
  ...base,
  dm: 0,
  df: 0,
  du: 0,
  step: 0.01,
  cap: 18.47,
  max: 500,
};
assert.equal(engine(nominal).best.F, 14.77);
assert.equal(engine({ ...nominal, step: 1 }).best, undefined);
assert.equal(engine({ ...base, initial: 40 }).best, undefined);
assert.throws(() => engine({ ...base, step: 0 }));
for (const s of [1, 42, 11601, 2147483647]) {
  const p = { ...base, seed: s },
    result = engine(p);
  assert.equal(result.best.F, 20.4);
  for (const m of [0.95, 1.05])
    for (const f of [0.95, 1.05])
      for (const mu of [0.8, 1.2]) {
        assert.ok(result.first * f * mu * p.mu >= m * p.mass * 11.81);
        assert.ok((result.last * f * 500) / p.area <= p.cap);
      }
}
console.log("bounds OK");

for (const e of [-40, -20, 0, 20, 40]) {
  const u = engine.eccentric(base, 80, e),
    v = engine.eccentric(base, 80, -e);
  const weight = base.mass * (9.81 + base.acc);
  assert.equal(u.left, v.right);
  assert.ok(Math.abs(u.right + u.left - weight) < 1e-12);
  assert.ok(Math.abs((u.right - u.left) * 40 - weight * e) < 1e-10);
  if (e === 0) assert.equal(u.first, engine.envelope(base).first);
  if (Math.abs(e) === 40) assert.equal(u.ratio, 2);
}
assert.throws(() => engine.eccentric(base, 80, 41));
console.log("offset equilibrium OK");
