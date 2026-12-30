#!/usr/bin/env python3
"""Reproducible size, build-time, and runtime benchmark suite for Curdle."""

import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def run_cmd(cmd: list[str], cwd: Path) -> tuple[float, subprocess.CompletedProcess]:
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, timeout=300)
    dt_ms = (time.perf_counter() - t0) * 1000.0
    if proc.returncode != 0:
        print(f"Command failed ({proc.returncode}): {' '.join(cmd)}", file=sys.stderr)
        print(proc.stdout, file=sys.stderr)
        print(proc.stderr, file=sys.stderr)
        raise RuntimeError(f"command failed: {cmd[0]}")
    return dt_ms, proc


def measure_runtime_ms(exe: Path, args: list[str], runs: int = 5) -> float:
    samples: list[float] = []
    for _ in range(runs):
        t0 = time.perf_counter()
        proc = subprocess.run([str(exe)] + args, capture_output=True, text=True, timeout=60)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        if proc.returncode != 0:
            raise RuntimeError(f"benchmark binary failed with {proc.returncode}")
        samples.append(dt_ms)
    return round(statistics.median(samples), 2)


def main() -> int:
    ap = argparse.ArgumentParser(description="Benchmark Curdle size, build time, and runtime.")
    ap.add_argument("--curdle", required=True, help="Path to curdle binary.")
    ap.add_argument("--repo", default=".", help="Path to curdle repository root.")
    ap.add_argument("--seed", default="0123456789abcdef", help="Deterministic curdle seed.")
    ap.add_argument("--out-json", default="", help="Optional path to write JSON report.")
    ap.add_argument("--check-budgets", action="store_true", help="Fail if size ratios exceed budgets.")
    args = ap.parse_args()

    curdle = Path(args.curdle).resolve()
    repo = Path(args.repo).resolve()
    ext = ".exe" if os.name == "nt" else ""

    report: dict = {"seed": args.seed, "benchmarks": {}, "budgets": {}, "passed": True}

    with tempfile.TemporaryDirectory(prefix="curdle-bench-") as tmp:
        tmp_dir = Path(tmp)
        sample_src = repo / "tests" / "compat" / "checked_math"
        sample_dir = tmp_dir / "checked_math"
        shutil.copytree(sample_src, sample_dir)

        plain_bin = tmp_dir / f"checked_plain{ext}"
        std_bin = tmp_dir / f"checked_std{ext}"
        hard_bin = tmp_dir / f"checked_hard{ext}"
        vm_bin = tmp_dir / f"checked_vm{ext}"

        b_plain, _ = run_cmd(["blood", "build", "--release", "-o", str(plain_bin)], sample_dir)
        b_std, _ = run_cmd(
            [str(curdle), "build", "--preset", "standard", "--seed", args.seed, "-o", str(std_bin)],
            sample_dir,
        )
        b_hard, _ = run_cmd(
            [str(curdle), "build", "--preset", "hardened", "--seed", args.seed, "-o", str(hard_bin)],
            sample_dir,
        )
        b_vm, _ = run_cmd(
            [
                str(curdle),
                "build",
                "--preset",
                "hardened",
                "--vm",
                "score64",
                "--vm",
                "score32",
                "--seed",
                args.seed,
                "-o",
                str(vm_bin),
            ],
            sample_dir,
        )

        sz_plain = plain_bin.stat().st_size
        sz_std = std_bin.stat().st_size
        sz_hard = hard_bin.stat().st_size
        sz_vm = vm_bin.stat().st_size

        rt_plain = measure_runtime_ms(plain_bin, ["norm"])
        rt_std = measure_runtime_ms(std_bin, ["norm"])
        rt_hard = measure_runtime_ms(hard_bin, ["norm"])
        rt_vm = measure_runtime_ms(vm_bin, ["norm"])

        checked_entry = {
            "plain": {"size_bytes": sz_plain, "build_ms": round(b_plain, 1), "run_ms": rt_plain},
            "standard": {
                "size_bytes": sz_std,
                "size_ratio": round(sz_std / sz_plain, 3),
                "build_ms": round(b_std, 1),
                "run_ms": rt_std,
            },
            "hardened": {
                "size_bytes": sz_hard,
                "size_ratio": round(sz_hard / sz_plain, 3),
                "build_ms": round(b_hard, 1),
                "run_ms": rt_hard,
            },
            "hardened_vm": {
                "size_bytes": sz_vm,
                "size_ratio": round(sz_vm / sz_plain, 3),
                "build_ms": round(b_vm, 1),
                "run_ms": rt_vm,
            },
        }
        report["benchmarks"]["checked_math"] = checked_entry

        self_plain = curdle.stat().st_size
        self_hard_bin = tmp_dir / f"curdle_hard{ext}"
        self_map = tmp_dir / "curdle_self_map.json"
        b_self_hard, _ = run_cmd(
            [
                str(curdle),
                "build",
                "--preset",
                "hardened",
                "--seed",
                args.seed,
                "--map-out",
                str(self_map),
                "-o",
                str(self_hard_bin),
            ],
            repo,
        )
        sz_self_hard = self_hard_bin.stat().st_size
        std_ratio_raw = sz_std / sz_plain
        hard_ratio_raw = sz_hard / sz_plain
        vm_ratio_raw = sz_vm / sz_plain
        self_ratio_raw = sz_self_hard / self_plain
        self_ratio = round(self_ratio_raw, 3)
        report["benchmarks"]["curdle_self"] = {
            "plain_size_bytes": self_plain,
            "hardened_size_bytes": sz_self_hard,
            "size_ratio": self_ratio,
            "hardened_build_ms": round(b_self_hard, 1),
        }

        budgets = {
            "checked_math_standard_max_ratio": 1.6,
            "checked_math_hardened_max_ratio": 2.5,
            "checked_math_vm_max_ratio": 3.0,
            "curdle_self_hardened_max_ratio": 2.5,
        }
        report["budgets"] = budgets

        violations: list[str] = []
        if std_ratio_raw > budgets["checked_math_standard_max_ratio"]:
            violations.append(
                f"checked_math standard ratio {std_ratio_raw:.6f} > {budgets['checked_math_standard_max_ratio']}"
            )
        if hard_ratio_raw > budgets["checked_math_hardened_max_ratio"]:
            violations.append(
                f"checked_math hardened ratio {hard_ratio_raw:.6f} > {budgets['checked_math_hardened_max_ratio']}"
            )
        if vm_ratio_raw > budgets["checked_math_vm_max_ratio"]:
            violations.append(
                f"checked_math hardened+vm ratio {vm_ratio_raw:.6f} > {budgets['checked_math_vm_max_ratio']}"
            )
        if self_ratio_raw > budgets["curdle_self_hardened_max_ratio"]:
            violations.append(
                f"curdle_self hardened ratio {self_ratio_raw:.6f} > {budgets['curdle_self_hardened_max_ratio']}"
            )

        if args.check_budgets and violations:
            report["passed"] = False
            report["violations"] = violations

    print("Curdle Benchmark Report:")
    print(
        f"  checked_math: plain={sz_plain}B ({rt_plain}ms) | "
        f"std={sz_std}B ({checked_entry['standard']['size_ratio']}x, {rt_std}ms) | "
        f"hard={sz_hard}B ({checked_entry['hardened']['size_ratio']}x, {rt_hard}ms) | "
        f"vm={sz_vm}B ({checked_entry['hardened_vm']['size_ratio']}x, {rt_vm}ms)"
    )
    print(
        f"  curdle_self:  plain={self_plain}B | hard={sz_self_hard}B ({self_ratio}x, build={round(b_self_hard, 1)}ms)"
    )

    if args.out_json:
        Path(args.out_json).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    if not report["passed"]:
        for v in report.get("violations", []):
            print(f"BUDGET VIOLATION: {v}", file=sys.stderr)
        return 1
    print("bench: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
