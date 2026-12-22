#!/usr/bin/env bash
# Install Unicorn 2.1.4 in a venv and run #2500 and #2462 reproductions on macOS arm64.
set -u
mkdir -p logs/unicorn/2500

python3 -m venv .venv > logs/unicorn/venv.log 2>&1
echo "venv_rc=$?" | tee -a logs/unicorn/venv.log
if [ -x .venv/bin/pip ]; then
  .venv/bin/pip install --disable-pip-version-check unicorn==2.1.4 > logs/unicorn/pip_install.log 2>&1
  echo "pip_install_rc=$?" | tee -a logs/unicorn/venv.log
  tail -20 logs/unicorn/pip_install.log | tee -a logs/unicorn/venv.log || true
  .venv/bin/pip show unicorn > logs/unicorn/pip_show.txt 2>&1 || true
  .venv/bin/python -c 'import sys, unicorn; print("python="+sys.version.split()[0]); print("unicorn="+unicorn.__version__); print("unicorn_file="+unicorn.__file__)' | tee logs/unicorn/version.txt
  REPRO_LOG_DIR=logs/unicorn/2500 python3 tests/run_with_timeout.py 300 logs/unicorn/run_2500 --label macos-unicorn-2500 -- \
    .venv/bin/python tests/run_unicorn_tests.py
  python3 tests/run_with_timeout.py 60 logs/unicorn/run_2462 --label macos-unicorn-2462 -- \
    .venv/bin/python tests/repro_2462_unicorn.py
else
  echo "SKIP: venv creation failed" | tee logs/unicorn/version.txt logs/unicorn/run_2500.stdout
fi
