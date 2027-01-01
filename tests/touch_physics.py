"""Independent TOUCH01 baselines: SI state-space reference and analytic step/noise."""

import json
import subprocess
from pathlib import Path
from itertools import product

import numpy as np
from scipy.linalg import expm

ROOT = Path(__file__).resolve().parents[1]


def js(body, payload):
    cmd = (
        "const T=require('./src/iltouch/node.cjs');const args=JSON.parse(require('fs').readFileSync(0,'utf8'));"
        + body
    )
    return json.loads(
        subprocess.check_output(
            ["node", "-e", cmd], input=json.dumps(payload).encode(), cwd=ROOT
        )
    )


def matrices(m, k, z, c):
    mass = m * 1e-9
    K = k * np.array([[1 + c, -c], [-c, 1 + c]])
    A = np.zeros((6, 6))
    A[:2, 2:4] = np.eye(2)
    A[2:4, :2] = -K / mass
    A[2:4, 2:4] = -np.eye(2) * 2 * z * np.sqrt(k / mass)
    A[2:4, 4:6] = np.eye(2) / mass
    return A, K


def main():
    params = []
    for (mass, k, z), dt, c, l in product(
        [(0.5, 100, 0.35), (0.1, 500, 0.03), (10, 5, 0.95)],
        [0.25, 0.5, 1.0, 2.0, 5.0],
        [0, 0.02, 0.4, 1],
        [0, 0.25, 1.0],
    ):
        params.append([mass, k, z, dt, c, l])
    u = np.random.default_rng(11).normal(0, 70, (90, 2))
    noise_n = 200000
    data = js(
        """
    const [params,u,N]=args;
    let grid=params.map(([mass,stiffness,damping,dt,c,l])=>{
    let sensor={mass,stiffness,damping,coupling:c*100,leak:l*100};
    const f=T.oscillator(sensor,dt,0,7);
    const flt=T.pickup(sensor,dt,0,7,55);
    const modes=T.mechanics(sensor,dt,300);
    return [u.map(([d,e])=>f(d,e)),modes,u.map(([d,e])=>flt(d,e)),modes.map(m=>T.filtered(m,dt,55))]});
    const p=T.sample(),f=T.oscillator(p.sensorA,1,300,11);
    const t=Array.from({length:N},()=>f(0,0)),mean=t.reduce((a,b)=>a+b)/N;
    const curves=[1,.5,.25].map(dt=>{
        const c=T.sample();Object.assign(c.source,{noise:0,temp:0,dt,bits:20});
        return Array.from(T.impactTrace(c,c.sensorA,"pair",0).values).filter((x,i)=>(i+1)%(1/dt)===0)
    });
    console.log(JSON.stringify([grid,[mean,t.reduce((a,b)=>a+b*b,0)/N-mean*mean],curves]));
    """,
        [params, u.tolist(), noise_n],
    )
    worst = covmax = filtermax = 0
    for (mass, k, z, dt, c, l), (observed, mods, filtered, fmods) in zip(
        params, data[0]
    ):
        A, K = matrices(mass, k, z, c)
        M = expm(A * dt * 1e-6)
        # SI state with forces in newtons. Output in nm.
        y = np.zeros(6)
        ref = []
        for d, e in u:
            y[4:] = np.array([d + l * e, (1 - l) * e]) * 1e-9
            y = M @ y
            ref.append(y[0] * 1e9)
        worst = max(worst, float(np.max(np.abs(np.array(ref) - observed))))
        aug = np.zeros((7, 7))
        aug[:6, :6] = A
        aug[6, 0] = 2 * np.pi * 55000
        aug[6, 6] = -aug[6, 0]
        M = expm(aug * dt * 1e-6)
        state = np.zeros(7)
        for (d, e), v in zip(u, filtered):
            state[4:6] = np.array([d + l * e, (1 - l) * e]) * 1e-9
            state = M @ state
            filtermax = max(filtermax, abs(v - state[6] * 1e9))
        for j, m in enumerate(mods):
            r = fmods[j]
            fm = np.array(r["M"])
            cov = np.array(r["P"]) * m["sigma"] ** 2
            noise = np.array(r["noise"])
            covmax = max(
                covmax, float(np.max(np.abs(cov - fm @ cov @ fm.T - noise @ noise.T)))
            )
            a, b, d = m["a"], m["b"], m["d"]
            mat = np.array([[a, b], [-b, d]])
            q, r, s = m["L"]
            L = np.array([[q, 0], [r, s]])
            P = 1.380649e-23 * 300 * 1e18 / (k * (1 + 2 * j * c)) * np.eye(2)
            covmax = max(covmax, float(np.max(np.abs(P - mat @ P @ mat.T - L @ L.T))))
    _, K = matrices(0.5, 100, 0.35, 0.02)
    var = 1.380649e-23 * 300 * 1e18 * np.linalg.inv(K)[0, 0]
    mean, v = data[1]
    error = abs(v / var - 1)
    signals = np.array(data[2])
    step = [np.max(abs(x - signals[-1])) for x in signals[:2]]
    # Independent static capacity and piecewise drop in friction (no noise).
    slip = js(
        """let c=T.sample('slip');Object.assign(c.slip,{common:0,noise:0});console.log(JSON.stringify(Array.from(T.slipTrace(c,'slide',0).values)));""",
        [],
    )
    q = np.exp(-0.5)
    vref = np.maximum(0, np.arange(1000) - 199) * (9.81 - 6 * 0.18 / 0.25)
    vfilter = np.convolve(vref, (1 - q) * q ** np.arange(1000))[:1000]
    vdelta = np.max(abs(vfilter - slip))
    print(
        json.dumps(
            dict(
                reference_trajectories=len(params),
                max_error_nm=worst,
                filter_max_nm=filtermax,
                max_cov_error_nm2=covmax,
                thermal_samples=noise_n,
                thermal_mean_nm=mean,
                thermal_variance_relative_error=error,
                one_half_vs_quarter_us_nm=step,
                max_slip_error_mm_s=vdelta,
            ),
            indent=2,
        )
    )
    assert filtermax < 1e-7 and worst < 1e-7 and covmax < 1e-15
    assert abs(mean) < 0.0002 and error < 0.05
    assert step[1] < step[0] < 0.01 and vdelta < 1e-8


if __name__ == "__main__":
    main()
