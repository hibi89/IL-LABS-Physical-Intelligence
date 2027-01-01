"""PD115. Single displacement readout of two lobes on one compliant element."""

from pathlib import Path
import json, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from .mech_sensor import integrate, step
from .mech_thermal import thermal


def respond(tag, seed, d, e):
    _, c, l, f = tag.split("_")
    q = (0.5, 1.0, 100.0, 1.0, 0.35, float(c), 0.0)
    leak = float(l)
    x = integrate(step(q), d + leak * e, (1 - leak) * e)[:, 0].copy()
    if float(f):
        x += thermal(q, seed, len(x)) / float(f)
    return x


def trial(tag):
    from .mech_trial import pm, check
    from .field_arm import RAM

    reader = pm.Reader(Path(sys.argv[1]), 2)

    def load(n):
        return json.loads(Path(f"reports/pd{n}-v1/run.json").read_text())

    prior = load(105)["safe"]
    assert reader.meta == prior["arm"]
    steps = np.array([max(a) for a in prior["counts"]])
    if tag == "original":
        model = load(109)["models"]["delay64"]
        key = "weights"
    else:
        model = load(113)["models"]["common-free"]
        reader.weights = [np.asarray(a, "<f4") for a in model["cpu"]]
        reader.vm.mem_write(RAM, b"".join(a.tobytes() for a in reader.weights))
        key = "gate"
    gate = ([np.array(a) for a in model[key]], model["threshold"])
    result = {str(g): check(reader, steps, gate, 14301, g, tag) for g in pm.GAPS}
    print(tag, sum(b["a"]["correct"] for b in result.values()), flush=True)
    return result


if __name__ == "__main__":
    from .mech_trial import ft
    from .mech_tables import tables, summarize

    tags = [
        "original",
        "common-free",
        "common-free@1",
        "common-free@10",
        "common-free@100",
        *[f"mode_.02_0_{f}" for f in (0, 1, 10, 100)],
        "mode_.10_0_100",
        "mode_.40_0_100",
        "mode_.02_.25_100",
        "mode_.02_1_100",
    ]
    with ProcessPoolExecutor(4) as pool:
        data = dict(panels={"14301": dict(zip(tags, pool.map(trial, tags)))})
    root = Path("reports/pd115-v1")
    md = tables(summarize(data), 115)
    if sys.argv[2] == "--out":
        ft.save(root, data, {})
        (root / "tables.md").write_text(md, encoding="utf8")
    else:
        assert data == json.loads((root / "run.json").read_text())
        assert md == (root / "tables.md").read_text(encoding="utf8")
        print("Replay matched")
