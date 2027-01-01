"""Cross-check deterministic R2 thresholds using Python decimal arithmetic."""
from decimal import Decimal as D
from itertools import product
from pathlib import Path
import json
import subprocess

root = Path(__file__).resolve().parents[1]
cases, expected = [], []
for mass, gain, initial, mu in product(("0.5","1.25"), ("0.8","1.25"), (50,100), ("0.4","1")):
    m, g, u = map(D,(mass,gain,mu))
    load = m * D("11.81")
    friction = u * g * initial / 100
    for bound, delta in product((load/friction, D(15)/g),(-1,0,1)):
        force = float(bound + D("1e-12")*delta)
        f = D(str(force))
        cases.append(dict(mass=float(m), gain=float(g), initial=initial, mu=float(u),
                          force=force, area=500, cap=15, acc=2, dm=0, du=0, df=0,
                          speed=.25, travel=12, max=200, seed=11601))
        expected.append([int(f*friction < load), int(f*g > 15)])
js = """
const analyze = require('./src/ilgrip/model.js');
const rows = JSON.parse(require('fs').readFileSync(0,'utf8'));
console.log(JSON.stringify(rows.map(p=>{
  const r=analyze(p).current;
  return [r.probability.slip,r.probability.press,r.slip/10000,r.press/10000];
})));
"""
result = json.loads(subprocess.check_output(["node","-e",js],cwd=root,input=json.dumps(cases).encode()))
assert len(result)==len(expected)
for case, truth, actual in zip(cases,expected,result):
    assert actual == truth*2, (case,truth,actual)
print(len(cases), "decimal threshold cases OK")
