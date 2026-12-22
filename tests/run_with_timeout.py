#!/usr/bin/env python3
"""Run a command with a timeout and record exit status / signal / output.

Usage:
    run_with_timeout.py <timeout> <prefix> [--label LABEL] -- <cmd...>

This script itself always exits 0 for a target that ran (even if the target
crashed or timed out) so CI can continue collecting the remaining results.
Writes <prefix>.stdout, <prefix>.stderr and <prefix>.meta, and prints a
human-readable block to stdout.
"""
import os
import resource
import signal
import subprocess
import sys


def signame(rc):
    if rc is None:
        return ""
    if rc < 0:
        try:
            return signal.Signals(-rc).name
        except ValueError:
            return f"SIG{-rc}"
    if rc > 128:
        try:
            return signal.Signals(rc - 128).name
        except ValueError:
            return f"SIG{rc - 128}"
    return ""


def disable_core():
    try:
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    except Exception:
        pass


def main():
    args = sys.argv[1:]
    if len(args) < 3:
        print(
            "usage: run_with_timeout.py <timeout> <prefix> [--label LABEL] -- <cmd...>",
            file=sys.stderr,
        )
        return 2
    timeout = float(args[0])
    prefix = args[1]
    rest = args[2:]
    label = ""
    if rest and rest[0] == "--label":
        if len(rest) < 2:
            print("--label requires a value", file=sys.stderr)
            return 2
        label = rest[1]
        rest = rest[2:]
    if rest and rest[0] == "--":
        rest = rest[1:]
    cmd = rest
    if not cmd:
        print("missing command", file=sys.stderr)
        return 2

    timed_out = False
    launch_error = ""
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            preexec_fn=disable_core,
        )
        rc = proc.returncode
        out = proc.stdout.decode("utf-8", "replace")
        err = proc.stderr.decode("utf-8", "replace")
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        rc = None
        out = (exc.stdout or b"").decode("utf-8", "replace")
        err = (exc.stderr or b"").decode("utf-8", "replace")
    except OSError as exc:
        rc = None
        out = ""
        err = ""
        launch_error = f"{type(exc).__name__}: {exc}"

    sig = signame(rc)
    meta = (
        f"label={label}\n"
        f"cmd={' '.join(cmd)}\n"
        f"timeout={timeout}\n"
        f"returncode={rc}\n"
        f"signal={sig}\n"
        f"timed_out={timed_out}\n"
    )
    if launch_error:
        meta += f"launch_error={launch_error}\n"
        err = launch_error + ("\n" + err if err else "")
    os.makedirs(os.path.dirname(prefix) or ".", exist_ok=True)
    with open(prefix + ".stdout", "w", encoding="utf-8") as fh:
        fh.write(out)
    with open(prefix + ".stderr", "w", encoding="utf-8") as fh:
        fh.write(err)
    with open(prefix + ".meta", "w", encoding="utf-8") as fh:
        fh.write(meta)

    print(f"=== run_with_timeout: {label or ' '.join(cmd)} ===")
    print(meta, end="")
    print("--- stdout ---")
    print(out, end="" if out.endswith("\n") or not out else "\n")
    print("--- stderr ---")
    print(err, end="" if err.endswith("\n") or not err else "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
