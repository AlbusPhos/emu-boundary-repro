#!/usr/bin/env bash
# Reproduce Unicorn issue #2528 on Apple Silicon:
#   1. Try Homebrew unicorn (record version); compile official C repro and run.
#   2. If brew failed, version != 2.1.4, or no crash, build Unicorn 2.1.4 from
#      source and rerun against that library.
#   3. Run the uc_emu_stop workaround variant against the primary 2.1.4 library.
# All crashing runs are isolated in subprocesses via run_with_timeout.py.
set -u
LOG="logs/2528"
mkdir -p "$LOG" build
: > "$LOG/driver.log"

log() {
  echo "$@"
  echo "$@" >> "$LOG/driver.log"
}

export HOMEBREW_NO_AUTO_UPDATE=1
export HOMEBREW_NO_INSTALL_CLEANUP=1
export HOMEBREW_NO_ANALYTICS=1

log "=== brew install unicorn ==="
brew install unicorn > "$LOG/brew_install.log" 2>&1
brew_rc=$?
log "brew_install_rc=$brew_rc"
brew list --versions unicorn > "$LOG/brew_version.log" 2>&1 || true
cat "$LOG/brew_version.log" | tee -a "$LOG/driver.log"
BREW_PREFIX="$(brew --prefix unicorn 2>/dev/null || true)"
log "brew_prefix=$BREW_PREFIX"

brew_ok=0
if [ "$brew_rc" -eq 0 ] && [ -n "$BREW_PREFIX" ] && [ -f "$BREW_PREFIX/include/unicorn/unicorn.h" ]; then
  clang -O0 -Wall -Wextra -I"$BREW_PREFIX/include" tests/repro_2528.c \
    -L"$BREW_PREFIX/lib" -Wl,-rpath,"$BREW_PREFIX/lib" -lunicorn \
    -o build/repro_2528_brew > "$LOG/compile_brew.log" 2>&1
  c_rc=$?
  log "compile_brew_rc=$c_rc"
  if [ "$c_rc" -ne 0 ]; then
    cat "$LOG/compile_brew.log" | tee -a "$LOG/driver.log"
  else
    otool -L build/repro_2528_brew > "$LOG/otool_brew.log" 2>&1 || true
    python3 tests/run_with_timeout.py 30 "$LOG/brew_run" --label 2528-brew -- \
      ./build/repro_2528_brew | tee -a "$LOG/driver.log"
    brew_ok=1
  fi
else
  tail -20 "$LOG/brew_install.log" | tee -a "$LOG/driver.log" || true
fi

brew_ver=""
if [ -f "$LOG/brew_run.stdout" ]; then
  brew_ver=$(sed -n 's/^unicorn_version=//p' "$LOG/brew_run.stdout" | head -1)
fi
brew_run_rc=$(sed -n 's/^returncode=//p' "$LOG/brew_run.meta" 2>/dev/null | head -1)
log "brew_runtime_version=${brew_ver:-none} brew_run_returncode=${brew_run_rc:-none}"

need_source=1
if [ "$brew_ok" -eq 1 ] && [ "$brew_ver" = "2.1.4" ]; then
  case "$brew_run_rc" in
    -*) need_source=0 ;;
  esac
fi
log "need_source_build=$need_source"

