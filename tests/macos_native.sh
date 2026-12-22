#!/usr/bin/env bash
# Build and run native AArch64 probes for #2500 and #2462 on macOS arm64.
set -u
mkdir -p logs/native build
WORDS="0x0ed92cfb 0x4ec01c00 0x6ec00c00 0x0ec02c00 0x0ed92c00 0x0ec02cff 0x4ec01c1f 0xd503201f"

: > logs/native/build.log
echo "=== build sigill_probe (clang) ===" | tee -a logs/native/build.log
clang -O0 -Wall -Wextra -o build/sigill_probe tests/sigill_probe.c > logs/native/sigill_build.log 2>&1
sigill_build_rc=$?
echo "sigill_build_rc=$sigill_build_rc" | tee -a logs/native/build.log
cat logs/native/sigill_build.log | tee -a logs/native/build.log
if [ -x build/sigill_probe ]; then
  file build/sigill_probe | tee -a logs/native/build.log || true
fi

echo "=== build lse_probe (clang) ===" | tee -a logs/native/build.log
lse_build_rc=1
for march in "-march=armv8.1-a" "-march=armv8.1a" ""; do
  if [ -n "$march" ]; then
    clang -O0 -Wall -Wextra "$march" -o build/lse_probe tests/lse_probe.c > logs/native/lse_build.log 2>&1
  else
    clang -O0 -Wall -Wextra -o build/lse_probe tests/lse_probe.c > logs/native/lse_build.log 2>&1
  fi
  lse_build_rc=$?
  echo "lse_try_march='${march:-none}' rc=$lse_build_rc" | tee -a logs/native/build.log
  if [ "$lse_build_rc" -eq 0 ]; then
    echo "lse_build_cmd=clang -O0 -Wall -Wextra $march -o build/lse_probe tests/lse_probe.c" | tee -a logs/native/build.log
    break
  fi
done
cat logs/native/lse_build.log | tee -a logs/native/build.log
if [ -x build/lse_probe ]; then
  file build/lse_probe | tee -a logs/native/build.log || true
fi

if [ -x build/sigill_probe ]; then
  python3 tests/run_with_timeout.py 60 logs/native/sigill_run --label macos-native-sigill -- \
    ./build/sigill_probe $WORDS
else
  echo "SKIP: sigill_probe build failed" | tee logs/native/sigill_run.stdout
fi

if [ -x build/lse_probe ]; then
  python3 tests/run_with_timeout.py 60 logs/native/lse_run --label macos-native-lse -- \
    ./build/lse_probe
else
  echo "SKIP: lse_probe build failed" | tee logs/native/lse_run.stdout
fi

echo "=== build jit_probe (clang) ===" | tee -a logs/native/build.log
clang -O0 -Wall -Wextra -o build/jit_probe tests/macos_jit_probe.c > logs/native/jit_build.log 2>&1
jit_build_rc=$?
echo "jit_build_rc=$jit_build_rc" | tee -a logs/native/build.log
cat logs/native/jit_build.log | tee -a logs/native/build.log
if [ -x build/jit_probe ]; then
  python3 tests/run_with_timeout.py 30 logs/native/jit_run --label macos-jit-probe -- \
    ./build/jit_probe
else
  echo "SKIP: jit_probe build failed" | tee logs/native/jit_run.stdout
fi
