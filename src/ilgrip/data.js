"use strict";
const api =
  typeof module !== "undefined"
    ? require("./model.js")
    : { settings, motion, ranges };
const header = "id,split,command_N,actual_N,mu_static,mass_kg,slip,detach";
function readBench(text, base) {
  const lines = text
    .replace(/^\uFEFF/, "")
    .trim()
    .split(/\r?\n/);
  if (lines.length > 5001 || lines.shift() !== header)
    throw Error("CSV header / 5000");
  const seen = new Set(),
    train = [],
    test = [];
  lines.forEach((line, j) => {
    const [id, split, ...raw] = line.split(",").map((x) => x.trim());
    const [cmd, F, mu, m, a, b] = raw.map(Number);
    if (
      !/^[a-zA-Z0-9_-]{1,40}$/.test(id) ||
      seen.has(id) ||
      !["fit", "test"].includes(split) ||
      raw.length !== 6 ||
      raw.some((x) => !/^\d+(\.\d+)?$/.test(x) || !Number.isFinite(+x)) ||
      cmd < 0.01 ||
      cmd > base.max ||
      F / cmd < 0.1 ||
      F / cmd > 3 ||
      mu < 0.02 ||
      mu > 2 ||
      m < 0.01 ||
      m > 20 ||
      ![0, 1].includes(a) ||
      ![0, 1].includes(b) ||
      b > a
    )
      throw Error("CSV #" + (j + 2));
    seen.add(id);
    (split === "fit" ? train : test).push({ id, cmd, F, mu, m, a, b });
  });
  if (train.length < 3 || test.length < 3) throw Error("fit ≥ 3 / test ≥ 3");
  function interval(values) {
    const lo = Math.min(...values),
      hi = Math.max(...values);
    return [(hi + lo) / 2, (100 * (hi - lo)) / (hi + lo)];
  }
  const [mu, du] = interval(train.map((x) => x.mu)),
    [gain, df] = interval(train.map((x) => x.F / x.cmd));
  const p = api.settings({ ...base, mu, du, gain, df });
  const results = test.map(({ id, cmd, m, a, b }) => {
    const k = (mu * cmd * gain) / m;
    const slip = +((k * p.initial) / 100 < 9.81 + p.acc - 1e-12);
    const drop = +(slip && api.motion(p).path(k) >= p.travel);
    return { id, cmd, m, slip, drop, a, b };
  });
  return {
    p,
    fit: train.length,
    n: test.length,
    results,
    miss: results.filter((x) => x.a && !x.slip).length,
    slipErrors: results.filter((x) => x.slip !== x.a).length,
    dropErrors: results.filter((x) => x.drop !== x.b).length,
    dropMiss: results.filter((x) => x.b && !x.drop).length,
    positives: results.filter((x) => x.b).length,
  };
}
function project(text) {
  const obj = JSON.parse(text);
  if (obj?.version !== "IL-GRIP-02") throw Error("IL-GRIP-02");
  function check(p) {
    if (
      !p ||
      Object.keys(p).sort().join() !== Object.keys(api.ranges).sort().join()
    )
      throw Error("schema");
    return api.settings(p);
  }
  return {
    p: check(obj.p),
    baseline: obj.baseline === null ? null : check(obj.baseline),
  };
}
if (typeof module !== "undefined")
  module.exports = { readBench, project, header };
