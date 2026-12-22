#!/usr/bin/env python3
"""Collect logs from a linux-arm64 or macos-arm64 job into summary.json and
summary.md (the markdown is appended to $GITHUB_STEP_SUMMARY by the workflow).
"""
import argparse
import datetime
import json
import re
from pathlib import Path


def read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return ""


def parse_meta(path: Path) -> dict:
    meta = {}
    for line in read(path).splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            meta[k.strip()] = v.strip()
    return meta


def parse_probe(text: str):
    rows = []
    results = {}
    for line in text.splitlines():
        m = re.match(r"^word=(0x[0-9a-fA-F]+) result=(.*)$", line.strip())
        if m:
            results[m.group(1)] = m.group(2)
        m = re.match(r"^parent: word=(0x[0-9a-fA-F]+) child_exit=(\d+)", line.strip())
        if m:
            word, code = m.group(1), int(m.group(2))
            if code == 0:
                res = "returned_normally"
            elif code > 100:
                sig = code - 100
                names = {4: "SIGILL", 11: "SIGSEGV", 7: "SIGBUS", 8: "SIGFPE"}
                res = f"{names.get(sig, 'signal')} (exit {code})"
            else:
                res = f"exit {code}"
            rows.append({"word": word, "result": res, "child_exit": code})
    for row in rows:
        if row["word"] in results:
            row["raw"] = results[row["word"]]
    return rows


def parse_lse(text: str):
    lines = []
    hw = []
    skipped = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith(("LDSMAXAB:", "LDSMINAB:", "LDSMAXAH:", "LDSMAXAL W:", "LDSMAXAL X:")):
            lines.append(s)
        elif s.startswith(("HWCAP=", "sysctl hw.optional.armv8_1_atomics=", "WARNING:")):
            hw.append(s)
        elif s.startswith("SKIP"):
            skipped = True
            hw.append(s)
    matches = {}
    for line in lines:
        name = line.split(":", 1)[0]
        m = re.search(r"match=(YES|NO)", line)
        matches[name] = m.group(1) if m else None
    return {"lines": lines, "hw": hw, "skipped": skipped, "matches": matches}


def parse_tsv(path: Path):
    rows = []
    lines = read(path).splitlines()
    if not lines:
        return rows
    header = lines[0].split("\t")
    for line in lines[1:]:
        parts = line.split("\t")
        if len(parts) == len(header):
            rows.append(dict(zip(header, parts)))
    return rows


def parse_run(prefix: Path):
    # paths are like logs/.../brew_run -> brew_run.stdout/.stderr/.meta
    out = read(Path(str(prefix) + ".stdout"))
    err = read(Path(str(prefix) + ".stderr"))
    meta = parse_meta(Path(str(prefix) + ".meta"))
    return {
        "meta": meta,
        "returncode": meta.get("returncode"),
        "signal": meta.get("signal", ""),
        "timed_out": meta.get("timed_out", ""),
        "stdout": out,
        "stderr": err,
        "stderr_head": "\n".join(err.splitlines()[:15]),
    }


