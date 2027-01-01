"use strict";
// Integer scaling of the supplied decimal values, including scientific notation.
// At exact grid boundaries an epsilon can admit an infeasible command.
function gridBounds(p, width = 1, offset = 0, testForce = null) {
  const fields = [
    p.mass,
    p.acc,
    p.dm,
    p.mu,
    p.gain,
    p.initial,
    p.du,
    p.df,
    p.area,
    p.cap,
    p.max,
    width,
    Math.abs(offset),
    testForce ?? 0,
  ];
  const parts = fields.map((x) => {
    const [s, e = "0"] = String(x).split("e");
    return [
      BigInt(s.replace(".", "")),
      (s.split(".")[1] || "").length - Number(e),
    ];
  });
  const d = Math.max(2, ...parts.map((x) => x[1])),
    S = 10n ** BigInt(d),
    H = 100n * S;
  const [m, a, dm, u, k, q, du, df, A, P, M, w, e, f] = parts.map(
    ([n, j]) => n * 10n ** BigInt(d - j),
  );
  const c = BigInt(Math.round(p.step * 100));
  // m*(g+a)*(1+dm/100) / (mu*k*(q/100)*(1-du/100)*(1-df/100))
  const num =
    m * ((981n * S) / 100n + a) * (H + dm) * H * H * (w + 2n * e) * 100n;
  const den = u * k * q * (H - du) * (H - df) * w * c;
  // Compare without rounding to a command when the force has no uncertainty.
  if (testForce !== null) return {
    press: +(500n * f * k * (H + df) > P * A * H),
    continuous: f <= M && f * den * 100n >= num * c * S && 500n*f*k*(H+df) <= P*A*H,
    onGrid: (f*100n) % (S*c) === 0n,
    residual: (9.81 + p.acc) * (Number(num*c*S - f*den*100n) / Number(num*c*S)),
    slip: +(f * den * 100n < num * c * S),
  };
  const first = (num + den - 1n) / den;
  const drive = (M * 100n) / (S * c);
  const press = (P * A * H * 100n) / (S * 500n * k * (H + df) * c);
  return {
    first: Number(first * c) / 100,
    last: Number((drive < press ? drive : press) * c) / 100,
  };
}

function riskModel(p, engine) {
  const { init, path } = engine;
  const slipLimit = (9.81 + p.acc) / init;
  let lo = 0,
    hi = slipLimit;
  if (path(0) < p.travel) hi = 0;
  else
    for (let j = 0; j < 64; j++) {
      const mid = (lo + hi) / 2;
      if (path(mid) >= p.travel) lo = mid;
      else hi = mid;
    }
  const dropLimit = (lo + hi) / 2;
  const [m0, m1] = [p.mass * (1 - p.dm / 100), p.mass * (1 + p.dm / 100)];
  const [u0, u1] = [p.mu * (1 - p.du / 100), p.mu * (1 + p.du / 100)];
  const [k0, k1] = [p.gain * (1 - p.df / 100), p.gain * (1 + p.df / 100)];
  const clamp = (x) => Math.min(1, Math.max(0, x));
  // At fixed force gain, integrate P(m > mu * scale) across friction.
  function conditional(scale) {
    if (scale * u0 >= m1) return 0;
    if (scale * u1 <= m0) return 1;
    if (u0 === u1) return clamp((m1 - u0 * scale) / (m1 - m0));
    const left = clamp((m0 / scale - u0) / (u1 - u0));
    if (m0 === m1) return left;
    const right = clamp((m1 / scale - u0) / (u1 - u0));
    const mid = u0 + ((u1 - u0) * (left + right)) / 2;
    return left + (right - left) * clamp((m1 - mid * scale) / (m1 - m0));
  }
  // Eight-point Gauss-Legendre, split at every clipping boundary and at gain ratios of two.
  const nodes = [
    0.1834346424956498, 0.525532409916329, 0.7966664774136267,
    0.9602898564975363,
  ];
  const weights = [
    0.362683783378362, 0.3137066458778873, 0.2223810344533745,
    0.1012285362903763,
  ];
  function integrate(F, threshold, end) {
    if (threshold === 0 || end < k0) return 0;
    if (k0 === k1) {
      if (m0 === m1 && u0 === u1) {
        const c = (F * k0 * u0) / m0;
        return threshold === slipLimit
          ? +(c * init < 9.81 + p.acc - 1e-12)
          : +(path(c) >= p.travel);
      }
      return conditional((F * k0) / threshold);
    }
    if (F * k0 * u0 >= threshold * m1) return 0;
    const cuts = [k0, end];
    for (const m of [m0, m1])
      for (const mu of [u0, u1]) {
        const z = (m * threshold) / (F * mu);
        if (z > k0 && z < end) cuts.push(z);
      }
    for (let z = 2 * k0; z < end; z *= 2) cuts.push(z);
    cuts.sort((a, b) => a - b);
    let sum = 0;
    for (let i = 1; i < cuts.length; i++) {
      const a = cuts[i - 1],
        b = cuts[i],
        h = (b - a) / 2,
        x = (a + b) / 2;
      for (let j = 0; j < nodes.length; j++) {
        const z = h * nodes[j];
        sum +=
          h *
          weights[j] *
          (conditional((F * (x - z)) / threshold) +
            conditional((F * (x + z)) / threshold));
      }
    }
    return clamp(sum / (k1 - k0));
  }
  function evaluate(F) {
    const exact = p.df === 0 ? gridBounds(p, 1, 0, F) : null;
    const cut = (p.cap * p.area) / (500 * F);
    const press =
      k0 === k1
        ? exact?.press ?? +((500 * F * k0) / p.area > p.cap)
        : clamp((k1 - cut) / (k1 - k0));
    const slip = exact && !p.dm && !p.du ? exact.slip : integrate(F, slipLimit, k1);
    const drop = exact && !p.dm && !p.du
      ? +(slip && path(F * p.mu * p.gain / p.mass, undefined, exact) >= p.travel)
      : Math.min(slip, integrate(F, dropLimit, k1));
    const fail =
      press === 1
        ? 1
        : press === 0
          ? slip
          : clamp(press + integrate(F, slipLimit, cut));
    return { slip, drop, press, fail };
  }
  return { evaluate, slipLimit, dropLimit };
}
if (typeof module !== "undefined") module.exports = { gridBounds, riskModel };
