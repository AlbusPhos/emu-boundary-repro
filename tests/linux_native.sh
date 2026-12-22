#!/usr/bin/env bash
# Build and run native AArch64 probes for #2500 and #2462 on Linux ARM64.
set -u
mkdir -p logs/native build
WORDS="0x0ed92cfb 0x4ec01c00 0x6ec00c00 0x0ec02c00 0x0ed92c00 0x0ec02cff 0x4ec01c1f 0xd503201f"

: > logs/native/build.log
echo "=== build native probes ===" | tee -a logs/native/build.log

gcc -O0 -static -Wall -Wextra -o build/sigill_probe tests/sigill_probe.c > logs/native/sigill_build.log 2>&1
sigill_build_rc=$?
echo "sigill_build_rc=$sigill_build_rc" | tee -a logs/native/build.log
cat logs/native/sigill_build.log | tee -a logs/native/build.log
if [ -x build/sigill_probe ]; then
  file build/sigill_probe | tee -a logs/native/build.log || true
fi

gcc -O0 -static -Wall -Wextra -march=armv8.1-a+lse -o build/lse_probe tests/lse_probe.c > logs/native/lse_build.log 2>&1
lse_build_rc=$?
echo "lse_build_rc=$lse_build_rc" | tee -a logs/native/build.log
cat logs/native/lse_build.log | tee -a logs/native/build.log
if [ -x build/lse_probe ]; then
  file build/lse_probe | tee -a logs/native/build.log || true
  (objdump -d build/lse_probe | grep -E 'ldsmax|ldsmin' || true) | tee logs/native/lse_disasm.log
fi

if [ -x build/sigill_probe ]; then
  python3 tests/run_with_timeout.py 60 logs/native/sigill_run --label native-sigill -- \
    ./build/sigill_probe $WORDS
else
  echo "SKIP: sigill_probe build failed" | tee logs/native/sigill_run.stdout
fi

if [ -x build/lse_probe ]; then
  python3 tests/run_with_timeout.py 60 logs/native/lse_run --label native-lse -- \
    ./build/lse_probe
else
  echo "SKIP: lse_probe build failed" | tee logs/native/lse_run.stdout
fi
