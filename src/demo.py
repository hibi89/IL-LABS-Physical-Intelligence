"""Build a self-contained local browser instrument. No network dependencies."""

import json
from pathlib import Path
from .adapt import sample, stats, K
from .accelerate import windows
import numpy as np


def build():
    rng = np.random.default_rng(1902)
    data, _ends, y = sample(902)
    checks = []
    for seed in (502, 802):
        samples, _, truth = sample(seed)
        x, _, _ = windows(samples)
        checks.append(
            [
                np.column_stack((x @ K, np.ones(len(x)))).round(12).tolist(),
                truth.tolist(),
            ]
        )
    payload = dict(
        k=K.tolist(),
        train=[v.tolist() for v in stats(501, 1024)],
        extra=[v.tolist() for v in stats(801, 512)],
        validation=checks,
        variation=rng.uniform(-1, 1, (2, 16, 4)).tolist(),
        noise=np.random.default_rng(2902).normal(0, 0.005, (2, 16, 4)).tolist(),
        signal=data.tolist(),
        labels=y.tolist(),
    )
    src = Path(__file__).parent
    html = (src / "instrument.html").read_text(encoding="utf8")
    code = (src / "instrument.js").read_text(encoding="utf8")
    return html.replace("/*DATA*/", json.dumps(payload, separators=(",", ":"))).replace(
        "/*LOGIC*/", code
    )


if __name__ == "__main__":
    import sys

    with Path(sys.argv[1]).open("x", encoding="utf8", newline="\n") as f:
        f.write(build())
