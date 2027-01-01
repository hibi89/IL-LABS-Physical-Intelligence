"use strict";
const api =
  typeof module !== "undefined"
    ? require("./model.js")
    : { settings, motion, ranges, envelope, eccentric, reserve, gridBounds };
function validId(id) {
  return (
    typeof id === "string" &&
    /^[A-Za-z0-9_가-힣][A-Za-z0-9_가-힣 .()-]{0,39}$/.test(id)
  );
}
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
      !validId(id) ||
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
  const results = test.map(({ id, cmd, F, mu: observed, m, a, b }) => {
    const k = (mu * cmd * gain) / m;
    const boundary = api.gridBounds({...p, mass:m, dm:0,df:0,du:0},1,0,cmd);
    const slip = boundary.slip;
    const drop = +(slip && api.motion(p).path(k,undefined,boundary) >= p.travel);
    const outside =
      Math.abs(F / cmd - gain) > (gain * df) / 100 + 1e-10 ||
      Math.abs(observed - mu) > (mu * du) / 100 + 1e-10;
    const {continuous,onGrid} = api.gridBounds({...p,mass:m},1,0,cmd);
    return {id,cmd,m,slip,drop,a,b,outside,continuous,onGrid,inWindow:continuous && onGrid};
  });
  return {
    p,
    // Compare values and split, independent of spelling, IDs and order.
    synthetic: [...train,...test].map(x=>[train.includes(x)?"fit":"test",x.cmd,x.F,x.mu,x.m,x.a,x.b].join(",")).sort().join(";") ===
      ["fit,15,14.4,0.34,0.5,1,1","fit,15,15.3,0.41,0.5,0,0","fit,16,16.64,0.46,0.5,0,0","test,10,10.2,0.42,0.5,1,1","test,15,14.6,0.34,0.5,1,1","test,21,21.6,0.46,0.5,0,0"].sort().join(";"),
    offGrid:results.filter(x=>!x.onGrid).length,
    outside: results.filter((x) => x.outside).length,
    inside: results.filter((x) => x.inWindow).length,
    contrary: results.filter((x) => x.inWindow && x.a).length,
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
  if (!["IL-GRIP-02", "IL-GRIP-03", "IL-GRIP-10"].includes(obj?.version))
    throw Error("IL-GRIP-02 / IL-GRIP-03");
  function check(p) {
    if (
      !p ||
      Object.keys(p).sort().join() !== Object.keys(api.ranges).sort().join()
    )
      throw Error("schema");
    return api.settings(p);
  }
  const geometry = obj.geometry ?? [80, 0];
  if (!Array.isArray(geometry) || geometry.length !== 2)
    throw Error("geometry");
  api.eccentric(obj.p, ...geometry);
  const name = obj.name ?? "",
    item = obj.item ?? "";
  if (
    typeof name !== "string" ||
    name.length > 56 ||
    /[\x00-\x1f]/.test(name) ||
    (item !== "" && !validId(item))
  )
    throw Error("ID");
  const baselineItem = obj.baselineItem ?? "";
  if (baselineItem !== "" && !validId(baselineItem)) throw Error("baseline ID");
  const batch = obj.batch
    ? screenItems(obj.batch.csv, check(obj.batch.base))
    : null;
  return {
    geometry,
    name,
    item,
    batch,
    baselineItem,
    p: check(obj.p),
    baseline: obj.baseline === null ? null : check(obj.baseline),
  };
}
const batchHeader = "id,mass_kg,mu,area_mm2,limit_kPa,acc_m_s2";
function screenItems(text, base) {
  const lines = text
    .replace(/^\uFEFF/, "")
    .trim()
    .split(/\r?\n/);
  if (lines.length < 2 || lines.length > 5001 || lines.shift() !== batchHeader)
    throw Error("id,mass_kg,mu,area_mm2,limit_kPa,acc_m_s2");
  const ids = new Set();
  const rows = lines.map((line, j) => {
    const [id, ...fields] = line.split(",").map((x) => x.trim());
    const at = "CSV #" + (j + 2) + " / ";
    if (!validId(id)) throw Error(at + "ID");
    if (ids.has(id)) throw Error(at + "ID duplicate");
    if (fields.length !== 5) throw Error(at + "6 columns");
    fields.forEach((x, i) => {
      if (!/^\d+(\.\d+)?$/.test(x))
        throw Error(at + batchHeader.split(",")[i + 1]);
    });
    ids.add(id);
    const [mass, mu, area, cap, acc] = fields.map(Number);
    const p = { ...base, mass, mu, area, cap, acc };
    try {
      return { id, p, ...api.envelope(p) };
    } catch (err) {
      throw Error("CSV #" + (j + 2) + " / " + err.message);
    }
  });
  const first = Math.max(...rows.map((x) => x.first)),
    last = Math.min(...rows.map((x) => x.last));
  return {
    source: { csv: text, base: { ...base } },
    groups: groupItems(rows, base.step ?? 0.1),
    rows,
    first,
    last,
    count: rows.filter((x) => x.reason === "ok").length,
  };
}
// The first interval ending before every uncovered interval requires a new setting.
// Its right endpoint hits all intervals starting before it. Rebalance within each intersection.
function groupItems(rows, step) {
  const sorted = rows
    .filter((x) => x.reason === "ok")
    .sort((a, b) => a.last - b.last || a.first - b.first);
  const groups = [];
  let group;
  for (const x of sorted) {
    if (!group || x.first > group.last) {
      group = {
        id: groups.length + 1,
        first: x.first,
        last: x.last,
        lower: x.lower,
        pressureMax: x.pressureMax,
        count: 0,
      };
      groups.push(group);
    }
    group.first = Math.max(group.first, x.first);
    group.lower = Math.max(group.lower, x.lower);
    group.pressureMax = Math.min(group.pressureMax, x.pressureMax);
    group.count++;
    x.group = group.id;
  }
  for (const g of groups) g.command = api.reserve(g, { step });
  for (const x of sorted) x.command = groups[x.group - 1].command;
  return groups;
}
if (typeof module !== "undefined")
  module.exports = {
    readBench,
    project,
    header,
    screenItems,
    batchHeader,
    groupItems,
  };
