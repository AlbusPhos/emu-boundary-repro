#!/usr/bin/env bash
# Install qemu-user and run the same static AArch64 probes under qemu-aarch64.
set -u
mkdir -p logs/qemu
WORDS="0x0ed92cfb 0x4ec01c00 0x6ec00c00 0x0ec02c00 0x0ed92c00 0x0ec02cff 0x4ec01c1f 0xd503201f"

: > logs/qemu/apt.log
echo "=== apt-get update ===" | tee -a logs/qemu/apt.log
sudo apt-get update > logs/qemu/apt_update.log 2>&1
echo "apt_update_rc=$?" | tee -a logs/qemu/apt.log
echo "=== apt-get install -y qemu-user ===" | tee -a logs/qemu/apt.log
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y qemu-user > logs/qemu/apt_install.log 2>&1
echo "apt_install_rc=$?" | tee -a logs/qemu/apt.log
tail -20 logs/qemu/apt_install.log | tee -a logs/qemu/apt.log || true

if command -v qemu-aarch64 >/dev/null 2>&1; then
  qemu-aarch64 --version | tee logs/qemu/version.txt
else
  echo "qemu-aarch64 not installed" | tee logs/qemu/version.txt
fi

if command -v qemu-aarch64 >/dev/null 2>&1 && [ -x build/sigill_probe ]; then
  python3 tests/run_with_timeout.py 90 logs/qemu/sigill_run --label qemu-sigill -- \
    qemu-aarch64 ./build/sigill_probe $WORDS
else
  echo "SKIP: qemu-aarch64 or sigill_probe unavailable" | tee logs/qemu/sigill_run.stdout
fi

if command -v qemu-aarch64 >/dev/null 2>&1 && [ -x build/lse_probe ]; then
  python3 tests/run_with_timeout.py 90 logs/qemu/lse_run --label qemu-lse -- \
    qemu-aarch64 ./build/lse_probe
  if grep -q '^SKIP' logs/qemu/lse_run.stdout 2>/dev/null; then
    echo "=== default qemu CPU lacks HWCAP_ATOMICS; retrying with -cpu max ==="
    python3 tests/run_with_timeout.py 90 logs/qemu/lse_run_cpumax --label qemu-lse-cpumax -- \
      qemu-aarch64 -cpu max ./build/lse_probe
  fi
else
  echo "SKIP: qemu-aarch64 or lse_probe unavailable" | tee logs/qemu/lse_run.stdout
fi
