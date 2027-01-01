"use strict";
((T) => {
  const sum = (items, f) => items.reduce((s, x) => s + f(x), 0);
  const quantile = (xs, q) =>
    xs.length ? xs[Math.max(0, Math.ceil(q * xs.length) - 1)] : null;
  function interval(n, k) {
    if (n === 0) return null;
    const z = 1.95996398454,
      p = k / n,
      s = (z * z) / n,
      m = (p + s / 2) / (1 + s),
      h = (z * Math.sqrt((p * (1 - p) + s / 4) / n)) / (1 + s);
    return [Math.max(0, m - h), Math.min(1, m + h)];
  }
  function grade(t, r, c) {
    const got = r.hits.filter((e) => e.state === "hit"),
      held = r.hits.filter((e) => e.state === "hold").length;
    const flags = [];
    if (t.clipped > 0) flags.push("clip");
    if (c.data) {
      if (!t.band) flags.push("band");
      if (t.uncertainty === null) flags.push("uncertain");
      if (t.dt + (t.uncertainty || 0) > c.tolerance) flags.push("resolution");
      if (t.band && t.band * t.dt > 500000) flags.push("alias");
    }
    if (!t.labels || flags.some((x) => x !== "clip")) {
      return {
        status: t.labels ? "limited" : "unlabelled",
        flags,
        graded: false,
        alarms: got.length,
        held,
      };
    }
    const actual = t.labels.filter((e) => e.kind !== "echo");
    const direct = actual.length,
      echo = t.labels.some((e) => e.kind === "echo");
    const matches = [],
      misses = [],
      extras = [],
      latencies = [];
    // One-to-one monotone matching: earliest eligible prediction, no post-hoc relabelling.
    let j = 0,
      late = 0;
    for (let i = 0; i < direct; i++) {
      const event = actual[i],
        a = event.at;
      while (j < got.length && got[j].at < a - c.tolerance)
        extras.push(got[j++]);
      if (j === got.length || got[j].at > a + c.tolerance) {
        misses.push(event);
        continue;
      }
      const hit = got[j++];
      const deadline = (c.mode === "impact" ? actual[0].at : a) + c.deadline;
      const valid = hit.decision <= deadline;
      if (!valid) late++;
      else latencies.push(hit.decision - a);
      matches.push({ event, hit, valid, delay: hit.decision - a });
    }
    while (j < got.length) extras.push(got[j++]);
    const fp = extras.length,
      fn = misses.length,
      tp = matches.length - late;
    const second = direct >= 2,
      recontact = second
        ? +!matches.some((e) => e.event === actual[1] && e.valid)
        : 0;
    const fake = direct === 1 && echo;
    const badEcho = fake && got.length >= 2;
    const status =
      t.clipped > 0
        ? "saturated"
        : late
          ? "late"
          : held
            ? "hold"
            : fp && fn
              ? "both"
              : fn
                ? "miss"
                : fp
                  ? "false"
                  : "ok";
    return {
      graded: true,
      status,
      flags,
      direct,
      fp,
      fn,
      tp,
      late,
      held,
      alarms: got.length,
      second,
      recontact,
      fake,
      badEcho,
      quiet: direct === 0,
      latencies,
      matches,
      misses,
      extras,
    };
  }
  function one(t, c, which, detail = false) {
    const r = T.read(t.values, t.start, t.dt, c.base, c[which], c.cost, detail);
    const result = grade(t, r, c);
    const energy = T.budget(r.stats, c.cost, which === "b");
    return { ...r, result, energy };
  }
  function summarize(list, which) {
    const all = list.map((x) => x[which]);
    const stats = all.map((x) => x.stats),
      tot = {};
    for (const key of Object.keys(stats[0]))
      tot[key] = sum(stats, (x) => x[key]);
    tot.peakQueue = Math.max(...stats.map((x) => x.peakQueue));
    tot.bytes = Math.max(...stats.map((x) => x.bytes));
    tot.peakLag = Math.max(...stats.map((x) => x.peakLag));
    const costs = {};
    for (const key in all[0].energy.parts)
      costs[key] = sum(all, (x) => x.energy.parts[key]);
    const energy = sum(all, (x) => x.energy.total);
    const scored = all.map((x) => x.result).filter((x) => x.graded);
    const count = scored.length,
      exact = scored.filter((x) => x.status === "ok").length;
    const latencies = scored.flatMap((x) => x.latencies).sort((a, b) => a - b);
    const s = {
      all: list.length,
      count,
      exact,
      rate: count ? exact / count : null,
      ci: interval(count, exact),
      latencies,
      p50: quantile(latencies, 0.5),
      p95: quantile(latencies, 0.95),
      unscored: list.length - count,
      stats: tot,
      costs,
      energy,
      mean: energy / list.length,
      power: (energy * 1e6) / tot.span,
      perCorrect: count === list.length && exact ? energy / exact : null,
      alarms: sum(all, (x) => x.result.alarms),
      held: sum(all, (x) => x.result.held),
      saturation: all.filter((x) => x.result.flags.includes("clip")).length,
    };
    for (let key of [
      "tp",
      "fp",
      "fn",
      "late",
      "direct",
      "second",
      "recontact",
      "fake",
      "badEcho",
      "quiet",
    ])
      s[key] = sum(scored, (x) => +x[key]);
    s.quietFalse = scored.filter((x) => x.quiet && x.fp).length;
    s.miss = s.fn + s.late;
    s.okEvents = s.direct ? s.tp / s.direct : null;
    return s;
  }
  function compare(a, b) {
    const issues = [];
    if (a.count < a.all || b.count < b.all || !a.count) issues.push("coverage");
    if (a.saturation || b.saturation) issues.push("saturation");
    if (b.miss > a.miss || b.recontact > a.recontact) issues.push("moreMiss");
    if (b.fp > a.fp || b.badEcho > a.badEcho || b.quietFalse > a.quietFalse)
      issues.push("moreFP");
    if (b.held > a.held || b.exact < a.exact) issues.push("moreHold");
    if (b.late) issues.push("slow");
    if (b.energy >= a.energy - 1e-12) issues.push("costly");
    if (!b.direct || !b.tp) issues.push("weak");
    return issues;
  }
  function rank(x) {
    return !x.graded
      ? 0
      : (x.fn + x.late) * 5 +
          x.fp * 3 +
          x.held * 2 +
          (x.flags.includes("clip") ? 1 : 0);
  }
  function study(c) {
    T.validate(c);
    const list = [];
    let events = 0;
    for (const [ta, tb] of T.pairs(c)) {
      const a = one(ta, c, "a"),
        b = one(tb, c, "b");
      events += a.hits.length + b.hits.length;
      if (events > 60000) T.fail("flood", events);
      list.push({
        id: ta.id,
        ta,
        tb,
        a,
        b,
        index: list.length,
        rank: rank(b.result) * 1000000 + rank(a.result),
      });
    }
    if (!list.length) T.fail("empty");
    const a = summarize(list, "a"),
      b = summarize(list, "b"),
      issues = compare(a, b);
    let worst = list.reduce((w, x) => (x.rank > w.rank ? x : w));
    const dw = b.stats.wakes - a.stats.wakes;
    const breakEven = dw ? c.cost.wake + (a.energy - b.energy) / dw : null;
    return {
      list,
      a,
      b,
      issues,
      worst,
      breakEven: breakEven >= 0 ? breakEven : null,
    };
  }
  function focus(c, row) {
    return {
      ...row,
      a: one(row.ta, c, "a", true),
      b: one(row.tb, c, "b", true),
    };
  }
  Object.assign(T, {
    sum,
    quantile,
    interval,
    grade,
    one,
    summarize,
    compare,
    rank,
    study,
    focus,
  });
})(globalThis.ILTouch);