def collect(job: str, logs: Path) -> dict:
    data = {
        "job": job,
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    if job == "linux-arm64":
        data["environment"] = read(logs / "linux" / "env.txt")
    else:
        data["environment"] = read(logs / "macos" / "env.txt")

    data["native_2500"] = {
        "run": parse_run(logs / "native" / "sigill_run"),
        "rows": parse_probe(read(logs / "native" / "sigill_run.stdout")),
        "build_log": read(logs / "native" / "build.log"),
    }
    data["native_2462"] = {
        "run": parse_run(logs / "native" / "lse_run"),
        "parsed": parse_lse(read(logs / "native" / "lse_run.stdout")),
        "disasm": read(logs / "native" / "lse_disasm.log"),
    }
    data["jit_probe"] = {
        "run": parse_run(logs / "native" / "jit_run"),
        "lines": [
            line.strip()
            for line in read(logs / "native" / "jit_run.stdout").splitlines()
            if line.strip()
        ],
    }

    if job == "linux-arm64":
        qemu_lse_prefix = logs / "qemu" / "lse_run"
        qemu_lse_cpumax_prefix = logs / "qemu" / "lse_run_cpumax"
        qemu_lse_text = read(Path(str(qemu_lse_prefix) + ".stdout"))
        if "SKIP" in qemu_lse_text and Path(str(qemu_lse_cpumax_prefix) + ".stdout").exists():
            qemu_lse_prefix = qemu_lse_cpumax_prefix
            qemu_lse_text = read(Path(str(qemu_lse_prefix) + ".stdout"))
        data["qemu"] = {
            "version": read(logs / "qemu" / "version.txt").strip(),
            "apt_log": read(logs / "qemu" / "apt.log"),
            "sigill_run": parse_run(logs / "qemu" / "sigill_run"),
            "sigill_rows": parse_probe(read(logs / "qemu" / "sigill_run.stdout")),
            "lse_run": parse_run(qemu_lse_prefix),
            "lse_parsed": parse_lse(qemu_lse_text),
        }

    data["unicorn_version"] = read(logs / "unicorn" / "version.txt").strip()
    data["unicorn_pip_show"] = read(logs / "unicorn" / "pip_show.txt").strip()
    data["unicorn_2500"] = {
        "run": parse_run(logs / "unicorn" / "run_2500"),
        "rows": parse_tsv(logs / "unicorn" / "2500" / "unicorn_summary.tsv"),
        "summary_tsv": read(logs / "unicorn" / "2500" / "unicorn_summary.tsv"),
    }
    data["unicorn_2462"] = {
        "run": parse_run(logs / "unicorn" / "run_2462"),
        "lines": [
            line.strip()
            for line in read(logs / "unicorn" / "run_2462.stdout").splitlines()
            if line.strip().startswith(("unicorn_version=", "LDSMAXAB:", "LDSMINAB:", "LDSMAXAH:", "LDSMAXAL W:", "LDSMAXAL X:"))
        ],
    }

    if job == "macos-arm64":
        data["issue_2528"] = {
            "driver_log": read(logs / "2528" / "driver.log"),
            "brew_version": read(logs / "2528" / "brew_version.log").strip(),
            "brew_run": parse_run(logs / "2528" / "brew_run"),
            "src_run": parse_run(logs / "2528" / "src_run"),
            "ctypes_run": parse_run(logs / "2528" / "ctypes_run"),
            "ctypes_workaround_run": parse_run(logs / "2528" / "ctypes_workaround_run"),
            "workaround_run": parse_run(logs / "2528" / "workaround_run"),
            "otool_brew": read(logs / "2528" / "otool_brew.log").strip(),
            "otool_src": read(logs / "2528" / "otool_src.log").strip(),
        }

    # Simple machine-derived conclusions
    conclusions = []
    n_rows = data["native_2500"]["rows"]
    sigill_words = [r["word"] for r in n_rows if "SIGILL" in r["result"]]
    normal_words = [r["word"] for r in n_rows if "returned_normally" in r["result"]]
    if n_rows:
        conclusions.append(
            f"native #2500: SIGILL for {sigill_words}; returned_normally for {normal_words}"
        )
    if job == "linux-arm64":
        q_rows = data["qemu"]["sigill_rows"]
        conclusions.append(
            "qemu-aarch64 #2500: "
            + ", ".join(f"{r['word']}={r['result']}" for r in q_rows)
        )
        if data["native_2462"]["parsed"]["lines"]:
            conclusions.append(
                "native #2462 LSE: " + ", ".join(
                    f"{k}={v}" for k, v in data["native_2462"]["parsed"]["matches"].items()
                )
            )
        if data["qemu"]["lse_parsed"]["lines"]:
            conclusions.append(
                "qemu-aarch64 #2462 LSE: " + ", ".join(
                    f"{k}={v}" for k, v in data["qemu"]["lse_parsed"]["matches"].items()
                )
            )
    else:
        if data["native_2462"]["parsed"]["lines"]:
            conclusions.append(
                "macOS native #2462 LSE: " + ", ".join(
                    f"{k}={v}" for k, v in data["native_2462"]["parsed"]["matches"].items()
                )
            )
        elif data["native_2462"]["parsed"]["skipped"]:
            conclusions.append("macOS native #2462 LSE: SKIPPED (hw.optional.armv8_1_atomics not set)")

    u_rows = data["unicorn_2500"]["rows"]
    if u_rows:
        aborts = [r for r in u_rows if r.get("returncode") == "-6"]
        conclusions.append(
            f"Unicorn #2500: {len(u_rows)} encodings, SIGABRT (rc=-6) on {len(aborts)}/{len(u_rows)}"
        )
    u2462 = data["unicorn_2462"]["lines"]
    if u2462:
        matches = [l for l in u2462 if "match_expected=" in l]
        conclusions.append(
            "Unicorn #2462: "
            + ", ".join(
                f"{l.split(':', 1)[0]}={l.rsplit('match_expected=', 1)[-1]}"
                for l in matches
            )
        )
    if job == "macos-arm64":
        jit_lines = data["jit_probe"]["lines"]
        if jit_lines:
            conclusions.append("macOS JIT protection probe: " + " | ".join(jit_lines))
        i2528 = data["issue_2528"]
        for label, key in [
            ("brew", "brew_run"),
            ("source-2.1.4", "src_run"),
            ("wheel-ctypes", "ctypes_run"),
            ("workaround", "workaround_run"),
            ("ctypes-workaround", "ctypes_workaround_run"),
        ]:
            run = i2528[key]
            if not run["meta"]:
                continue
            rc = run["returncode"]
            sig = run["signal"]
            eip = ""
            for line in run["stdout"].splitlines():
                if line.startswith("EIP ="):
                    eip = line.strip()
            if rc and str(rc).startswith("-"):
                verdict = f"CRASH (reproduced) rc={rc} signal={sig}"
            elif rc == "0":
                verdict = f"NO CRASH (not reproduced) rc=0 {eip}".strip()
            else:
                verdict = f"exit rc={rc} {eip} (no crash)".strip()
            conclusions.append(f"#2528 {label}: {verdict}")
    data["conclusions"] = conclusions
    return data


def fmt_run_block(run: dict, title: str) -> str:
    lines = [f"**{title}**", ""]
    if not run["meta"]:
        lines.append("_(no run recorded)_")
        return "\n".join(lines)
    lines.append(
        f"- returncode=`{run['returncode']}` signal=`{run['signal'] or '-'}` "
        f"timed_out=`{run['timed_out']}`"
    )
    if run["stdout"].strip():
        lines += ["", "```text", run["stdout"].rstrip(), "```"]
    if run["stderr"].strip():
        lines += ["", "stderr (head):", "```text", run["stderr_head"].rstrip(), "```"]
    return "\n".join(lines)


def fmt_probe_table(rows) -> str:
    if not rows:
        return "_(no results parsed)_"
    out = ["| word | result | child_exit |", "|---|---|---:|"]
    for r in rows:
        out.append(f"| `{r['word']}` | {r['result']} | {r['child_exit']} |")
    return "\n".join(out)


def render_md(data: dict) -> str:
    L = []
    L.append(f"# Job summary: `{data['job']}`")
    L.append("")
    L.append(f"Generated: {data['generated_at']}")
    L.append("")
    L.append("## Derived conclusions")
    L.append("")
    for c in data["conclusions"]:
        L.append(f"- {c}")
    L.append("")
    L.append("## Environment")
    L.append("")
    L.append("```text")
    L.append(data["environment"].rstrip()[:6000])
    L.append("```")
    L.append("")

    L.append("## Native AArch64 #2500 (fork + SIGILL handler)")
    L.append("")
    L.append(fmt_probe_table(data["native_2500"]["rows"]))
    L.append("")
    L.append(fmt_run_block(data["native_2500"]["run"], "native #2500 raw run"))
    L.append("")

    L.append("## Native AArch64 #2462 (signed LSE narrow operands)")
    L.append("")
    if data["native_2462"]["parsed"]["hw"]:
        L.append("```text")
        L.extend(data["native_2462"]["parsed"]["hw"])
        L.append("```")
        L.append("")
    if data["native_2462"]["parsed"]["lines"]:
        L.append("```text")
        L.extend(data["native_2462"]["parsed"]["lines"])
        L.append("```")
    else:
        L.append("_(no LSE result lines; see run below)_")
    L.append("")
    if data["native_2462"]["disasm"].strip():
        L.append("Disassembly of probe instructions:")
        L.append("```text")
        L.append(data["native_2462"]["disasm"].rstrip())
        L.append("```")
        L.append("")

    if data["job"] == "macos-arm64" and data["jit_probe"]["lines"]:
        L.append("## macOS JIT write-protection probe (APRR/SPRR)")
        L.append("")
        L.append("```text")
        L.extend(data["jit_probe"]["lines"])
        L.append("```")
        L.append("")

    if data["job"] == "linux-arm64":
        q = data["qemu"]
        L.append("## QEMU user-mode control")
        L.append("")
        L.append(f"QEMU version: `{q['version']}`")
        L.append("")
        L.append("### #2500 under qemu-aarch64")
        L.append("")
        L.append(fmt_probe_table(q["sigill_rows"]))
        L.append("")
        L.append(fmt_run_block(q["sigill_run"], "qemu-aarch64 #2500 raw run"))
        L.append("")
        L.append("### #2462 under qemu-aarch64")
        L.append("")
        if q["lse_parsed"]["hw"]:
            L.append("```text")
            L.extend(q["lse_parsed"]["hw"])
            L.append("```")
            L.append("")
        if q["lse_parsed"]["lines"]:
            L.append("```text")
            L.extend(q["lse_parsed"]["lines"])
            L.append("```")
        else:
            L.append("_(no LSE result lines)_")
        L.append("")
        L.append(fmt_run_block(q["lse_run"], "qemu-aarch64 #2462 raw run"))
        L.append("")

    L.append("## Unicorn 2.1.4")
    L.append("")
    L.append("```text")
    L.append(data["unicorn_version"])
    L.append("```")
    L.append("")
    L.append("### Unicorn #2500 (subprocess-isolated per encoding)")
    L.append("")
    rows = data["unicorn_2500"]["rows"]
    if rows:
        L.append("| label | word | returncode | outcome | assert_stderr |")
        L.append("|---|---|---:|---|---|")
        for r in rows:
            L.append(
                f"| {r.get('label')} | `{r.get('word')}` | {r.get('returncode')} | "
                f"{r.get('outcome')} | {r.get('has_assert_stderr')} |"
            )
    else:
        L.append("_(no unicorn summary TSV)_")
    L.append("")
    L.append(fmt_run_block(data["unicorn_2500"]["run"], "Unicorn #2500 driver run"))
    L.append("")
    L.append("### Unicorn #2462")
    L.append("")
    if data["unicorn_2462"]["lines"]:
        L.append("```text")
        L.extend(data["unicorn_2462"]["lines"])
        L.append("```")
    else:
        L.append("_(no #2462 output)_")
    L.append("")
    L.append(fmt_run_block(data["unicorn_2462"]["run"], "Unicorn #2462 run"))
    L.append("")

    if data["job"] == "macos-arm64":
        i = data["issue_2528"]
        L.append("## Issue #2528 (Apple Silicon nested uc_emu_start JIT)")
        L.append("")
        L.append(f"- Homebrew unicorn: `{i['brew_version'] or 'not installed'}`")
        if i["otool_brew"]:
            L.append("- otool brew binary:\n```text\n" + i["otool_brew"] + "\n```")
        if i["otool_src"]:
            L.append("- otool source binary:\n```text\n" + i["otool_src"] + "\n```")
        L.append("")
        L.append(fmt_run_block(i["brew_run"], "Homebrew unicorn C repro"))
        L.append("")
        L.append(fmt_run_block(i["src_run"], "Source-built Unicorn 2.1.4 C repro"))
        L.append("")
        L.append(fmt_run_block(i["ctypes_run"], "Wheel libunicorn via ctypes"))
        L.append("")
        L.append(fmt_run_block(i["workaround_run"], "C repro with uc_emu_stop workaround"))
        L.append("")
        L.append(fmt_run_block(i["ctypes_workaround_run"], "ctypes repro with uc_emu_stop workaround"))
        L.append("")
    return "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", choices=["linux-arm64", "macos-arm64"], required=True)
    ap.add_argument("--logs", default="logs")
    args = ap.parse_args()
    logs = Path(args.logs)
    data = collect(args.job, logs)
    (logs / "summary.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    md = render_md(data)
    (logs / "summary.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
