"use strict";
const calculation =
  typeof module !== "undefined"
    ? require("./risk.js")
    : { gridBounds, riskModel };
const defaults = {
  dm: 5,
  df: 5,
  du: 20,
  kinetic: 100,
  initial: 100,
  ramp: 50,
  cruise: 0.25,
  hold: 0.4,
  step: 0.1,
  gain: 1,
};
const ranges = {
  mass: [0.01, 20],
  mu: [0.02, 2],
  area: [1, 10000],
  cap: [1, 5000],
  force: [0.01, 1000],
  max: [1, 1000],
  speed: [0.01, 2],
  acc: [0.5, 9],
  travel: [1, 200],
  seed: [1, 2147483647],
  dm: [0, 90],
  df: [0, 90],
  du: [0, 90],
  kinetic: [1, 100],
  initial: [1, 100],
  ramp: [1, 2000],
  cruise: [0, 10],
  hold: [0, 10],
  step: [0.01, 1000],
  gain: [0.1, 3],
};
function settings(input) {
  const p = { ...defaults, ...input };
  for (const [id, [lo, hi]] of Object.entries(ranges)) {
    if (!Number.isFinite(p[id]) || p[id] < lo || p[id] > hi) throw Error(id);
  }
  if (!Number.isInteger(p.seed)) throw Error("seed");
  if (p.force > p.max) throw Error("force");
  if (
    p.step > p.max ||
    p.step !== Math.round(p.step * 100) / 100
  )
    throw Error("step");
  return p;
}
function motion(p) {
  const g = 9.81,
    t = p.speed / p.acc,
    end = t * 2 + p.cruise + p.hold;
  const init = p.initial / 100,
    ramp = p.ramp / 1000,
    ratio = p.kinetic / 100;
  const segments = [];
  const times = [
    0,
    t,
    t + p.cruise,
    2 * t + p.cruise,
    end,
    Math.min(end, ramp),
  ].sort((a, b) => a - b);
  for (let j = 1; j < times.length; j++) {
    const x = times[j - 1],
      h = times[j] - x;
    if (h <= 0) continue;
    const load =
      g +
      (x < t
        ? p.acc
        : x < t + p.cruise
          ? 0
          : x < 2 * t + p.cruise
            ? -p.acc
            : 0);
    segments.push([
      h,
      load,
      x >= ramp ? 1 : init + ((1 - init) * x) / ramp,
      x >= ramp ? 0 : (1 - init) / ramp,
    ]);
  }
  // Static capacity increases during each constant-acceleration segment.
  // While sliding, acceleration is b - c*t. Stop at the first positive velocity root.
  function path(capacity, time = end, boundary = null) {
    let x = 0,
      v = 0;
    for (let i = 0; i < segments.length && time > 0; i++) {
      const [h, load, f, slope] = segments[i],
        dt = Math.min(time, h);
      time -= dt;
      if (v === 0 && (i === 0 && boundary !== null ? !boundary.slip : load <= capacity * f)) continue;
      const b = i===0 && boundary && ratio===1 ? boundary.residual : load - capacity * f * ratio,
        c = capacity * slope * ratio;
      let u = dt;
      const next = v + dt * (b - 0.5 * c * dt);
      if (next <= 0) {
        if (c === 0) u = -v / b;
        else {
          const root = Math.sqrt(b * b + 2 * c * v);
          u = b >= 0 ? (b + root) / c : (2 * v) / (root - b);
        }
      }
      x += u * (v + u * (b / 2 - (c * u) / 6));
      v = Math.max(0, next);
      if (x * 1000 >= p.travel) return p.travel;
    }
    return x * 1000;
  }
  return { path, end, t, init };
}
function envelope(input) {
  const p = settings(input),
    { path, end, init } = motion(p);
  const load = 9.81 + p.acc;
  const min = (p.mass * load) / (p.mu * p.gain * init);
  const lower =
    (min * (1 + p.dm / 100)) / ((1 - p.du / 100) * (1 - p.df / 100));
  const pressureMax = (p.cap * p.area) / (500 * p.gain * (1 + p.df / 100));
  const upper = Math.min(p.max, pressureMax);
  const { first, last } = calculation.gridBounds(p);
  const ceilingAcc = (last * load) / lower - 9.81;
  const areaNeeded = (first * 500 * p.gain * (1 + p.df / 100)) / p.cap;
  const massLimit = (p.mass * last) / lower;
  const reason =
    first <= last
      ? "ok"
      : lower <= upper
        ? "step"
        : lower > p.max
          ? "drive"
          : "pressure";
  return {
    min,
    upper,
    lower,
    pressureMax,
    first,
    last,
    ceilingAcc,
    areaNeeded,
    massLimit,
    reason,
  };
}
function eccentric(input, width, offset) {
  const p = settings(input),
    r = envelope(p);
  if (
    !Number.isFinite(width) ||
    width < 1 ||
    width > 2000 ||
    !Number.isFinite(offset) ||
    Math.abs(offset) > width / 2
  )
    throw Error("W / e");
  const weight = p.mass * (9.81 + p.acc),
    f = offset / width;
  const ratio = 1 + 2 * Math.abs(f),
    { first } = calculation.gridBounds(p, width, offset);
  return {
    left: weight * (0.5 - f),
    right: weight * (0.5 + f),
    ratio,
    first,
    last: r.last,
    maxOffset:
      r.last < r.lower - 1e-10
        ? null
        : (width / 2) * Math.min(1, Math.max(0, r.last / r.lower - 1)),
  };
}
function reserve(r, p) {
  if (r.first > r.last) return null;
  const center = Math.sqrt(r.lower * r.pressureMax),
    step = Math.round(p.step * 100);
  const anchor = Math.floor((center * 100) / step);
  const score = (F) => Math.min(F / r.lower, r.pressureMax / F);
  const options = [anchor, anchor + 1].map((i) =>
    Math.max(r.first, Math.min(r.last, (i * step) / 100)),
  );
  return score(options[0]) >= score(options[1]) ? options[0] : options[1];
}
function analyze(input) {
  const p = settings(input),
    { path, end, init } = motion(p);
  const limits = envelope(p);
  const risk = calculation.riskModel(p, { path, init });
  const { first, last } = limits;
  const load = 9.81 + p.acc;
  let s = p.seed >>> 0;
  const rand = () =>
    (s = (Math.imul(1664525, s) + 1013904223) >>> 0) / 2147483648 - 1;
  const coeff = new Float64Array(10000),
    pressure = new Float64Array(10000);
  for (let j = 0; j < 10000; j++) {
    const m = p.mass * (1 + (p.dm / 100) * rand()),
      mu = p.mu * (1 + (p.du / 100) * rand()),
      k = p.gain * (1 + (p.df / 100) * rand());
    coeff[j] = (mu * k) / m;
    pressure[j] = (500 * k) / p.area;
  }
  const fixed = !p.df && !p.dm && !p.du;
  const nominal = calculation.gridBounds({...p,du:0,df:0,dm:0},1,0,p.force);
  const worstSlip = calculation.gridBounds(p,1,0,p.force);
  function run(F) {
    const probability = risk.evaluate(F);
    let slip = 0,
      press = 0,
      fail = 0,
      drop = 0;
    for (let j = 0; j < 10000; j++) {
      const capacity = coeff[j] * F;
      const a = fixed ? Boolean(probability.slip) : capacity * init < load,
        b = !p.df ? Boolean(probability.press) : pressure[j] * F > p.cap + 1e-10;
      slip += a;
      press += b;
      fail += a || b;
      if (a && (fixed ? probability.drop : path(capacity) >= p.travel)) drop++;
    }
    return {
      F,
      probability,
      slip,
      press,
      fail,
      drop,
      pressure: (F * p.gain * 500) / p.area,
    };
  }
  const rows = Array.from({ length: 100 }, (_, j) =>
    run((p.max * (j + 1)) / 100),
  );
  const best =
    first <= last && first > 0 && first <= p.max ? run(first) : undefined;
  return {
    rows,
    slipLimit: risk.slipLimit,
    dropLimit: risk.dropLimit,
    best,
    current: run(p.force),
    balanced: best ? run(reserve(limits, p)) : null,
    duration: end,
    ...limits,
    displacement: (time) => path((p.force * p.mu * p.gain) / p.mass, time, nominal),
    worst: path(
      (p.force * p.mu * p.gain * (1 - p.df / 100) * (1 - p.du / 100)) /
        (p.mass * (1 + p.dm / 100)), undefined, worstSlip,
    ),
  };
}
if (typeof module !== "undefined")
  module.exports = Object.assign(analyze, {
    gridBounds: calculation.gridBounds,
    reserve,
    eccentric,
    envelope,
    settings,
    motion,
    defaults,
    ranges,
  });
