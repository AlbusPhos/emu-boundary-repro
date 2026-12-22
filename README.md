# emu-boundary-repro

Public GitHub Actions reproduction of emulator boundary issues on real ARM64
hardware (GitHub-hosted Linux ARM64 and Apple Silicon macOS runners):

- Unicorn #2500: unallocated AArch64 FP16 three-same encodings abort the host
  process instead of raising `UC_ERR_EXCEPTION` (native SIGILL vs Unicorn
  SIGABRT vs QEMU user-mode SIGILL).
- Unicorn #2462: signed LSE min/max with narrow operands (8/16/32-bit) compare
  as unsigned in Unicorn 2.1.4; native Apple/Linux ARM64 and QEMU agree with
  the ARM semantics.
- Unicorn #2528: nested `uc_emu_start` on Apple Silicon crashes with
  `EXC_BAD_ACCESS`/SIGSEGV (JIT permission handling); `uc_emu_stop` workaround
  avoids it.

Workflow: `.github/workflows/arm64-repro.yml` (jobs `linux-arm64` and
`macos-arm64`). Test sources and scripts are under `tests/`. Logs and summaries
are uploaded as workflow artifacts (`linux-arm64-logs`, `macos-arm64-logs`).