SRC_OK=0
SRC_LIBFILE=""
SRC_LIBDIR=""
if [ "$need_source" -eq 1 ]; then
  log "=== building Unicorn 2.1.4 from source ==="
  rm -rf /tmp/unicorn-2.1.4 /tmp/unicorn-build
  git clone --depth 1 --branch 2.1.4 https://github.com/unicorn-engine/unicorn.git \
    /tmp/unicorn-2.1.4 > "$LOG/source_clone.log" 2>&1
  clone_rc=$?
  log "source_clone_rc=$clone_rc"
  if [ "$clone_rc" -eq 0 ]; then
    cmake -S /tmp/unicorn-2.1.4 -B /tmp/unicorn-build -DCMAKE_BUILD_TYPE=Release \
      -DUNICORN_BUILD_TESTS=OFF > "$LOG/source_cmake.log" 2>&1
    cmake_rc=$?
    log "source_cmake_rc=$cmake_rc"
    if [ "$cmake_rc" -eq 0 ]; then
      cmake --build /tmp/unicorn-build -j"$(sysctl -n hw.ncpu)" > "$LOG/source_build.log" 2>&1
      build_rc=$?
      log "source_build_rc=$build_rc"
      if [ "$build_rc" -eq 0 ]; then
        SRC_LIBFILE="$(find /tmp/unicorn-build -name 'libunicorn*.dylib' | head -1)"
        log "source_libfile=$SRC_LIBFILE"
        if [ -n "$SRC_LIBFILE" ] && [ -f /tmp/unicorn-2.1.4/include/unicorn/unicorn.h ]; then
          SRC_LIBDIR="$(dirname "$SRC_LIBFILE")"
          clang -O0 -Wall -Wextra -I/tmp/unicorn-2.1.4/include tests/repro_2528.c \
            "$SRC_LIBFILE" -Wl,-rpath,"$SRC_LIBDIR" \
            -o build/repro_2528_src > "$LOG/compile_src.log" 2>&1
          sc_rc=$?
          log "compile_src_rc=$sc_rc"
          if [ "$sc_rc" -eq 0 ]; then
            otool -L build/repro_2528_src > "$LOG/otool_src.log" 2>&1 || true
            python3 tests/run_with_timeout.py 30 "$LOG/src_run" --label 2528-src -- \
              ./build/repro_2528_src | tee -a "$LOG/driver.log"
            SRC_OK=1
          else
            cat "$LOG/compile_src.log" | tee -a "$LOG/driver.log"
          fi
        fi
      else
        tail -40 "$LOG/source_build.log" | tee -a "$LOG/driver.log" || true
      fi
    else
      tail -40 "$LOG/source_cmake.log" | tee -a "$LOG/driver.log" || true
    fi
  else
    tail -20 "$LOG/source_clone.log" | tee -a "$LOG/driver.log" || true
  fi
fi

# Workaround variant: prefer source 2.1.4 if built, otherwise brew unicorn.
workaround_kind="none"
if [ "$SRC_OK" -eq 1 ] && [ -x build/repro_2528_src ]; then
  workaround_kind="source"
  clang -O0 -Wall -Wextra -DUSE_STOP_WORKAROUND -I/tmp/unicorn-2.1.4/include \
    tests/repro_2528.c "$SRC_LIBFILE" -Wl,-rpath,"$SRC_LIBDIR" \
    -o build/repro_2528_workaround > "$LOG/compile_workaround.log" 2>&1
  wc_rc=$?
elif [ "$brew_ok" -eq 1 ] && [ -x build/repro_2528_brew ]; then
  workaround_kind="brew"
  clang -O0 -Wall -Wextra -DUSE_STOP_WORKAROUND -I"$BREW_PREFIX/include" \
    tests/repro_2528.c -L"$BREW_PREFIX/lib" -Wl,-rpath,"$BREW_PREFIX/lib" -lunicorn \
    -o build/repro_2528_workaround > "$LOG/compile_workaround.log" 2>&1
  wc_rc=$?
else
  wc_rc=1
fi
log "workaround_kind=$workaround_kind compile_workaround_rc=$wc_rc"
if [ "$wc_rc" -eq 0 ] && [ -x build/repro_2528_workaround ]; then
  python3 tests/run_with_timeout.py 30 "$LOG/workaround_run" --label 2528-workaround -- \
    ./build/repro_2528_workaround | tee -a "$LOG/driver.log"
else
  cat "$LOG/compile_workaround.log" 2>/dev/null | tee -a "$LOG/driver.log" || true
fi
