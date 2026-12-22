#!/usr/bin/env python3
"""Execute one AArch64 instruction word in Unicorn and report the outcome.

Run inside its own process: Unicorn 2.1.4 can abort() the whole process on
unallocated FP16 three-same encodings, so the driver spawns this per word.

Exit codes:
  0   clean UcError with errno == UC_ERR_EXCEPTION
  10  instruction finished without any exception
  11  clean UcError with a different errno
"""
import os
import resource
import sys

# Avoid dumping a huge core file when Unicorn aborts.
try:
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
except Exception:
    pass

import unicorn
from unicorn import Uc, UcError, UC_ARCH_ARM64, UC_MODE_ARM, UC_ERR_EXCEPTION
from unicorn.arm64_const import UC_ARM64_REG_CPACR_EL1, UC_CPU_ARM64_MAX


# Exact setup from https://github.com/unicorn-engine/unicorn/issues/2500
def main() -> int:
    if len(sys.argv) != 2:
        print(f"usage: {sys.argv[0]} <hex-insn>", file=sys.stderr)
        return 2
    word = int(sys.argv[1], 16) & 0xFFFFFFFF
    print(
        f"probe: unicorn={unicorn.__version__} word=0x{word:08x} pid={os.getpid()}",
        flush=True,
    )
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    uc.ctl_set_cpu_model(UC_CPU_ARM64_MAX)
    uc.mem_map(0x1000, 0x1000)
    uc.mem_write(0x1800, word.to_bytes(4, "little"))
    uc.reg_write(UC_ARM64_REG_CPACR_EL1, 3 << 20)
    print("probe: calling emu_start(0x1800, 0x1804, count=1)", flush=True)
    try:
        uc.emu_start(0x1800, 0x1804, count=1)
    except UcError as exc:
        print(f"probe: UcError errno={exc.errno} ({exc})", flush=True)
        if exc.errno == UC_ERR_EXCEPTION:
            print("probe: result=UC_ERR_EXCEPTION", flush=True)
            return 0
        print(f"probe: result=OTHER_UC_ERROR errno={exc.errno}", flush=True)
        return 11
    print("probe: result=NO_EXCEPTION (finished normally)", flush=True)
    return 10


if __name__ == "__main__":
    sys.exit(main())
