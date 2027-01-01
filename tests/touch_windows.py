"""TOUCH02, independent validation on user-supplied CC BY 4.0 Zenodo record 23949914.
See docs/TOUCH02.md for the protocol and attribution. No device or network access.
"""

from collections import defaultdict
from pathlib import Path
import argparse, csv, hashlib, io, json, subprocess, zipfile, re
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
LABELS = ["contact", "release", "slip"]
CODES = ["rms", "shape", "lda"]
EXPECTED = "10ca4478a542c3f254add97385bada41"


def crop(y, where):
    a = {"head": 0, "middle": (len(y) - 40) // 2, "tail": len(y) - 40}[where]
    return y[a : a + 40]


def dataset(archive):
    with archive.open("rb") as stream:
        h = hashlib.md5(usedforsecurity=False)
        for part in iter(lambda: stream.read(1 << 20), b""):
            h.update(part)
        if h.hexdigest() != EXPECTED:
            raise ValueError("Original Zenodo archive checksum mismatch")
    rows = defaultdict(list)
    by = defaultdict(list)
    with zipfile.ZipFile(archive) as z:
        for item in z.infolist():
            name = item.filename
            if not name.startswith("Dataset/textures_dataset/") or not name.endswith(
                ".txt"
            ):
                continue
            group, kind = re.fullmatch(
                r"trial_(\d+)_(\w+)\.txt", Path(name).name
            ).groups()
            group = int(group)
            folder = name.split("/")[2].split("_")[0]
            raw = z.read(item)
            assert raw.splitlines()[0].split() == [
                f"Sensor_{i+1}".encode() for i in range(8)
            ]
            x = np.loadtxt(io.BytesIO(raw), skiprows=1)
            assert x.shape[1] == 8 and 40 <= len(x) and np.isfinite(x).all()
            for region in ("head", "middle", "tail", "whole"):
                y = x if region == "whole" else crop(x, region)
                by[(region, hashlib.sha256(y.tobytes()).hexdigest())].append(
                    (group, kind)
                )
            rows[group].append((kind, folder, x))
    assert sum(map(len, rows.values())) == 450
    exclude = set(
        k
        for k, group in rows.items()
        if sorted((cls, folder) for cls, folder, _ in group) != [(k, k) for k in LABELS]
    )
    repeated = {k for v in by.values() if len(v) > 1 for k, _ in v}
    assert exclude == {51, 152, 153}
    assert repeated == {32, 51, 52, 82, 83, 85, 87, 116, 117}
    data = [
        (i, kind, x)
        for i in sorted(rows)
        if i not in (exclude | repeated)
        for kind, _, x in sorted(rows[i])
    ]
    assert len(data) == 420
    return data


def block(i):
    return min(2, (i - 1) // 50)


def to_signal(data, where, test, role_only=False):
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(
        [
            "window_id",
            "group_id",
            "split",
            "label",
            "t_us",
            *[f"sensor_{i+1}" for i in range(8)],
        ]
    )
    for j, (group, kind, seq) in enumerate(data):
        role = "test" if block(group) == test else "train"
        if role_only and role != "test":
            continue
        for a, vals in enumerate(crop(seq, where)):
            w.writerow(
                [
                    f"w{j+1:04d}",
                    f"g{group:03d}",
                    role,
                    "" if role_only else kind,
                    a * 500,
                    *[repr(float(x)) for x in vals],
                ]
            )
    return out.getvalue()


def feature(x):
    y = x - x.mean(axis=0)
    e = np.sum(y * y, axis=0)
    r = np.sqrt(e / len(y))
    high = r > 1e-12
    f = np.zeros((8, 5))
    f[:, 0] = np.log(np.maximum(1e-12, r))
    f[high, 1] = np.sqrt(np.mean(np.diff(y, axis=0) ** 2, axis=0))[high] / r[high]
    f[high, 2] = np.max(np.abs(y), axis=0)[high] / r[high]
    for j, lag in enumerate([1, 3]):
        f[high, j + 3] = (y[lag:] * y[:-lag]).sum(axis=0)[high] / e[high]
    return np.r_[np.log(max(1e-12, np.sqrt(np.mean(y * y)))), f.ravel()]


def reference(data, region, b):
    features = np.stack([feature(crop(y, region)) for _, _, y in data])
    groups = np.array([block(g) for g, _, _ in data])
    labels = np.array([LABELS.index(kind) for _, kind, _ in data])
    out = []
    for method in CODES:
        f = features[:, :1] if method == "rms" else features[:, 1:]
        x = f[groups != b]
        v = f[groups == b]
        y = labels[groups != b]
        true = labels[groups == b]
        mean, std = x.mean(axis=0), x.std(axis=0)
        std[std < 1e-12] = 1
        x = (x - mean) / std
        v = (v - mean) / std
        cent = np.stack([x[y == i].mean(axis=0) for i in range(3)])
        delta = v[:, None, :] - cent[None, :, :]
        if method == "lda":
            err = x - cent[y]
            cov = 0.75 * (err.T @ err) / (len(x) - 3) + np.eye(x.shape[1]) * 0.25
            scores = -0.5 * np.einsum(
                "ijk,kl,ijl->ij", delta, np.linalg.inv(cov), delta
            )
        else:
            scores = -0.5 * np.sum(delta * delta, axis=2)
        best = np.argmax(scores, axis=1)
        ordered = np.sort(scores, axis=1)
        m = np.zeros((3, 3), dtype=int)
        np.add.at(m, (true, best), 1)
        out.append((best, ordered[:, -1] - ordered[:, -2], m))
    return out


JS = r"""
const T=require("./src/iltouch/node.cjs"),fs=require("node:fs");
(async()=>{
 const src=fs.readFileSync(0,"utf8");
 const r=await T.windows(src);
 let out=r.summaries.map(m=>({matrix:m.matrix,guess:m.predictions.map(h=>[h.answer,h.gap])}));
 const model=await T.manifest(r.p);
 const block=src.trim().split("\n");
 const test=block.filter((l,i)=>i===0||l.split(",")[2]==="test").join("\n");
 const back=await T.windows(test,model);
 require('node:assert/strict').deepEqual(back.summaries,r.summaries);
 console.log(JSON.stringify({out,model}))
})().catch(e=>{console.error(e);process.exitCode=1});
"""


def run(archive, out):
    out.mkdir(parents=True, exist_ok=True)
    data = dataset(archive)
    rows = []
    decisions = []
    maxerr = 0
    for where in ["middle", "head", "tail"]:
        pooled = np.zeros((3, 3, 3), dtype=int)
        for b in range(3):
            raw = to_signal(data, where, b)
            ids = [(j, i, k) for j, (i, k, _) in enumerate(data) if block(i) == b]
            r = json.loads(
                subprocess.check_output(
                    ["node", "-e", JS], input=raw.encode(), cwd=ROOT
                )
            )
            if b == 2 and where == "middle":
                (out / "IntelliMan-windows.csv").write_text(
                    raw, encoding="utf-8", newline="\n"
                )
                (out / "IntelliMan-model.json").write_text(r["model"], encoding="utf-8")
                (out / "IntelliMan-blind.csv").write_text(
                    to_signal(data, where, b, True), encoding="utf-8", newline="\n"
                )
            for j, (best, margin, m) in enumerate(reference(data, where, b)):
                tested = r["out"][j]
                np.testing.assert_array_equal(tested["matrix"], m)
                assert [v[0] for v in tested["guess"]] == [LABELS[k] for k in best]
                error = float(
                    np.max(np.abs(margin - np.array([v[1] for v in tested["guess"]])))
                )
                maxerr = max(maxerr, error)
                assert error < 1e-5
                for (ix, g, k), guess in zip(ids, best, strict=True):
                    decisions.append(
                        [where, b + 1, CODES[j], f"w{ix+1:04d}", g, k, LABELS[guess]]
                    )
                pooled[j] += m
                rows.append(metrics(where, str(b + 1), CODES[j], m))
        for j, m in enumerate(pooled):
            result = metrics(where, "all", CODES[j], m)
            rows.append(result)
            print(",".join(map(str, result[:8])))
    print("Maximum independent margin error", maxerr)
    with (out / "results.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            [
                "region",
                "block",
                "method",
                "n",
                "correct",
                "balanced",
                "miss_slip",
                "extra_slip",
                *[a + "_as_" + b for a in LABELS for b in LABELS],
            ]
        )
        w.writerows(rows)
    with (out / "predictions.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            ["region", "block", "method", "window", "group", "truth", "predicted"]
        )
        w.writerows(decisions)
    print("Cross-checked", len(decisions), "predictions")


def metrics(where, b, name, m):
    return [
        where,
        b,
        name,
        m.sum(),
        m.trace(),
        (m.diagonal() / m.sum(axis=1)).mean(),
        m[2, :2].sum(),
        m[:2, 2].sum(),
        *m.ravel(),
    ]


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("zip", type=Path)
    a.add_argument("out", type=Path)
    n = a.parse_args()
    run(n.zip, n.out)
