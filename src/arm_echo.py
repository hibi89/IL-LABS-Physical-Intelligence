import argparse, struct, json, statistics
from pathlib import Path
import numpy as np
from .verify_arm import load, machine, ar, RAM, STOP
from .lookup import table, filter_block
from .echo import inverse, fit
from .reflection import probes, samples, save, score
from .wide import benchmark, check
from .sweep import model, run


def execute(image, c, x):
    entry, code = image
    d, _, _, a = c
    lut = table(c).tobytes()
    vm = machine(code, lut, bytes(32))
    result = []
    for i in range(0, len(x), 251):
        if i == 251 * (len(x) // 502):
            vm = machine(code, lut, bytes(vm.mem_read(RAM, 32)))
        block = x[i : i + 251]
        vm.mem_write(
            RAM + 16418,
            struct.pack("<HHH", d, a, len(block))
            + np.asarray(block, dtype="<i2").tobytes(),
        )
        vm.reg_write(ar.UC_ARM_REG_R0, RAM)
        vm.reg_write(ar.UC_ARM_REG_SP, RAM + 32768)
        vm.reg_write(ar.UC_ARM_REG_LR, STOP | 1)
        vm.emu_start(entry, STOP, count=200000)
        check(vm.reg_read(ar.UC_ARM_REG_PC) == STOP)
        status = vm.reg_read(ar.UC_ARM_REG_R0)
        if status:
            return status, []
        result.extend(
            np.frombuffer(
                vm.mem_read(RAM + 16424, 2 * len(block)), dtype="<i2"
            ).tolist()
        )
    return 0, result


def study(image):
    w = model()
    rows = []
    costs = {}
    for seed in range(2101, 2106):
        c = fit(probes(seed))
        lut = benchmark(lambda: table(c).tolist(), costs, str(seed), 5)
        for single in [False, True, None]:
            if single is None:
                x = list(range(-8192, 8193))
            else:
                raw, y = samples(seed, single)
                x = raw.tolist()
            key = f"{seed}-{single}"
            ref = benchmark(lambda: inverse(x, c)[0], costs, key + "-div", 5)
            alt = benchmark(
                lambda: filter_block(x, c, lut=lut)[0], costs, key + "-lut", 5
            )
            status, out = execute(image, c, x)
            check(status == 0 and ref == out == alt)
            row = dict(seed=seed, single=single, n=len(x))
            if single is not None:
                decisions = run(out, w, "11")
                check(decisions == run(ref, w, "11"))
                row.update(score(decisions, y, single))
            rows.append(row)
        check(execute(image, c, [8193])[0] == 2)
    check(execute(image, [2, 13108, 5734, 8192], [8192])[0] == 3)
    print(sum(r["n"] for r in rows), len(image[1]))
    for k in ("", "-False-div", "-False-lut"):
        print(
            k,
            statistics.median(
                statistics.median(costs[str(s) + k]) for s in range(2101, 2106)
            )
            / 1e6,
        )
    return rows, costs


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("elf", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = p.parse_args()
    rows, costs = study(load(a.elf))
    if a.out:
        save(a.out, rows, costs)
    else:
        check(rows == json.loads((a.replay / "run.json").read_text()))
