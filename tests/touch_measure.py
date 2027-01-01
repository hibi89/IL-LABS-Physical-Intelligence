"""Cross-check every spectrum bin and interval statistics against NumPy."""

import json
from pathlib import Path
import subprocess
import numpy as np

root = Path(__file__).resolve().parents[1]
rng = np.random.default_rng(329)
payload = []
for n in (8, 15, 16, 17, 32, 61, 128, 370, 513, 1000, 4095, 8192, 131071):
    t = np.arange(n)
    y = 0.31 * np.sin(t * 0.1) + rng.normal(0, 0.02, n) + 2
    for series in [y, np.ones(n) * 3.75]:
        payload.append(dict(start=1.8, dt=0.25, unit="mm/s", values=series.tolist()))
code = """
const T=require('./src/iltouch/node.cjs'),fs=require("fs");
const z=JSON.parse(fs.readFileSync(0,'utf8')).map(t=>{
 const end=T.end(t),u={...t,values:t.values.map(x=>2*x+1)};
 const s=T.spectrum(t,t.start,end);
 return [T.measure(t,t.start,end),s?Array.from(s.amp):null,T.compareSignals(t,u,t.start,end)]
});console.log(JSON.stringify(z));
"""
result = json.loads(
    subprocess.check_output(
        ["node", "-e", code], input=json.dumps(payload).encode(), cwd=root
    )
)
bins = 0
delta = 0
for spec, (m, amp, d) in zip(payload, result, strict=True):
    x = np.array(spec["values"])
    n = len(x)
    assert m["n"] == n
    np.testing.assert_allclose(
        [m["sd"], m["ptp"], m["rms"], m["mean"], m["travel_mm"]],
        [
            np.std(x),
            np.ptp(x),
            np.sqrt(np.mean(x * x)),
            x.mean(),
            np.sum((x[1:] + x[:-1]) * 0.5) * 0.25e-6,
        ],
        rtol=1e-11,
        atol=1e-12,
    )
    np.testing.assert_allclose(
        [d["rmse"], d["max"]],
        [np.sqrt(np.mean((x + 1) ** 2)), np.max(abs(x + 1))],
        rtol=1e-10,
    )
    if np.ptp(x) > 0:
        assert abs(d["correlation"] - 1) < 1e-9
    else:
        assert d["correlation"] is None
    if n < 16:
        assert amp is None
    else:
        w = np.hanning(n)
        ref = (
            np.abs(np.fft.rfft((x - x.mean()) * w, 1 << (n - 1).bit_length()))
            * 2
            / w.sum()
        )
        ref[0] /= 2
        ref[-1] /= 2
        np.testing.assert_allclose(amp, ref, rtol=1e-9, atol=1e-10)
        delta = max(delta, float(np.max(abs(amp - ref))))
        bins += len(ref)
print(f"windows={len(result)} FFT bins={bins} max absolute difference={delta:.4g}")
