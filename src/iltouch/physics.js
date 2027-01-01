"use strict";
((T) => {
  // Exact ZOH underdamped oscillator. State coordinates (x, v/omega) both in nm.
  // Fluctuation-dissipation: P = (k_B T / k) I in these coordinates.
  function mode(mass, stiffness, drag, dt, temp) {
    const w = Math.sqrt(stiffness / mass),
      h = dt * 1e-6,
      z = drag / (2 * mass * w),
      r = Math.sqrt(1 - z * z),
      u = w * h,
      s = Math.sin(u * r) / r,
      f = Math.exp(-z * u),
      c = Math.cos(u * r);
    const a = f * (c + z * s),
      b = f * s,
      d = f * (c - z * s);
    const sigma = Math.sqrt((1.380649e-23 * temp) / stiffness) * 1e9;
    const l = Math.sqrt(Math.max(0, 1 - a * a - b * b));
    const m = l > 0 ? (b * (a - d)) / l : 0;
    const n = Math.sqrt(Math.max(0, 1 - d * d - b * b - m * m));
    return {
      a,
      b,
      d,
      sigma,
      L: [l * sigma, m * sigma, n * sigma],
      stiffness,
      omega: w,
      decay: z * w,
    };
  }
  function mechanics(sensor, dt, temp) {
    const { mass, stiffness: k, damping, coupling } = sensor;
    const massSI = mass * 1e-9,
      drag = 2 * damping * Math.sqrt(massSI * k);
    return [
      mode(massSI, k, drag, dt, temp),
      mode(massSI, k * (1 + 0.02 * coupling), drag, dt, temp),
    ];
  }
  function random(seed) {
    // Seeded uniform stream and paired Box-Muller normals. Noise streams are separate.
    let x = seed >>> 0,
      spare = null;
    function uniform() {
      x = (x + 0x6d2b79f5) >>> 0;
      let t = x;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return (((t ^ (t >>> 14)) >>> 0) + 0.5) * 2.3283064365386963e-10;
    }
    function normal() {
      if (spare !== null) {
        const n = spare;
        spare = null;
        return n;
      }
      const m = Math.sqrt(-2 * Math.log(uniform())),
        a = 2 * Math.PI * uniform();
      spare = m * Math.sin(a);
      return m * Math.cos(a);
    }
    return { uniform, normal };
  }
  function state(sys, normal) {
    const {
      a,
      b,
      d,
      sigma,
      L: [l, m, n],
      stiffness,
    } = sys;
    let x = sigma * normal(),
      v = sigma * normal();
    return (F) => {
      const eq = F / stiffness,
        dx = x - eq,
        rand = sigma ? normal() : 0;
      x = eq + a * dx + b * v + l * rand;
      v = -b * dx + d * v + m * rand + (sigma ? n * normal() : 0);
      return x;
    };
  }
  function oscillator(sensor, dt, temp, seed) {
    const systems = mechanics(sensor, dt, temp),
      normal = random(seed).normal;
    const plus = state(systems[0], normal),
      minus = state(systems[1], normal);
    return (d, e) => {
      const l = sensor.leak * 0.01;
      return (
        (plus((d + e) * Math.SQRT1_2) +
          minus((d + (2 * l - 1) * e) * Math.SQRT1_2)) *
        Math.SQRT1_2
      );
    };
  }
  // Augment each mode with the analog one-pole front-end before sampling.
  // P_xy follows from the stationary continuous Lyapunov equation. The last
  // row of the exact ZOH transition integrates the oscillator during a bin.
  function filtered(sys, dt, bw) {
    const { a, b, d, sigma, omega: w } = sys,
      p = 2 * Math.PI * bw * 1000,
      f = Math.exp(-p * dt * 1e-6);
    const g = sys.decay * 2,
      den = p * (p - g) + w * w,
      l = (p * (p - g)) / den,
      m = (-p * w) / den;
    const u = l * (a - f) - m * b,
      v = l * b + m * (d - f);
    const q = p * (p + g) + w * w,
      px = (p * (p + g)) / q,
      pv = (-p * w) / q;
    const P = [
        [1, 0, px],
        [0, 1, pv],
        [px, pv, px],
      ],
      M = [
        [a, b, 0],
        [-b, d, 0],
        [u, v, f],
      ];
    const Q = P.map((row, i) =>
      row.map((x, j) => {
        let result = x;
        for (let k = 0; k < 3; k++)
          for (let h = 0; h < 3; h++) result -= M[i][k] * P[k][h] * M[j][h];
        return result;
      }),
    );
    function factor(Q) {
      const L = [
        [0, 0, 0],
        [0, 0, 0],
        [0, 0, 0],
      ];
      for (let i = 0; i < 3; i++)
        for (let j = 0; j <= i; j++) {
          let x = Q[i][j];
          for (let k = 0; k < j; k++) x -= L[i][k] * L[j][k];
          if (i === j && x < -1e-12) T.fail("covariance");
          L[i][j] =
            i === j ? Math.sqrt(Math.max(0, x)) : L[j][j] ? x / L[j][j] : 0;
        }
      return L.map((r) => r.map((x) => x * sigma));
    }
    return { M, P, initial: factor(P), noise: factor(Q) };
  }
  function filteredState(sys, dt, bw, normal) {
    const { M, initial, noise } = filtered(sys, dt, bw);
    const [[a, b], [, d], [u, v, f]] = M;
    const [[l], [m, n], [r, s, t]] = noise;
    const z = normal(),
      w = normal();
    let x = initial[0][0] * z,
      y = initial[1][1] * w,
      out = initial[2][0] * z + initial[2][1] * w + initial[2][2] * normal();
    return (F) => {
      const eq = F / sys.stiffness,
        dx = x - eq;
      const z = l ? normal() : 0,
        w = n ? normal() : 0;
      out =
        eq +
        u * dx +
        v * y +
        f * (out - eq) +
        r * z +
        s * w +
        (t ? t * normal() : 0);
      x = eq + a * dx + b * y + l * z;
      y = -b * dx + d * y + m * z + n * w;
      return out;
    };
  }
  function pickup(sensor, dt, temp, seed, bw) {
    const systems = mechanics(sensor, dt, temp),
      normal = random(seed).normal;
    const plus = filteredState(systems[0], dt, bw, normal),
      minus = filteredState(systems[1], dt, bw, normal);
    return (d, e) =>
      (plus((d + e) * Math.SQRT1_2) +
        minus((d + (0.02 * sensor.leak - 1) * e) * Math.SQRT1_2)) *
      Math.SQRT1_2;
  }

  const evt = (kind, at, id) => ({ kind, at, id: String(id) });
  const kinds = [
    "pair",
    "echo",
    "overlap",
    "single",
    "quiet",
    "clip",
    "twinD",
    "twinE",
  ];
  function impactTrace(c, sensor, type, rep) {
    const s = c.source,
      dt = s.dt,
      n = Math.round(1140 / dt),
      t0 = 60,
      twin = type.startsWith("twin");
    const code = twin ? 6 : kinds.indexOf(type);
    const seed =
      (s.seed + Math.imul(131071, rep) + Math.imul(65537, code)) >>> 0;
    const u = random(seed + 702001).uniform,
      noise = random(seed + 2000003).normal;
    const strength = rep === 0 ? 1 : 0.8 + 0.4 * u(),
      F = s.force * strength;
    const second = F * s.second * (rep === 0 ? 1 : 0.8 + 0.4 * u());
    const first = type === "clip" ? Math.max(s.clip * 100 * 10, F) : F;
    const pulses = [];
    const labels = [];
    function add(kind, at, size) {
      pulses.push([kind, at, size]);
      labels.push(evt(kind, at, labels.length + 1));
    }
    if (type !== "quiet") add("direct", t0, first);
    if (type === "pair" || type === "overlap" || type === "twinD")
      add("direct", t0 + s.gap, second);
    if (type === "twinE") add("echo", t0 + s.gap, second);
    if (type === "echo" || type === "pair" || type === "overlap") {
      const lag = type === "overlap" ? s.gap : s.echoDelay;
      if (s.echoRatio > 0) add("echo", t0 + lag, F * s.echoRatio);
    }
    // Twin control always excites the same lobe, even when testing alternative mounting.
    const osc = pickup(
      twin ? { ...sensor, leak: 100 } : sensor,
      dt,
      s.temp,
      seed + 79,
      s.bw,
    );

    const scale = (2 ** (s.bits - 1) - 1) / s.clip;
    let val = 0,
      clipped = 0;
    const values = new Float64Array(n);
    for (let i = 0; i < n; i++) {
      const t = i * dt + 0.5 * dt;
      let d = 0,
        e = 0;
      for (let j = 0; j < pulses.length; j++) {
        const item = pulses[j],
          offset = t - item[1];
        if (offset >= 0 && offset < s.width) {
          const x = item[2] * Math.sin((Math.PI * offset) / s.width) ** 2;
          if (item[0] === "direct") d += x;
          else e += x;
        }
      }
      val = osc(d, e);
      const noisy = val + noise() * s.noise;
      const code = Math.round(
        Math.min(s.clip, Math.max(-s.clip, noisy)) * scale,
      );
      const atRail = Math.abs(code) === 2 ** (s.bits - 1) - 1;
      if (atRail) clipped++;
      values[i] = atRail ? Math.sign(code) * s.clip : code / scale;
    }
    // Timestamp is the end of the force integration bin.
    return {
      id: type + "-" + (rep + 1),
      type,
      rep,
      start: dt,
      dt,
      channel: "x1",
      unit: "nm",
      values,
      labels: labels.sort((a, b) => a.at - b.at),
      clipped,
      band: s.bw * 1000,
      uncertainty: 0,
    };
  }
  const slipKinds = ["slide", "steady", "near", "spike", "pause"];
  function slipTrace(c, type, rep) {
    const p = c.slip,
      dt = 1000,
      n = 1000,
      values = new Float64Array(n),
      labels = [];
    const seed =
      (c.source.seed +
        Math.imul(131071, rep) +
        65537 * slipKinds.indexOf(type)) >>>
      0;
    const rand = random(seed + 91),
      sd = Math.hypot(p.noise / Math.sqrt(p.points), p.common);
    let v = 0,
      observed = 0,
      active = false;
    const gravity = 9.81,
      alpha = 1 - Math.exp(-1 / p.tau);
    const mu2 = p.friction * (rep ? 0.94 + 0.12 * rand.uniform() : 1);
    for (let i = 0; i < n; i++) {
      const late = i >= p.delay;
      let mu = p.mu;
      if (late && (type === "slide" || (type === "pause" && i < p.delay + 60)))
        mu = mu2;
      if (type === "near" && late) mu = ((gravity * p.mass) / p.force) * 0.998;
      if (type === "steady" || type === "spike")
        mu = Math.max(p.mu, ((gravity * p.mass) / p.force) * 1.01);
      const accel = gravity - (mu * p.force) / p.mass;
      const next = Math.max(0, v + accel); // m/s² × 1 ms -> mm/s
      if (next > 1e-8 && !active)
        labels.push(evt("slip", i * dt, labels.length + 1));
      active = next > 1e-8;
      v = next;
      observed += alpha * (v - observed);
      const transient = type === "spike" && i === p.delay ? 10 : 0;
      values[i] = observed + rand.normal() * sd + transient;
    }
    return {
      id: type + "-" + (rep + 1),
      type,
      rep,
      start: dt,
      dt,
      channel: "velocity",
      unit: "mm/s",
      values,
      labels,
      clipped: 0,
      band: Math.min(500, 1000 / (2 * Math.PI * p.tau)),
      uncertainty: 0,
    };
  }
  function* pairs(c) {
    if (c.data) {
      for (const t of c.data.traces) yield [t, t];
      return;
    }
    for (let rep = 0; rep < c.source.runs; rep++) {
      if (c.mode === "slip") {
        for (let k of slipKinds) {
          const t = slipTrace(c, k, rep);
          yield [t, t];
        }
      } else
        for (let k of kinds) {
          let a = impactTrace(c, c.sensorA, k, rep),
            b = c.changeSensor ? impactTrace(c, c.sensorB, k, rep) : a;
          yield [a, b];
        }
    }
  }
  Object.assign(T, {
    filtered,
    pickup,
    mode,
    mechanics,
    random,
    oscillator,
    impactTrace,
    slipTrace,
    pairs,
    kinds,
    slipKinds,
  });
})(globalThis.ILTouch);
