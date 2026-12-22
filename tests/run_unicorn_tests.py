#!/usr/bin/env python3
"""Driver for the Unicorn #2500 reproduction (Linux and macOS).

Spawns unicorn_probe.py in a subprocess for every encoding so an abort()
(SIGABRT) in Unicorn cannot kill this driver. Saves one log per word and a
summary TSV under $REPRO_LOG_DIR (default: ../logs/unicorn relative to this
script).
"""
import os
import resource
import signal
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
PROBE = BASE / "unicorn_probe.py"
LOGDIR = Path(os.environ.get("REPRO_LOG_DIR", str(BASE.parent / "logs" / "unicorn")))
LOGDIR.mkdir(parents=True, exist_ok=True)
TIMEOUT = 15

# Encodings quoted in issue #2500. The first is the exact reproducer; the
# others are given by the reporter as examples "after masking with 0xFFE0FC00".
WORDS = [
    ("issue_exact", 0x0ED92CFB),
    ("issue_example", 0x4EC01C00),
    ("issue_example", 0x6EC00C00),
    ("issue_example", 0x0EC02C00),
]

# Extra variants derived from the issue's mask 0xFFE0FC00: vary only bits not
# fixed by the mask (Rd=bits 4:0, Rn=bits 9:5, Rm=bits 20:16).
VARIANTS = []
for name, base_word in [
    ("masked_0x0ec02c00", 0x0EC02C00),
    ("masked_0x4ec01c00", 0x4EC01C00),
    ("masked_0x6ec00c00", 0x6EC00C00),
]:
    for rd in (0, 1, 31):
        VARIANTS.append((f"{name}_rd{rd}", (base_word & ~0x1F) | rd))


def run_one(label: str, word: int):
    logpath = LOGDIR / f"{label}_0x{word:08x}.log"
    preexec = lambda: resource.setrlimit(resource.RLIMIT_CORE, (0, 0))  # noqa: E731
    try:
        proc = subprocess.run(
            [sys.executable, str(PROBE), f"0x{word:08x}"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=TIMEOUT,
            preexec_fn=preexec,
        )
        rc = proc.returncode
        stdout = proc.stdout.decode("utf-8", "replace")
        stderr = proc.stderr.decode("utf-8", "replace")
        timed_out = False
    except subprocess.TimeoutExpired as exc:
        rc = None
        stdout = (exc.stdout or b"").decode("utf-8", "replace")
        stderr = (exc.stderr or b"").decode("utf-8", "replace")
        timed_out = True

    if timed_out:
        outcome = "TIMEOUT"
    elif rc == 0:
        outcome = "UC_ERR_EXCEPTION"
    elif rc == -signal.SIGABRT:
        outcome = "SIGABRT (process aborted)"
    elif rc == 10:
        outcome = "NO_EXCEPTION"
    elif rc == 11:
        outcome = "OTHER_UC_ERROR"
    else:
        outcome = f"rc={rc}"

    log = (
        f"label={label}\n"
        f"word=0x{word:08x}\n"
        f"returncode={rc}\n"
        f"timed_out={timed_out}\n"
        f"outcome={outcome}\n"
        f"--- stdout ---\n{stdout}"
        f"--- stderr ---\n{stderr}"
    )
    logpath.write_text(log, encoding="utf-8")

    print(f"=== {label} word=0x{word:08x} rc={rc} -> {outcome} (log: {logpath.name})")
    for line in (stdout + stderr).splitlines():
        print(f"    | {line}")
    return label, word, rc, outcome, stderr


def main() -> int:
    rows = []
    # Exact repro + quoted examples
    for label, word in WORDS:
        rows.append(run_one(label, word))
    # Bounded sweep of low register bits for the masked patterns
    for label, word in VARIANTS:
        rows.append(run_one(label, word))

    summary = LOGDIR / "unicorn_summary.tsv"
    with summary.open("w", encoding="utf-8") as fh:
        fh.write("label\tword\treturncode\toutcome\thas_assert_stderr\n")
        for label, word, rc, outcome, stderr in rows:
            assert_hit = any(
                s in stderr
                for s in ("g_assert", "code should not be reached", "Assertion", "disas_simd")
            )
            fh.write(f"{label}\t0x{word:08x}\t{rc}\t{outcome}\t{assert_hit}\n")
    print(f"\nsummary written to {summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
