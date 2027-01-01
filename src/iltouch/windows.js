"use strict";
((T) => {
  const CODES = ["rms", "shape", "lda"],
    EPS = 1e-12;
  const zero = (n) => Array(n).fill(0);
  function vector(channels) {
    const v = [];
    let sum = 0;
    for (const x of channels) {
      const n = x.length;
      let avg = 0;
      for (const a of x) avg += a / n;
      let e = 0,
        delta = 0,
        crest = 0,
        l1 = 0,
        l3 = 0;
      for (let i = 0; i < n; i++) {
        let a = x[i] - avg;
        e += a * a;
        crest = Math.max(crest, Math.abs(a));
        if (i) {
          delta += (x[i] - x[i - 1]) ** 2;
          l1 += a * (x[i - 1] - avg);
        }
        if (i >= 3) l3 += a * (x[i - 3] - avg);
      }
      const rms = Math.sqrt(e / n);
      sum += e / n;
      v.push(Math.log(Math.max(EPS, rms)));
      if (rms <= EPS) v.push(0, 0, 0, 0);
      else
        v.push(Math.sqrt(delta / (n - 1)) / rms, crest / rms, l1 / e, l3 / e);
    }
    return {
      rms: [Math.log(Math.max(EPS, Math.sqrt(sum / channels.length)))],
      full: v,
    };
  }
  function solve(L, b) {
    const x = b.slice();
    for (let i = 0; i < x.length; i++) {
      for (let j = 0; j < i; j++) x[i] -= L[i][j] * x[j];
      x[i] /= L[i][i];
    }
    for (let i = x.length - 1; i >= 0; i--) {
      for (let j = x.length - 1; j > i; j--) x[i] -= L[j][i] * x[j];
      x[i] /= L[i][i];
    }
    return x;
  }
  const dot = (x, y) => x.reduce((d, v, i) => d + v * y[i], 0);
  function makeModel(records, method, labels) {
    const xs = records.map((r) => (method === "rms" ? r.f.rms : r.f.full));
    const p = xs[0].length,
      n = xs.length,
      idx = records.map((r) => labels.indexOf(r.label));
    const mu = zero(p),
      sigma = zero(p);
    for (let x of xs) for (let j = 0; j < p; j++) mu[j] += x[j] / n;
    for (let x of xs)
      for (let j = 0; j < p; j++) sigma[j] += (x[j] - mu[j]) ** 2 / n;
    for (let j = 0; j < p; j++)
      sigma[j] = sigma[j] < EPS ** 2 ? 1 : Math.sqrt(sigma[j]);
    const z = xs.map((x) => x.map((val, j) => (val - mu[j]) / sigma[j]));
    const centers = labels.map(() => zero(p)),
      counts = zero(labels.length);
    for (let i = 0; i < n; i++) {
      counts[idx[i]]++;
      for (let j = 0; j < p; j++) centers[idx[i]][j] += z[i][j];
    }
    for (let k = 0; k < labels.length; k++)
      for (let j = 0; j < p; j++) centers[k][j] /= counts[k];
    let weights = centers;
    if (method === "lda") {
      const L = Array.from({ length: p }, () => zero(p));
      for (let i = 0; i < n; i++) {
        let d = z[i].map((v, j) => v - centers[idx[i]][j]);
        for (let j = 0; j < p; j++)
          for (let k = 0; k <= j; k++) L[j][k] += d[j] * d[k];
      }
      for (let j = 0; j < p; j++)
        for (let k = 0; k <= j; k++) {
          let a = (L[j][k] * 0.75) / (n - labels.length) + (j === k ? 0.25 : 0);
          for (let h = 0; h < k; h++) a -= L[j][h] * L[k][h];
          L[j][k] = j === k ? Math.sqrt(a) : a / L[k][k];
        }
      weights = centers.map((m) => solve(L, m));
    }
    const intercept = centers.map((m, k) => -0.5 * dot(m, weights[k]));
    // Fold train-only standardization into the exported affine readout.
    const w = weights.map((row) => row.map((v, i) => v / sigma[i]));
    const b = intercept.map((x, i) => x - dot(w[i], mu));
    return { method, w, b };
  }
  function infer(f, model, labels) {
    const x = model.method === "rms" ? f.rms : f.full;
    const scores = model.w.map((w, k) => dot(w, x) + model.b[k]);
    if (!scores.every(Number.isFinite)) T.fail("number", "model");
    let order = scores
      .map((v, i) => i)
      .sort((a, b) => scores[b] - scores[a] || a - b);
    return {
      answer: labels[order[0]],
      gap: scores[order[0]] - scores[order[1]],
      scores,
    };
  }
  const required = ["window_id", "group_id", "split", "label", "t_us"];
  function parseWindows(text) {
    if (typeof text !== "string" || !text.trim() || text.length > T.MAX_FILE)
      T.fail("size");
    const lines = text
      .replace(/^\uFEFF/, "")
      .trimEnd()
      .split(/\r\n|\r|\n/);
    if (lines.length > 500001) T.fail("size");
    const head = T.cells(lines[0], 1),
      first = head[5] === "trial_id" ? 6 : 5,
      names = head.slice(first),
      d = names.length;
    if (
      !d ||
      d > 16 ||
      new Set(names).size !== d ||
      !required.every((x, i) => head[i] === x)
    )
      T.fail("header", required.join(",") + ",s1,...");
    if ((lines.length - 1) * d > 2000000) T.fail("size", "2,000,000");
    const check = (x, line) => {
      if (!/^[\p{L}\p{N}_][\p{L}\p{N}_. ()-]{0,47}$/u.test(x))
        T.fail("identifier", line);
      return x;
    };
    names.forEach((x) => check(x, 1));
    const trials = new Map(), groups = new Map(),
      records = new Map();
    for (let i = 1; i < lines.length; i++) {
      const no = i + 1,
        c = T.cells(lines[i], no);
      if (c.length !== head.length) T.fail("csv", no);
      const [id, group, role, label, ts] = c;
      const trial = first === 6 ? c[5] : group;
      check(trial, no);

      if (!["train", "test"].includes(role) && !/^fold([1-9]|10)$/.test(role))
        T.fail("split", no);
      let r = records.get(id);
      if (!r) {
        check(id, no);
        check(group, no);
        if (role !== "test" || label) check(label, no);
        if (groups.has(group) && groups.get(group) !== role)
          T.fail("leak", group);
        groups.set(group, role);
        if (records.size >= 5000) T.fail("size", 5000);
        r = {
          id,
          group, trial,
          role,
          label,
          start: T.number(ts, no),
          dt: null,
          channels: Array.from({ length: d }, () => []),
        };
        records.set(id, r);
      }
      if (r.trial !== trial || r.label !== label || r.group !== group || r.role !== role)
        T.fail("split", no);
      if (trials.has(trial) && trials.get(trial) !== role) T.fail("leak", "trial_id " + trial);
      trials.set(trial, role);
      const j = r.channels[0].length,
        t = T.number(ts, no);
      if (j >= 4096) T.fail("size", "4096");
      if (j === 1) r.dt = t - r.start;
      if (
        j &&
        (r.dt < 0.001 ||
          r.dt > 1e7 ||
          Math.abs(t - r.start - r.dt * j) > Math.max(1e-7, r.dt * 1e-6))
      )
        T.fail("grid", no + " / " + id);
      for (let k = 0; k < d; k++) {
        let v = T.number(c[k + first], no);
        if (Math.abs(v) > 1e9) T.fail("number", no);
        r.channels[k].push(v);
      }
    }
    if (!records.size) T.fail("empty");
    const list = Array.from(records.values()),
      n = list[0].channels[0].length,
      dt = list[0].dt;
    if (n < 8) T.fail("short", list[0].id);
    for (const r of list) {
      if (n !== r.channels[0].length || Math.abs(r.dt - dt) > dt * 1e-7)
        T.fail("equalWindows", r.id);
      r.f = vector(r.channels);
    }
    const train = list.filter((x) => x.role === "train"),
      test = list.filter((x) => x.role === "test");
    if (train.length + test.length !== list.length) {
      const folds = [...new Set(list.map((x) => x.role))].sort(
        (a, b) => Number(a.slice(4)) - Number(b.slice(4)),
      );
      if (train.length || test.length || folds.length < 2)
        T.fail("split", "fold");
      return { list, folds, n, dt, names };
    }
    if (!test.length) T.fail("split", "test");
    return { train, test, n, dt, names };
  }
  function summarize(test, model, labels) {
    const predictions = test.map((r) => infer(r.f, model, labels));
    return tally(test, predictions, labels);
  }
  function tally(test, predictions, labels) {
    const matrix = labels.map(() => zero(labels.length));
    let total = 0,
      correct = 0;
    for (let i = 0; i < test.length; i++) {
      const expected = test[i].label;
      if (expected === "") continue;
      const k = labels.indexOf(expected);
      if (k < 0) T.fail("label", expected);
      if (test[i].exclusion) continue;
      const j = labels.indexOf(predictions[i].answer);
      matrix[k][j]++;
      total++;
      correct += +(k === j);
    }
    const recall = matrix.map((row, i) => {
      const n = row.reduce((s, x) => s + x, 0);
      return n ? row[i] / n : null;
    });
    const balanced = recall.includes(null)
      ? null
      : recall.reduce((s, x) => s + x, 0) / labels.length;
    return {
      predictions,
      matrix,
      correct,
      total,
      recall,
      balanced,
      rate: total ? correct / total : null,
    };
  }

  const MAGIC = "ILTOUCH-READOUT/1",
    sig = (x) => T.sha(JSON.stringify(x));
  const manifest = async (p) =>
    JSON.stringify({ payload: p, sha256: await sig(p) });
  async function loadModel(str) {
    let v;
    try {
      v = JSON.parse(str);
    } catch {
      T.fail("format", "model JSON");
    }
    const p = v?.payload;
    if (!p || p.version !== MAGIC || p.engine !== T.ENGINE) T.fail("version");
    if (v.sha256 !== (await sig(p))) T.fail("hash");
    const valid = (x) =>
      typeof x === "string" &&
      /^[\p{L}\p{N}_][\p{L}\p{N}_. ()-]{0,47}$/u.test(x);
    if (
      !Number.isFinite(p.dt) ||
      p.dt < 0.001 ||
      p.dt > 1e7 ||
      !Number.isInteger(p.n) ||
      p.n < 8 ||
      p.n > 4096
    )
      T.fail("format", "model");
    for (let arr of [p.labels, p.names]) {
      if (
        !Array.isArray(arr) ||
        !arr.length ||
        arr.length > 16 ||
        !arr.every(valid) ||
        new Set(arr).size !== arr.length
      )
        T.fail("format", "model fields");
    }
    if (
      p.labels.length < 2 ||
      !Array.isArray(p.counts) ||
      p.counts.length !== p.labels.length ||
      !p.counts.every((v) => Number.isInteger(v) && v >= 2 && v <= 5000)
    )
      T.fail("format", "counts");
    const digest = (x) => typeof x === "string" && /^[0-9a-f]{64}$/.test(x);
    for (const arr of [p.seen, p.groups, p.trials, p.centered, p.rounded])
      if (
        !Array.isArray(arr) ||
        arr.length < 1 ||
        arr.length > 5000 ||
        !arr.every(digest)
      )
        T.fail("format", "hashes");
    if (p.centered.length !== p.seen.length || p.rounded.length !== p.seen.length) T.fail("format", "audit");
    if (p.counts.reduce((s, x) => s + x, 0) !== p.seen.length)
      T.fail("format", "counts");
    if (!Array.isArray(p.models) || p.models.length !== CODES.length)
      T.fail("format", "models");
    p.models.forEach((m, k) => {
      const check = (x, n) =>
        Array.isArray(x) &&
        x.length === n &&
        x.every((v) => Number.isFinite(v) && Math.abs(v) < 1e20);
      if (
        m.method !== CODES[k] ||
        !check(m.b, p.labels.length) ||
        !Array.isArray(m.w) ||
        m.w.length !== p.labels.length ||
        !m.w.every((row) => check(row, k === 0 ? 1 : 5 * p.names.length))
      )
        T.fail("format", "model weights");
    });
    return p;
  }
  async function windows(text, rawModel = "") {
    const input = parseWindows(text);
    if (!input.folds) return fit(input, rawModel);
    if (rawModel) T.fail("externalModel");
    const { list, n, dt, names } = input,
      folds = [];
    for (const role of input.folds) {
      const train = list.filter((v) => v.role !== role),
        test = list.filter((v) => v.role === role);
      const result = await fit({ train, test, n, dt, names }, "");
      folds.push({ role, ...result });
    }
    const labels = folds[0].p.labels;
    const test = folds.flatMap((x) => x.test);
    const summaries = CODES.map((_, i) =>
      tally(
        test,
        folds.flatMap((x) => x.summaries[i].predictions),
        labels,
      ),
    );
    return {
      p: { names, n, dt, labels },
      test,
      summaries,
      folds,
      duplicates: folds[0].duplicates,
    };
  }
  // Remove a channel's DC offset without adding its large baseline repeatedly.
  const shapeKey = (v, scale) => sig(v.channels.map(c => {
    const delta = c.map(x => x - c[0]);
    const dc = delta.reduce((a,b) => a + b, 0) / c.length;
    return delta.map(x => Math.round((x - dc) * scale));
  }));
  async function fit({ train, test, dt, n, names }, rawModel) {
    let p;
    if (rawModel) {
      if (train.length) T.fail("externalModel");
      p = await loadModel(rawModel);
      if (
        p.n !== n ||
        Math.abs(dt - p.dt) > dt * 1e-7 ||
        JSON.stringify(names) !== JSON.stringify(p.names)
      )
        T.fail("equalWindows", "model");
    } else {
      const labels = [...new Set(train.map((r) => r.label))].sort();
      const counts = labels.map(
        (x) => train.filter((r) => r.label === x).length,
      );
      if (labels.length < 2 || labels.length > 16 || counts.some((k) => k < 2))
        T.fail("training");
      const models = CODES.map((m) => makeModel(train, m, labels));
      const seen = await Promise.all(train.map((v) => sig(v.channels))),
        groups = await Promise.all(
          [...new Set(train.map((r) => r.group))].map(sig),
        );
      p = {
        version: MAGIC,
        engine: T.ENGINE,
        labels,
        n,
        dt,
        names,
        models,
        counts,
        seen,
        trials: await Promise.all([...new Set(train.map(v => v.trial))].map(sig)),
        centered: await Promise.all(train.map(v => shapeKey(v, 1e8))),
        rounded: await Promise.all(train.map(v => shapeKey(v, 1e3))),
        groups,
      };
    }
    const seen = new Set(p.seen),
      used = new Set(p.groups),
      testKeys = await Promise.all(test.map((v) => sig(v.channels)));
    const ids = [...new Set(test.map((v) => v.group))],
      held = await Promise.all(ids.map(sig));
    for (let i = 0; i < ids.length; i++)
      if (used.has(held[i])) T.fail("leak", ids[i]);
    const trials = new Set(p.trials), exact = new Set(p.centered), coarse = new Set(p.rounded);
    await Promise.all(test.map(async (v,i) => {
      if (seen.has(testKeys[i])) T.fail("leak", "raw " + v.id);
      if (trials.has(await sig(v.trial))) T.fail("leak", "trial_id " + v.trial);
      const fine = await shapeKey(v, 1e8);
      const span = Math.max(...v.channels.map(c => Math.max(...c) - Math.min(...c)));
      v.exclusion = exact.has(fine) ? "centered_match" :
        span >= 0.1 && coarse.has(await shapeKey(v, 1e3)) ? "rounded_candidate" : "";
    }));
    const summaries = p.models.map((m) => summarize(test, m, p.labels));
    const duplicates =
      p.seen.length - seen.size + testKeys.length - new Set(testKeys).size;
    return { p, test, summaries, duplicates };
  }
  function windowOutput(result) {
    const { p, test, summaries } = result;
    const pred = [
      [
        "window_id",
        "group_id",
        "split",
        "label",
        "method",
        "prediction",
        "margin",
        "correct",
        ...p.labels.map((k) => "score_" + k), "trial_id","start_us","excluded_reason",
      ],
    ];
    const conf = [
      [
        "method",
        "from",
        "to",
        "count",
        "total_scored",
        "accuracy",
        "mean_recall",
        "recall_from",
      ],
    ];
    summaries.forEach((r, i) => {
      const m = CODES[i];
      for (let j = 0; j < test.length; j++) {
        const v = test[j],
          h = r.predictions[j];
        pred.push([
          v.id,
          v.group,
          v.role,
          v.label,
          m,
          h.answer,
          h.gap,
          v.label && !v.exclusion ? +(v.label === h.answer) : null,
          ...h.scores, v.trial, v.start, v.exclusion,
        ]);
      }
      for (let a = 0; a < p.labels.length; a++)
        for (let b = 0; b < p.labels.length; b++)
          conf.push([
            m,
            p.labels[a],
            p.labels[b],
            r.matrix[a][b],
            r.total,
            r.rate,
            r.balanced,
            r.recall[a],
          ]);
    });
    return { predictions: T.csv(pred), confusion: T.csv(conf) };
  }
  Object.assign(T, {
    CODES,
    parseWindows,
    vector,
    loadModel,
    windows,
    manifest,
    windowOutput,
  });
})(globalThis.ILTouch);
