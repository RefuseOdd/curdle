#!/usr/bin/env python3
"""Cross-platform compatibility corpus runner for Curdle (Linux, Windows, macOS)."""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def run_step(cmd: list[str], cwd: Path, quiet_stdout: bool = False) -> None:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        stdout=subprocess.PIPE if quiet_stdout else None,
        stderr=None,
        text=True,
        timeout=240,
    )
    if proc.returncode != 0:
        if quiet_stdout and proc.stdout:
            print(proc.stdout, file=sys.stderr)
        raise RuntimeError(f"step failed ({proc.returncode}) in {cwd.name}: {' '.join(cmd)}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Run Curdle compatibility corpus.")
    ap.add_argument("--curdle", required=True, help="Path to curdle binary.")
    ap.add_argument("--repo", default=".", help="Path to curdle repository root.")
    ap.add_argument("--seeds", type=int, default=2, help="Number of seeds for multi-seed checks.")
    args = ap.parse_args()

    if args.seeds < 1:
        print("run_compat: --seeds must be >= 1", file=sys.stderr)
        return 1

    curdle_path = Path(args.curdle).resolve()
    if not curdle_path.is_file():
        print(f"run_compat: curdle binary not found: {curdle_path}", file=sys.stderr)
        return 1
    curdle = str(curdle_path)
    repo = Path(args.repo).resolve()
    compat_src = repo / "tests" / "compat"
    ext = ".exe" if os.name == "nt" else ""
    seeds_str = str(args.seeds)

    with tempfile.TemporaryDirectory(prefix="curdle-compat-") as tmp:
        tmp_base = Path(tmp) / "compat"
        shutil.copytree(compat_src, tmp_base)

        lic = tmp_base / "license_vm"
        run_step(
            [curdle, "explain", "--preset", "hardened", "--vm", "mix_key", "--vm", "byte_at", "--vm", "check_str_vm", "--json"],
            lic,
            quiet_stdout=True,
        )
        run_step(
            [curdle, "verify", "--preset", "standard", "--protect", "check", "--case", "ADMINKEY", "--case", "OOB"],
            lic,
        )
        lic_cases = ["--case", "ADMINKEY", "--case", "MAIN-ARM-SECRET-7777", "--case", "OOB"]
        if os.name != "nt":
            lic_cases.extend(["--case", ""])
        run_step(
            [
                curdle,
                "verify",
                "--preset",
                "hardened",
                "--vm",
                "mix_key",
                "--vm",
                "byte_at",
                "--vm",
                "check_str_vm",
                *lic_cases,
                "--seeds",
                seeds_str,
            ],
            lic,
        )
        lic_bin = f"license_vm-obf{ext}"
        run_step(
            [curdle, "build", "--preset", "hardened", "--vm", "mix_key", "--vm", "byte_at", "--vm", "check_str_vm", "-o", lic_bin],
            lic,
        )
        run_step(
            [
                curdle,
                "inspect",
                lic_bin,
                "--fail-on-leak",
                "--max-paths",
                "0",
                "--deny",
                "ADMINKEY",
                "--deny",
                "ROOTPASS",
                "--deny",
                "OPERATOR",
                "--deny",
                "MATCH-ARM-SECRET-9981",
                "--deny",
                "MAINKEY8",
                "--deny",
                "MAIN-ARM-SECRET-7777",
                "--deny",
                "ARMELSEBODY",
                "--deny",
                "LICENSESECRETMISSING",
            ],
            lic,
        )

        cm = tmp_base / "checked_math"
        run_step(
            [
                curdle,
                "verify",
                "--preset",
                "hardened",
                "--vm",
                "add_u8_vm",
                "--case",
                "norm",
                "--case",
                "neg",
                "--case",
                "ovf64",
                "--case",
                "ovf32",
                "--case",
                "ovf8",
                "--seeds",
                seeds_str,
            ],
            cm,
        )
        cm_bin = f"checked_math-obf{ext}"
        run_step([curdle, "build", "--preset", "hardened", "--vm", "add_u8_vm", "-o", cm_bin], cm)
        run_step([curdle, "inspect", cm_bin, "--fail-on-leak", "--max-paths", "0"], cm)

        mns = tmp_base / "multi_ns"
        run_step([curdle, "explain", "--json"], mns, quiet_stdout=True)
        run_step([curdle, "verify", "--case", "hit", "--case", "miss"], mns)
        mns_bin = f"my_app-obf{ext}"
        run_step([curdle, "build", "--preset", "hardened", "-o", mns_bin], mns)
        run_step(
            [curdle, "inspect", mns_bin, "--fail-on-leak", "--max-paths", "0", "--deny", "AUTH-BANNER-SECRET-42"],
            mns,
        )

        ge = tmp_base / "generics_enums"
        run_step(
            [curdle, "verify", "--preset", "hardened", "--rename-pub", "--case", "TAG", "--case", "NUM", "--case", "BAD", "--case", "OTHER"],
            ge,
        )
        ge_bin = f"generics-obf{ext}"
        run_step([curdle, "build", "--preset", "hardened", "--rename-pub", "-o", ge_bin], ge)
        run_step(
            [curdle, "inspect", ge_bin, "--fail-on-leak", "--max-paths", "0", "--deny", "ENUM-PAYLOAD-SECRET-77"],
            ge,
        )

    print(f"run_compat: PASS (4/4 packages, seeds={args.seeds})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
