"""PD101. Emulate actual M4F reader, measure retired instruction path lengths."""

from pathlib import Path
import json, hashlib
import numpy as np
from .verify_arm import load, machine, ar, uc, RAM, STOP
from .wake_model import scores, cpu, confidence


class Reader:
    def __init__(self, path, safe=False):
        self.safe = safe
        self.entry, code = load(path)
        w = json.loads(Path("reports/pd98-v1/run.json").read_text())["weights"]
        self.weights = [np.asarray(w[name], "<f4") for name in ("small", "large")]
        self.vm = machine(code, b"".join(x.tobytes() for x in self.weights), b"")
        self.vm.reg_write(ar.UC_ARM_REG_C1_C0_2, 0xF00000)
        self.vm.reg_write(ar.UC_ARM_REG_FPEXC, 0x40000000)
        self.meta = dict(text=len(code), sha=hashlib.sha256(code).hexdigest())

    def execute(self, x):
        vm = self.vm
        assert len(x) <= 256
        vm.mem_write(RAM + 4968, x.astype("<i2").tobytes())
        for reg, val in [
            (ar.UC_ARM_REG_R0, RAM),
            (ar.UC_ARM_REG_R1, len(x)),
            (ar.UC_ARM_REG_SP, RAM + 32768),
            (ar.UC_ARM_REG_LR, STOP | 1),
        ]:
            vm.reg_write(reg, val)
        vm.emu_start(self.entry, STOP, count=4000000)
        assert vm.reg_read(ar.UC_ARM_REG_PC) == STOP
        return np.frombuffer(vm.mem_read(RAM + 4968 + 256 * 44, len(x)), np.uint8)

    def reference(self, x):
        s, l = [scores(x / 4096.0, w.astype(float)) for w in self.weights]
        b, g = confidence(s)
        return np.where(
            (g < (0.50 if self.safe == True else 0.25)) | (s.max(axis=1) < 0.4225),
            8 + cpu(l, 0.20 if self.safe else 0.10),
            b,
        )

    def profile(self, x):
        counts = [[], []]

        def tick(*_):
            self.steps += 1

        hook = self.vm.hook_add(uc.UC_HOOK_CODE, tick)
        ref = self.reference(x)
        for j, a in enumerate(x):
            self.steps = 0
            z = int(self.execute(a[None, :])[0])
            assert z == ref[j], (j, z, ref[j])
            counts[z // 8].append(self.steps)
        self.vm.hook_del(hook)
        return counts
