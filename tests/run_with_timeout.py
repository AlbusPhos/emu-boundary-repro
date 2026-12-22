#!/usr/bin/env python3
"""Run a command with a timeout and record exit status / signal / output.

This script itself always exits 0 for a target that ran (even if the target
crashed or timed out) so CI can continue collecting the remaining results.
Writes <prefix>.stdout, <prefix>.stderr and <prefix>.meta, and prints a
human-readable block to stdout.
"""
import argparse
import resource
import signal
import subprocess
import sys


def signame(rc: int) -> str:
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


def disable_core() -> None:
    try:
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    except Exception:
        pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("timeout", type=float)
    ap.add_argument("prefix")
    ap.add_argument("--label", default="")
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    args = ap.parse_args()
    cmd = args.cmd
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        print("usage: run_with_timeout.py <timeout> <prefix> -- <cmd...>", file=sys.stderr)
        return 2

    timed_out = False
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=args.timeout,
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

    sig = signame(rc)
    meta = (
        f"label={args.label}\n"
        f"cmd={' '.join(cmd)}\n"
        f"timeout={args.timeout}\n"
        f"returncode={rc}\n"
        f"signal={sig}\n"
        f"timed_out={timed_out}\n"
    )
    with open(args.prefix + ".stdout", "w", encoding="utf-8") as fh:
        fh.write(out)
    with open(args.prefix + ".stderr", "w", encoding="utf-8") as fh:
        fh.write(err)
    with open(args.prefix + ".meta", "w", encoding="utf-8") as fh:
        fh.write(meta)

    print(f"=== run_with_timeout: {args.label or ' '.join(cmd)} ===")
    print(meta, end="")
    print("--- stdout ---")
    print(out, end="" if out.endswith("\n") or not out else "\n")
    print("--- stderr ---")
    print(err, end="" if err.endswith("\n") or not err else "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
