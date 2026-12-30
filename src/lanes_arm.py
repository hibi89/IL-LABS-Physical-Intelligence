"""Compare exact change-point searches in two ARM builds."""

import argparse, json, random, struct
from pathlib import Path
from .inverse_arm import measure, load, check, save
from .verify_arm import machine, ar, RAM, STOP


def solver(path):
    pc, code = load(path)
    vm = machine(code, b"", b"")

    def run(samples):
        vm.mem_write(RAM, struct.pack(f"<{len(samples)}h", *samples))
        vm.reg_write(ar.UC_ARM_REG_R0, RAM)
        vm.reg_write(ar.UC_ARM_REG_SP, RAM + 32768)
        vm.reg_write(ar.UC_ARM_REG_LR, STOP | 1)
        vm.emu_start(pc, STOP, count=15000000)
        check(vm.reg_read(ar.UC_ARM_REG_PC) == STOP)
        return vm.reg_read(ar.UC_ARM_REG_R0)

    return run


def compare(build):
    old, new = [solver(build / f"cut{v}.elf") for v in ["old", "new"]]
    rng = random.Random(3301)
    rows = []
    for d in range(2, 16):
        for n in [0, 1, 2, 15, 16, 63, 128, 255, 256]:
            for mode in range(4):
                start = rng.randint(0, 384 - n)

                def wave(k, a):
                    if mode == 0:
                        return [0] * k
                    if mode == 2:
                        return [a if j % 2 else -a for j in range(k)]
                    if mode == 3:
                        a = 300
                    return [rng.randint(-a, a) for _ in range(k)]

                x = (
                    [d, n, start, [4096, 8600, 11468, 6000][mode], 13107, 5734]
                    + wave(n, 8192)
                    + wave(n + 15, 32767)
                )
                a, b = old(x), new(x)
                check(start <= a <= start + n and a == b)
                if not mode:
                    check(a == start + (n + 1) // 2)
                rows.append([d, n, mode, start, a])
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("build", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--replay", type=Path)
    a = p.parse_args()
    cuts = compare(a.build)
    print("equal cuts", len(cuts), flush=True)
    results = measure(a.build, [33, "33table"])
    results["cuts"] = cuts
    if a.out:
        save(a.out, results, {})
    else:
        check(results == json.loads((a.replay / "run.json").read_text()))
