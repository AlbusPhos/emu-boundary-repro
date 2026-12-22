#!/usr/bin/env bash
# Print macOS Apple Silicon runner environment information into logs/macos/env.txt.
set -u
mkdir -p logs/macos
{
  echo "date=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "=== sw_vers ==="
  sw_vers
  echo "=== uname -a ==="
  uname -a
  echo "=== uname -m ==="
  uname -m
  echo "=== machdep.cpu.brand_string ==="
  sysctl -n machdep.cpu.brand_string 2>&1 || true
  echo "=== hw.optional.arm64 ==="
  sysctl -n hw.optional.arm64 2>&1 || true
  echo "=== hw.optional.armv8_1_atomics ==="
  sysctl -n hw.optional.armv8_1_atomics 2>&1 || true
  echo "=== hw.ncpu ==="
  sysctl -n hw.ncpu 2>&1 || true
  echo "=== hw.model ==="
  sysctl -n hw.model 2>&1 || true
  echo "=== kern.osproductversion ==="
  sysctl -n kern.osproductversion 2>&1 || true
  echo "=== kern.hv_vmm_present ==="
  sysctl -n kern.hv_vmm_present 2>&1 || true
  echo "=== clang ==="
  clang --version
  echo "=== python ==="
  python3 --version
  echo "=== brew ==="
  brew --version 2>&1 || true
  echo "=== selected arm optional sysctls ==="
  for k in hw.optional.armv8_1_atomics hw.optional.armv8_2_sha3 \
           hw.optional.armv8_2_sha512 hw.optional.armv8_2_fp16 \
           hw.optional.armv8_2_fhm hw.optional.armv8_3_pauth; do
    printf '%s=' "$k"
    sysctl -n "$k" 2>&1 || true
  done
} 2>&1 | tee logs/macos/env.txt
