"use strict";
function analyze(p) {
  let s = p.seed >>> 0;
  const rand = () =>
    (s = (Math.imul(1664525, s) + 1013904223) >>> 0) / 2147483648 - 1;
  const trials = Array.from({ length: 10000 }, () => [
    p.mass * (1 + 0.05 * rand()),
    p.mu * (1 + 0.2 * rand()),
    1 + 0.05 * rand(),
  ]);
  const g = 9.81,
    t = p.speed / p.acc,
    limit = p.travel / 1000;
  // Relative motion in the accelerating gripper frame. Acceleration < gravity.
  function path(F, m, mu, k, time) {
    let x = 0,
      v = 0;
    for (const [dur, a] of [
      [t, p.acc],
      [0.25, 0],
      [t, -p.acc],
      [0.4, 0],
    ]) {
      const h = Math.min(time, dur),
        b = g + a - (mu * F * k) / m;
      const dt = b < 0 ? Math.min(h, -v / b) : h;
      x += v * dt + (b * dt * dt) / 2;
      v = Math.max(0, v + b * h);
      time -= h;
      if (time <= 0 || x >= limit) break;
    }
    return Math.max(0, x) * 1000;
  }
  function run(F) {
    let slip = 0,
      press = 0,
      fail = 0,
      drop = 0;
    for (const [m, mu, k] of trials) {
      const a = mu * F * k < m * (g + p.acc),
        b = 500 * F * k > p.area * p.cap;
      slip += a;
      press += b;
      fail += a || b;
      if (a && path(F, m, mu, k, Infinity) >= p.travel) drop++;
    }
    return { F, slip, press, drop, fail, pressure: (F * 500) / p.area };
  }
  const rows = Array.from({ length: 100 }, (_, i) =>
    run((p.max * (i + 1)) / 100),
  );
  const best = rows.find((r) => r.fail <= 100);
  return {
    rows,
    best,
    current: run(p.force),
    duration: 2 * t + 0.65,
    displacement: (time) => path(p.force, p.mass, p.mu, 1, time),
    min: (p.mass * (g + p.acc)) / p.mu,
    upper: Math.min(p.max, (p.area * p.cap) / 500),
  };
}
if (typeof module !== "undefined") module.exports = analyze;
