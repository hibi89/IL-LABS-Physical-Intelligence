"use strict";
((T) => {
  // Streaming readout. No labels, record names, event counts or future samples.
  function read(values, start, dt, base, g, cost, withScore = false) {
    const n = values.length,
      cascade = g.method === "cascade",
      smooth = g.method === "smooth";
    if (base >= n) T.fail("baseline", base);
    let zero = 0;
    for (let i = 0; i < base; i++) zero += values[i] / base;
    const score = withScore ? new Float64Array(n) : null;
    const threshold = g.threshold,
      trigger = threshold * (cascade ? 0.55 : 1);
    const size = cascade ? 64 : smooth ? 4 : 1;
    const buf = new Float64Array(size);
    let armed = true,
      dead = -Infinity,
      last = 0,
      high = 0,
      waiting = null,
      op = base * 2,
      reads = 0,
      writes = smooth || cascade ? n - base : 0;
    let pendingStart = 0,
      peakQueue = 0,
      lastFilter = 0;
    const hits = [];
    const finish = (i, mark, power, first, second) => {
      hits.push({
        at: start + mark * dt,
        ready: start + i * dt,
        value: power,
        first,
        second,
      });
      dead = start + mark * dt + g.hold;
      armed = false;
      high = 0;
      waiting = null;
    };
    for (let i = base; i < n; i++) {
      let x = values[i] - zero;
      if (g.polarity === "absolute") x = Math.abs(x);
      else if (g.polarity === "negative") x = -x;
      const p = i % size;
      let filter = x;
      if (smooth) {
        last += x - buf[p];
        filter = last / 4;
        reads++;
        op += 3;
      } else if (cascade) {
        // Only an inexpensive present/past trigger runs continuously.
        filter = (x + buf[(i + 63) % 64]) / 2;
        reads++;
        op += 2;
      }
      buf[p] = x;
      lastFilter = filter;
      if (score) score[i] = filter;
      op += 5;
      if (waiting) {
        const a = waiting;
        a.peak = Math.max(a.peak, filter);
        if (filter >= 0.72 * threshold) a.above++;
        const elapsed = i - a.i;
        if (elapsed === 3) {
          // Short first read. Resolve obvious pulses before a second 64-sample inspection.
          if (a.peak >= threshold * 1.15 && a.above >= 2)
            finish(i, a.mark, a.peak, "hit", null);
          else if (a.peak < 0.72 * threshold)
            finish(i, a.mark, a.peak, "reject", null);
          else a.escalate = true;
        } else if (elapsed === 8) {
          // Reject isolated spikes even when a long pre-trigger window contains older peaks.
          let rms2 = 0,
            count = 0;
          for (let j = 9; j < 64 && i - j >= base; j++) {
            let q = buf[(i - j + 64) % 64];
            rms2 += q * q;
            count++;
          }
          const floor = Math.sqrt(rms2 / Math.max(1, count));
          const verdict =
            a.peak >= threshold && a.above >= 2 && a.peak > 1.25 * floor
              ? "hit"
              : a.peak < 0.88 * threshold || a.above < 2
                ? "reject"
                : "hold";
          finish(i, a.mark, a.peak, "stage2", verdict);
        }
        continue;
      }
      if (!armed) {
        if (filter <= trigger * 0.45) armed = true;
        if (!armed) continue;
      }
      if (start + i * dt < dead || filter < trigger) {
        high = 0;
        continue;
      }
      if (++high < g.debounce) continue;
      let mark = i - high + 1;
      if (cascade)
        waiting = {
          i,
          mark,
          peak: filter,
          above: +(filter >= 0.72 * threshold),
          escalate: false,
        };
      else finish(i, mark, filter, "hit", null);
    }
    if (waiting)
      finish(
        n - 1,
        waiting.mark,
        waiting.peak,
        waiting.escalate ? "stage2" : "hold",
        waiting.escalate ? "hold" : null,
      );
    else if (high > 0) finish(n - 1, n - high, lastFilter, "hold", null);
    if (hits.length > 25000) T.fail("flood", hits.length);
    // Independent records begin asleep. Calls coalesce only while the CPU is busy.
    let busy = -Infinity,
      issued = 0,
      wakes = 0,
      cycles = 0,
      stage2 = 0,
      activeUs = 0,
      peakLag = 0;
    for (const h of hits) {
      const isSecond = !!h.second;
      const release = isSecond
        ? Math.min(h.ready, h.at + (g.debounce + 2) * dt)
        : h.ready;
      let awake = release > busy;
      if (awake) wakes++;
      const begin = Math.max(release, busy) + (awake ? cost.wakeTime : 0);
      const stage1 = cascade ? 120 : 28;
      const extra = isSecond ? 640 + cost.recheck : 0;
      const end1 = begin + stage1 / cost.clock;
      const end = isSecond
        ? Math.max(end1, h.ready) + extra / cost.clock
        : end1;
      // Charge any idle period waiting for the last samples at the idle rate.
      activeUs += (stage1 + extra) / cost.clock;
      busy = end;
      cycles += stage1 + extra;
      stage2 += +isSecond;
      // Each live job reserves one snapshot slot before the CPU can wake.
      // Cascade reserves room for both transfers even when it resolves early.
      while (
        pendingStart < hits.length &&
        hits[pendingStart].decision <= release
      )
        pendingStart++;
      peakQueue = Math.max(peakQueue, ++issued - pendingStart);
      const moved = isSecond ? 68 : cascade ? 4 : 1;
      writes += moved;
      reads += moved + (cascade ? moved : 0);
      h.release = release;
      h.begin = begin;
      h.transfer = moved;
      h.queued = issued - pendingStart;
      h.decision = end;
      h.state = h.second || h.first;
      h.wake = awake;
      peakLag = Math.max(peakLag, end - h.at);
    }
    const span = Math.max(n * dt, busy - start + dt);
    return {
      hits,
      score,
      zero,
      trigger,
      threshold,
      stats: {
        duration: n * dt,
        span,
        wakes,
        stage1: hits.length,
        stage2,
        cycles,
        reads,
        writes,
        peakQueue,
        samples: n,
        // Aligned 32-bit signal words. No code, stack, driver or job descriptors.
        bytes:
          ((smooth || cascade ? size : 0) + (cascade ? 68 : 1) * peakQueue) * 4,
        ops: op,
        activeUs,
        peakLag,
      },
    };
  }
  function budget(s, k, sideB) {
    const scale = s.span / 1e6;
    const parts = {
      front: k.front * scale,
      conditioning: k.conditioning * scale,
      extra: (sideB ? k.extra : 0) * scale,
      adc: (k.adc * s.samples) / 1e6,
      storage: ((s.reads + s.writes) * k.storage) / 1e6,
      gate: (s.ops * k.mac) / 1e6,
      compute: (s.cycles * k.cpu) / 1e6,
      wake: k.wake * s.wakes,
      idle:
        (k.idle * Math.max(0, s.span - s.activeUs - s.wakes * k.wakeTime)) /
        1e6,
      calibration: (k.cal * scale) / k.period,
    };
    const total = Object.values(parts).reduce((x, y) => x + y, 0);
    return { parts, total, power: total / scale };
  }
  Object.assign(T, { read, budget });
})(globalThis.ILTouch);
