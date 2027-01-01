"""Independent piecewise numerical integration and reverse-order quadrature."""

from math import inf
from random import Random
import json, subprocess, sys
from pathlib import Path
from scipy.integrate import quad
from scipy.optimize import brentq


def simulate(p, c):
    t = p["speed"] / p["acc"]
    r = p["ramp"] / 1000
    x = v = start = 0.0
    for dur, acc in [(t, p["acc"]), (p["cruise"], 0), (t, -p["acc"]), (p["hold"], 0)]:
        finish = start + dur
        for end in sorted({finish, r} if start < r < finish else {finish}):
            if end <= start:
                continue

            def grip(s):
                return c * (1 - max(0, 1 - s / r) * (1 - p["initial"] / 100))

            if v > 0 or 9.81 + acc > grip(start) + 1e-12:

                def acceleration(s):
                    return 9.81 + acc - grip(s) * p["kinetic"] / 100

                def velocity(s):
                    return v + quad(acceleration, start, s)[0]

                stop = end
                if velocity(end) < 0:
                    # For v0=0 remove the trivial root by dividing by elapsed time.
                    def avg(s):
                        return (
                            velocity(s)
                            if v
                            else (
                                velocity(s) / (s - start)
                                if s > start
                                else acceleration(start)
                            )
                        )

                    stop = brentq(avg, start, end, xtol=1e-14)
                x += quad(velocity, start, stop)[0] * 1000
                v = max(0, velocity(end))
                if x >= p["travel"]:
                    return p["travel"]
            start = end
    return x


def reference(p):
    F = p["force"]
    onset = (9.81 + p["acc"]) * 100 / p["initial"]
    lo, hi = 0, onset
    for _ in range(50):
        mid = (lo + hi) / 2
        if simulate(p, mid) < p["travel"]:
            hi = mid
        else:
            lo = mid

    def span(field, err):
        v = p[field]
        d = p[err] / 100
        return v * (1 - d), v * (1 + d)

    a, b = span("mass", "dm")
    l, h = span("mu", "du")
    k, z = span("gain", "df")
    cap = max(k, min(z, p["cap"] * p["area"] / (500 * F)))

    def under(threshold, upper):
        # Integrate over friction last. Inner integral is over mass and clipped gain.
        if upper <= k or threshold == 0:
            return 0.0

        def outer(mu):
            scale = threshold / (F * mu)
            cuts = [x / scale for x in (k, upper) if a < x / scale < b]
            return quad(
                lambda m: max(0, min(upper, m * scale) - k),
                a,
                b,
                points=cuts,
                epsabs=1e-13,
            )[0] / ((b - a) * (z - k))

        pts = [
            m * threshold / (F * g)
            for m in (a, b)
            for g in (k, upper)
            if l < m * threshold / (F * g) < h
        ]
        return quad(outer, l, h, points=pts, epsabs=1e-12, epsrel=1e-11)[0] / (h - l)

    pressure = (z - cap) / (z - k)
    return [under(onset, z), under(lo, z), pressure, pressure + under(onset, cap)]


def run():
    rng = Random(30411)
    u = rng.uniform
    cases = []
    for i in range(500):
        acc = u(0.5, 9)
        mass = u(0.08, 1.2)
        mu = u(0.15, 1.3)
        gain = u(0.6, 1.4)
        initial = u(25, 100)
        f = mass * (9.81 + acc) * 100 / (mu * gain * initial) * u(0.6, 1.25)
        area = u(100, 900)
        p = dict(
            mass=mass,
            mu=mu,
            area=area,
            cap=max(1, 500 * f * gain / area * u(0.6, 1.6)),
            force=f,
            max=1000,
            speed=u(0.01, 0.8),
            acc=acc,
            travel=u(1, 200),
            seed=i + 1,
            dm=u(0.1, 75),
            du=u(0.1, 90),
            df=u(0.1, 90),
            kinetic=u(10, 100),
            initial=initial,
            ramp=u(1, 800),
            cruise=u(0, 0.6),
            hold=u(0, 0.8),
            step=0.1,
            gain=gain,
        )
        cases.append(p)
    js = """
const engine=require('./src/ilgrip/model'),{riskModel}=require('./src/ilgrip/risk');
const cases=JSON.parse(require('fs').readFileSync(0,'utf8'));
console.log(JSON.stringify(cases.map((p,i)=>{
 const m=engine.motion(p),c=p.mu*p.gain*p.force/p.mass;
 let x=m.path(c);
 if(i>=80)return {x};
 const {slip,drop,press,fail,probability}=engine(p).current;
 return {x,risk:Object.values(probability),sample:[slip,drop,press,fail].map(v=>v/10000)}
})))
"""
    rows = json.loads(
        subprocess.check_output(["node", "-e", js], input=json.dumps(cases).encode())
    )
    errors = []
    samples = []
    motion = []
    records = []
    for i, (p, a) in enumerate(zip(cases, rows)):
        x = simulate(p, p["mu"] * p["gain"] * p["force"] / p["mass"])
        motion.append(abs(a["x"] - x))
        row = dict(id=i, ref_mm=x, js_mm=a["x"])
        if i < 80:
            y = reference(p)
            errors.extend(abs(v - w) for v, w in zip(a["risk"], y))
            samples.extend(abs(v - w) for v, w in zip(a["sample"], y))
            row.update(reference=y, js=a["risk"], sample=a["sample"])
        records.append(row)
    report = dict(
        paths=len(motion),
        partial=sum(0 < r["ref_mm"] < p["travel"] for r, p in zip(records, cases)),
        max_mm=max(motion),
        comparisons=len(errors),
        max_probability=max(errors),
        mean_probability=sum(errors) / len(errors),
        mean_sample=sum(samples) / len(samples),
        max_sample=max(samples),
    )
    print(report)
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(
            json.dumps(dict(summary=report, records=records), indent=1)
        )
    assert max(motion) < 1e-5 and max(errors) < 1e-6


if __name__ == "__main__":
    run()
