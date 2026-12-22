#!/usr/bin/env python3
"""ctypes reproduction of Unicorn issue #2528 against the installed wheel's
libunicorn (macOS arm64 expected to crash with EXC_BAD_ACCESS/SIGSEGV or
SIGBUS inside the nested uc_emu_start; run in a subprocess to isolate it).

Optional --workaround calls uc_emu_stop inside the interrupt hook.
"""
import ctypes
import ctypes.util
import os
import pathlib
import sys

import unicorn
from unicorn import (
    UC_ARCH_X86, UC_MODE_32, UC_PROT_ALL, UC_HOOK_INTR, UC_ERR_OK,
)
from unicorn.x86_const import UC_X86_REG_EIP


def find_lib():
    pkgdir = pathlib.Path(unicorn.__file__).resolve().parent
    candidates = []
    for sub in ("lib", ".libs", "unicorn_py3"):
        d = pkgdir / sub
        if d.is_dir():
            candidates += sorted(d.glob("libunicorn*.dylib"))
            candidates += sorted(d.glob("libunicorn*.so*"))
    candidates += sorted(pkgdir.glob("libunicorn*.dylib"))
    candidates += sorted(pkgdir.glob("libunicorn*.so*"))
    for c in candidates:
        if c.is_file():
            return str(c)
    name = ctypes.util.find_library("unicorn")
    if name:
        return name
    raise RuntimeError(f"libunicorn not found in {pkgdir}")


def main() -> int:
    workaround = "--workaround" in sys.argv
    libpath = find_lib()
    print(f"unicorn_py_version={unicorn.__version__}", flush=True)
    print(f"libunicorn_path={libpath}", flush=True)
    lib = ctypes.CDLL(libpath)

    lib.uc_version.argtypes = [ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint)]
    lib.uc_version.restype = ctypes.c_uint
    lib.uc_strerror.argtypes = [ctypes.c_int]
    lib.uc_strerror.restype = ctypes.c_char_p
    lib.uc_open.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)]
    lib.uc_open.restype = ctypes.c_int
    lib.uc_close.argtypes = [ctypes.c_void_p]
    lib.uc_close.restype = ctypes.c_int
    lib.uc_mem_map.argtypes = [ctypes.c_void_p, ctypes.c_uint64, ctypes.c_size_t, ctypes.c_uint32]
    lib.uc_mem_map.restype = ctypes.c_int
    lib.uc_mem_write.argtypes = [ctypes.c_void_p, ctypes.c_uint64, ctypes.c_void_p, ctypes.c_size_t]
    lib.uc_mem_write.restype = ctypes.c_int
    lib.uc_hook_add.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t), ctypes.c_int,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint64, ctypes.c_uint64,
    ]
    lib.uc_hook_add.restype = ctypes.c_int
    lib.uc_emu_start.argtypes = [
        ctypes.c_void_p, ctypes.c_uint64, ctypes.c_uint64,
        ctypes.c_uint64, ctypes.c_size_t,
    ]
    lib.uc_emu_start.restype = ctypes.c_int
    lib.uc_emu_stop.argtypes = [ctypes.c_void_p]
    lib.uc_emu_stop.restype = ctypes.c_int
    lib.uc_reg_write.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
    lib.uc_reg_write.restype = ctypes.c_int
    lib.uc_reg_read.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
    lib.uc_reg_read.restype = ctypes.c_int

    major = ctypes.c_uint()
    minor = ctypes.c_uint()
    ver = lib.uc_version(ctypes.byref(major), ctypes.byref(minor))
    print(
        f"libunicorn_version={(ver >> 24) & 0xff}.{(ver >> 16) & 0xff}.{(ver >> 8) & 0xff}",
        flush=True,
    )
    print(f"workaround={'uc_emu_stop' if workaround else 'none'}", flush=True)

    def check(err: int, what: str) -> None:
        if err != UC_ERR_OK:
            msg = lib.uc_strerror(err).decode("utf-8", "replace")
            print(f"ERROR {what}: {msg} ({err})", file=sys.stderr, flush=True)
            sys.exit(1)

    uc = ctypes.c_void_p()
    check(lib.uc_open(UC_ARCH_X86, UC_MODE_32, ctypes.byref(uc)), "uc_open")
    check(lib.uc_mem_map(uc, 0x1000, 0x1000, UC_PROT_ALL), "uc_mem_map")
    code = (ctypes.c_uint8 * 7)(0xCD, 0x80, 0xEB, 0x02, 0x90, 0x90, 0x90)
    check(lib.uc_mem_write(uc, 0x1000, code, 7), "uc_mem_write")

    CALLBACK = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p)

    def on_intr(uc_h, intno, data):
        check(lib.uc_emu_start(uc_h, 0x1002, 0x1006, 0, 0), "nested uc_emu_start")
        ip = ctypes.c_uint32(0x1002)
        check(lib.uc_reg_write(uc_h, UC_X86_REG_EIP, ctypes.byref(ip)), "uc_reg_write(EIP)")
        if workaround:
            check(lib.uc_emu_stop(uc_h), "uc_emu_stop")

    cb = CALLBACK(on_intr)
    hook = ctypes.c_size_t(0)
    shim_path = os.environ.get("UC_SHIM", "")
    if shim_path and os.path.exists(shim_path):
        print(f"using_shim={shim_path}", flush=True)
        shim = ctypes.CDLL(shim_path)
        shim.shim_hook_intr.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t),
            ctypes.c_void_p, ctypes.c_void_p,
        ]
        shim.shim_hook_intr.restype = ctypes.c_int
        err = shim.shim_hook_intr(
            uc, ctypes.byref(hook), ctypes.cast(cb, ctypes.c_void_p), None
        )
        check(err, "shim_hook_intr")
    else:
        check(
            lib.uc_hook_add(uc, ctypes.byref(hook), UC_HOOK_INTR,
                            ctypes.cast(cb, ctypes.c_void_p), None, 1, 0),
            "uc_hook_add",
        )
    check(lib.uc_emu_start(uc, 0x1000, 0x1007, 0, 0), "outer uc_emu_start")
    ip = ctypes.c_uint32(0)
    check(lib.uc_reg_read(uc, UC_X86_REG_EIP, ctypes.byref(ip)), "uc_reg_read(EIP)")
    print(f"EIP = {ip.value:#x}", flush=True)
    check(lib.uc_close(uc), "uc_close")
    return 0 if ip.value == 0x1007 else 1


if __name__ == "__main__":
    sys.exit(main())
