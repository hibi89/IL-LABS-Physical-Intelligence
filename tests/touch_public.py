"""Public force signal interoperability only. No onset labels or accuracy claims.
R. Kaufmann et al. (2021), DataverseNO, https://doi.org/10.18710/TKS7SI CC0 1.0.
Only the two numerical columns are used. Unit definitions follow 00_ReadMe.txt.
"""

import argparse
import csv
import hashlib
import io
import math
import json
from decimal import Decimal
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "tests/data/touch/hammer-force.csv"


def convert(directory):
    parts = []
    for name, digest in [
        ("time", "cc1a6869b4c360e5d82fe46fc2dfd8c7"),
        ("force", "a379b24c636cc462f9cd0cb79180db13"),
    ]:
        raw = (directory / f"hammer_{name}.txt").read_bytes()
        if hashlib.md5(raw, usedforsecurity=False).hexdigest() != digest:
            raise ValueError(name)
        parts.append([Decimal(x) for x in raw.decode().splitlines()])
    rows = ["record_id,t_us,channel,value,unit"]
    for t, y in zip(*parts, strict=True):
        rows.append(f"NTNU-1,{t*1000000:f},hammer,{y:f},N")
    return "\n".join(rows) + "\n"


def verify(text):
    data = list(csv.DictReader(io.StringIO(text)))
    assert len(data) == 243
    x = [float(r["t_us"]) for r in data]
    y = [float(r["value"]) for r in data]
    tpeak = x[y.index(max(y))]
    rms = math.sqrt(math.fsum(v * v for v in y) / len(y))
    impulse = math.fsum(
        (y[i] + y[i - 1]) * 0.5 * (x[i] - x[i - 1]) * 1e-6 for i in range(1, len(y))
    )
    code = """
    const T=require("./src/iltouch/node.cjs"), raw=require("fs").readFileSync(0,"utf8");
    const d=T.toData(raw,"",{name:"hammer-force.csv"});
    const c={...T.sample(),...d};c.a.threshold=10;c.b.threshold=10;
    const s=T.study(c),t=s.list[0].ta;
    if(s.a.rate!==null||s.b.rate!==null||t.unit!=="N")throw Error("incorrect grading");
    const m=T.measure(t,t.start,T.end(t));
    console.log(JSON.stringify({m,first:s.list[0].a.hits[0].at}));
    """
    result = json.loads(
        subprocess.check_output(["node", "-e", code], input=text.encode(), cwd=ROOT)
    )
    m = result["m"]
    for k, v in {
        "peak": max(y),
        "peakAt": tpeak,
        "impulse_Ns": impulse,
        "rms": rms,
        "n": 243,
    }.items():
        assert math.isclose(m[k], v, rel_tol=1e-10, abs_tol=1e-10), (k, m[k], v)
    first = x[next(i for i, v in enumerate(y) if v >= 10)]
    assert abs(result["first"] - first) < 1e-6
    print(
        json.dumps(
            dict(
                n=len(y),
                max_N=max(y),
                time_us=tpeak,
                rms_N=rms,
                raw_Ns=impulse,
                first_above_10_N_us=first,
                score=None,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--originals", type=Path)
    parser.add_argument("--create", action="store_true")
    a = parser.parse_args()
    if a.originals:
        new = convert(a.originals)
        if a.create:
            SAMPLE.parent.mkdir(parents=True, exist_ok=True)
            SAMPLE.write_text(new, encoding="utf-8", newline="\n")
        assert SAMPLE.read_text() == new
    verify(SAMPLE.read_text())
