#!/usr/bin/env bash
# Print Linux ARM64 runner environment information into logs/linux/env.txt.
set -u
mkdir -p logs/linux
{
  echo "date=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "=== uname -a ==="
  uname -a
  echo "=== os-release ==="
  cat /etc/os-release 2>/dev/null || true
  echo "=== lscpu ==="
  lscpu 2>&1 || true
  echo "=== nproc ==="
  nproc
  echo "=== python ==="
  python3 --version
  echo "=== gcc ==="
  gcc --version | head -1
  echo "=== clang ==="
  (clang --version | head -1) 2>&1 || true
  echo "=== cpuinfo features summary (task grep) ==="
  grep -m1 -o -E 'sha3|aes|asimd|atomics|fphp|asimdhp|asimddp' /proc/cpuinfo | sort -u || true
  echo "=== cpuinfo first CPU block ==="
  awk 'BEGIN{n=0} /^$/{n++} n==0{print}' /proc/cpuinfo
  echo "=== cpuinfo implementer/part/variant/arch ==="
  grep -m1 -E 'CPU implementer|CPU part|CPU variant|CPU architecture' /proc/cpuinfo || true
  echo "=== glibc ==="
  getconf GNU_LIBC_VERSION 2>&1 || true
  echo "=== /proc/version ==="
  cat /proc/version 2>/dev/null || true
} 2>&1 | tee logs/linux/env.txt
