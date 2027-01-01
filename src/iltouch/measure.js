"use strict";
((T) => {
  // Inclusive endpoints. Measurements are post-processing, never detector inputs.
  function bounds(t, lo, hi) {
    const first = Math.max(0, Math.ceil((lo - t.start) / t.dt - 1e-8));
    const last = Math.min(
      t.values.length - 1,
      Math.floor((hi - t.start) / t.dt + 1e-8),
    );
    if (!Number.isFinite(first) || !Number.isFinite(last) || first >= last)
      T.fail("window");
    return [first, last];
  }
  function measure(t, lo, hi) {
    const [a, b] = bounds(t, lo, hi),
      v = t.values,
      n = b - a + 1;
    let min = a,
      max = a,
      peak = a,
      mean = 0,
      varSum = 0,
      sq = 0;
    for (let i = a; i <= b; i++) {
      let y = v[i],
        d = y - mean;
      mean += d / (i - a + 1);
      varSum += d * (y - mean);
      sq += y * y;
      if (y < v[min]) min = i;
      if (y > v[max]) max = i;
      if (Math.abs(y) > Math.abs(v[peak])) peak = i;
    }
    const at = (i) => t.start + i * t.dt;
    return {
      first: at(a),
      last: at(b),
      n,
      span: (b - a) * t.dt,
      startValue: v[a],
      endValue: v[b],
      change: v[b] - v[a],
      min: v[min],
      minAt: at(min),
      max: v[max],
      maxAt: at(max),
      ptp: v[max] - v[min],
      peak: v[peak],
      peakAt: at(peak),
      mean,
      rms: Math.sqrt(sq / n),
      sd: Math.sqrt(Math.max(0, varSum / n)),
      impulse_Ns:
        t.unit === "N" ? ((mean * n - 0.5 * (v[a] + v[b])) * t.dt) / 1e6 : null,
      travel_mm:
        t.unit === "mm/s"
          ? ((mean * n - 0.5 * (v[a] + v[b])) * t.dt) / 1e6
          : null,
    };
  }
  function spectrum(t, lo, hi) {
    const [a, b] = bounds(t, lo, hi),
      n = b - a + 1;
    if (n < 16) return null;
    const fs = 1e6 / t.dt,
      size = 2 ** Math.ceil(Math.log2(n)),
      real = new Float64Array(size),
      imag = new Float64Array(size);
    let sum = 0,
      mean = 0;
    for (let i = a; i <= b; i++) mean += (t.values[i] - mean) / (i - a + 1);
    for (let i = 0; i < n; i++) {
      const w = 0.5 - 0.5 * Math.cos((Math.PI * 2 * i) / (n - 1));
      sum += w;
      real[i] = w * (t.values[i + a] - mean);
    }
    // In-place radix-2 DIT transform, zero-padded once to the next power of two.
    for (let i = 1, j = 0; i < size; i++) {
      let m = size >> 1;
      for (; j & m; m >>= 1) j ^= m;
      j ^= m;
      if (i < j) {
        const q = real[i];
        real[i] = real[j];
        real[j] = q;
      }
    }
    for (let block = 2; block <= size; block *= 2) {
      const k = (-2 * Math.PI) / block,
        cs = Math.cos(k),
        sn = Math.sin(k),
        half = block / 2;
      for (let left = 0; left < size; left += block) {
        let x = 1,
          y = 0;
        for (let i = left; i < left + half; i++) {
          const j = i + half,
            u = x * real[j] - y * imag[j],
            v = y * real[j] + x * imag[j];
          real[j] = real[i] - u;
          imag[j] = imag[i] - v;
          real[i] += u;
          imag[i] += v;
          const w = cs * x - sn * y;
          y = sn * x + cs * y;
          x = w;
        }
      }
    }
    const amp = new Float64Array(size / 2 + 1),
      step = fs / size;
    let peak = 1;
    for (let i = 0; i <= size / 2; i++) {
      amp[i] =
        ((i === 0 || i === size / 2 ? 1 : 2) * Math.hypot(real[i], imag[i])) /
        sum;
      if (i && amp[i] > amp[peak]) peak = i;
    }
    return {
      amp,
      step,
      spacing: fs / n,
      peakHz: amp[peak] > 0 ? peak * step : null,
      maximum: amp[peak],
      size,
      n,
      fs,
    };
  }
  function compareSignals(t, r, lo, hi) {
    // No time warping, interpolated samples or best-lag search.
    if (t.unit !== r.unit || Math.abs(t.dt - r.dt) > 1e-8 * t.dt)
      T.fail("mismatch");
    let [a, b] = bounds(t, lo, hi);
    b = Math.min(b, r.values.length - 1);
    if (a >= b) T.fail("window");
    let sx = 0,
      sy = 0,
      sum = 0,
      xx = 0,
      yy = 0,
      xy = 0,
      max = 0,
      at = a;
    for (let i = a; i <= b; i++) {
      const x = t.values[i],
        y = r.values[i],
        delta = x - y,
        k = i - a + 1;
      const dx = x - sx,
        dy = y - sy;
      sx += dx / k;
      sy += dy / k;
      sum += delta * delta;
      xx += dx * (x - sx);
      yy += dy * (y - sy);
      xy += dx * (y - sy);
      if (Math.abs(delta) > max) {
        max = Math.abs(delta);
        at = i;
      }
    }
    const n = b - a + 1,
      den = Math.sqrt(xx * yy);
    return {
      first: t.start + a * t.dt,
      last: t.start + b * t.dt,
      n,
      rmse: Math.sqrt(sum / n),
      max,
      at: t.start + at * t.dt,
      correlation: den > 0 ? Math.max(-1, Math.min(1, xy / den)) : null,
    };
  }
  Object.assign(T, { bounds, measure, spectrum, compareSignals });
})(globalThis.ILTouch);
