#!/usr/bin/env python3
"""Unicorn 2.1.4 reproduction for issue #2462.

Follows the reproducer embedded in the issue body. Per AArch64 LSE syntax
`LDSMAXAB <Ws>, <Wt>, [<Xn>]`, Ws (here w0) is the source operand and Wt
(here w2) receives the old memory value. The issue's little-endian byte
strings are the encodings produced by GNU as for those mnemonics.
"""
import unicorn
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM
from unicorn.arm64_const import (
    UC_CPU_ARM64_MAX, UC_ARM64_REG_X0, UC_ARM64_REG_X1, UC_ARM64_REG_X2,
)

CASES = [
    ("LDSMAXAB",   "2240a038", 1, 0xb4,               0x00),
    ("LDSMINAB",   "2250a038", 1, 0x00,               0xf8),
    ("LDSMAXAH",   "2240a078", 2, 0x0f03,             0xf088),
    ("LDSMAXAL W", "2240e0b8", 4, 0xd2a9a464,         0x7b),
    ("LDSMAXAL X", "2240e0f8", 8, 0xffffffffffffffb4, 0x00),
]

# Expected new memory per ARM signed comparison (from the issue table)
EXPECTED = {
    "LDSMAXAB": 0x00,
    "LDSMINAB": 0xf8,
    "LDSMAXAH": 0x0f03,
    "LDSMAXAL W": 0x7b,
    "LDSMAXAL X": 0x00,
}

print(f"unicorn_version={unicorn.__version__}")

for name, code, size, source, old in CASES:
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    uc.ctl_set_cpu_model(UC_CPU_ARM64_MAX)
    uc.mem_map(0x1000, 0x1000)
    uc.mem_map(0x4000, 0x1000)
    word = int.from_bytes(bytes.fromhex(code), "little")
    uc.mem_write(0x1000, bytes.fromhex(code))
    uc.mem_write(0x4000, old.to_bytes(size, "little"))
    uc.reg_write(UC_ARM64_REG_X0, source)
    uc.reg_write(UC_ARM64_REG_X1, 0x4000)
    uc.emu_start(0x1000, 0x1004, count=1)
    new = int.from_bytes(uc.mem_read(0x4000, size), "little")
    returned = uc.reg_read(UC_ARM64_REG_X2)
    ok = "YES" if new == EXPECTED[name] else "NO"
    print(
        f"{name}: word=0x{word:08x} memory={new:0{2*size}x} "
        f"returned={returned:016x} expected_new_memory={EXPECTED[name]:0{2*size}x} "
        f"match_expected={ok}"
    )
