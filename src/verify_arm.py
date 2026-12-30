"""Test the freestanding Thumb image on an emulated Cortex-M4."""

import argparse, json, struct
from pathlib import Path
import unicorn as uc
from unicorn import arm_const as ar
import elftools
from elftools.elf.elffile import ELFFile
from .fixed import make, hardware, parameters

FLASH = 0x10000
RAM = 0x20000000
STOP = FLASH + 65534


def load(path):
    with path.open("rb") as f:
        elf = ELFFile(f)
        section = elf.get_section_by_name(".text")
        if (
            elf["e_machine"] != "EM_ARM"
            or section["sh_addr"] != FLASH
            or not elf.little_endian
        ):
            raise ValueError("wrong architecture")
        entry = elf.header.e_entry
        if (
            not entry & 1
            or not FLASH <= entry < FLASH + section.data_size
            or section.data_size >= 65534
        ):
            raise ValueError("invalid Thumb image")
        return entry, section.data()


def machine(code, model, snapshot):
    vm = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
    vm.ctl_set_cpu_model(ar.UC_CPU_ARM_CORTEX_M4)
    vm.mem_map(FLASH, 65536, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    vm.mem_write(FLASH, code)
    vm.mem_map(RAM, 32768, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    vm.mem_write(RAM, snapshot + model)
    return vm


def stream(image, model, x, q, restart):
    entry, code = image
    vm = machine(code, model, bytes(136))
    events = []
    chunk = 251 if restart else 256
    for offset in range(0, len(x), chunk):
        if restart and offset == chunk * (len(x) // (2 * chunk)):
            snapshot = bytes(vm.mem_read(RAM, 136))
            vm = machine(code, model, snapshot)
        block = x[offset : offset + chunk]
        header = struct.pack("<III", q, len(block), int(offset + len(block) == len(x)))
        vm.mem_write(RAM + 536, header + block.astype("<i2").tobytes())
        vm.reg_write(ar.UC_ARM_REG_R0, RAM)
        vm.reg_write(ar.UC_ARM_REG_SP, RAM + 32768)
        vm.reg_write(ar.UC_ARM_REG_LR, STOP | 1)
        vm.emu_start(entry, STOP, count=2000000)
        n = vm.reg_read(ar.UC_ARM_REG_R0)
        if vm.reg_read(ar.UC_ARM_REG_PC) != STOP or n > 257:
            raise ValueError("batch incomplete")
        events.extend(
            [
                list(v)
                for v in struct.iter_unpack("<QQQ7i4x", vm.mem_read(RAM + 1064, n * 56))
            ]
        )
    return events


def verify(path):
    image = load(path)
    rows = json.loads(Path("reports/pd06-v1/rows.json").read_text())
    if [r["seed"] for r in rows] != list(range(1201, 1206)):
        raise ValueError("seeds")
    compared = 0
    for r in rows:
        seed = r["seed"]
        model = parameters(hardware(seed)).astype("<i4").tobytes()
        for damaged in (False, True):
            x = make(seed, damaged)[0]
            for q in (1, 4, 16):
                ref = r["damaged"][str(q)] if damaged else r["clean"][str(q)]["rows"]
                for restart in (False, True):
                    y = stream(image, model, x, q, restart)
                    if len(ref) != 512 or y != ref:
                        raise ValueError((seed, damaged, q, restart))
                    compared += len(y)
    return dict(
        image="Cortex-M4 Thumb",
        text_bytes=len(image[1]),
        events_checked=compared,
        restart_checks=30,
        unicorn=uc.__version__,
        elftools=elftools.__version__,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("image", type=Path)
    args = p.parse_args()
    print(json.dumps(verify(args.image)))
