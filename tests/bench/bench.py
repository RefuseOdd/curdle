#!/usr/bin/env python3
"""Reproducible size, build-time, and CPU-bound runtime benchmark suite for Curdle."""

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


COMPUTE_PKG_BLOOD = """Package {
    name: "compute_bench"
    version: "0.1.0"
    entry: "compute_bench.main"
    src: "src"
    ffi: Ffi {}
}
"""

COMPUTE_MAIN_BLOOD = """namespace compute_bench

priv fn hot_mix(rounds: i64, seed: i64) -> i64 {
    let acc: i64 = seed ^ 0x1337c0de
    let i: i64 = 0
    while i < rounds {
        let step = (acc ^ i).wrapping_add(0x9e3779b9)
        if (step & 3) == 0 {
            acc = step.wrapping_mul(3) ^ (acc >> 3)
        } else {
            acc = step.wrapping_sub(i ^ 0x55aa55)
        }
        i = i + 1
    }
    acc
}

pub fn main() -> u8 needs { std.sys.Env, std.sys.Stdio } fails { std.sys.IoError } {
    let args = std.os.args()
    let mode = if args.len() > 0 { args[0] } else { "full" }
    let rounds: i64 = if mode == "vm" { 40000 } else { 4000000 }
    let out = hot_mix(rounds, 42)
    std.sys.Stdio.write_out("${out}\\n")?
    0
}
"""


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
    return statistics.median(samples)


def main() -> int:
    ap = argparse.ArgumentParser(description="Benchmark Curdle size, build time, and runtime.")
    ap.add_argument("--curdle", required=True, help="Path to curdle binary.")
    ap.add_argument("--repo", default=".", help="Path to curdle repository root.")
    ap.add_argument("--seed", default="0123456789abcdef", help="Deterministic curdle seed.")
    ap.add_argument("--out-json", default="", help="Optional path to write JSON report.")
    ap.add_argument("--check-budgets", action="store_true", help="Fail if size, build-time, or runtime budgets are exceeded.")
    args = ap.parse_args()

    curdle = Path(args.curdle).resolve()
    if not curdle.is_file():
        print(f"bench: curdle binary not found: {curdle}", file=sys.stderr)
        return 1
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

        std_ratio_raw = sz_std / sz_plain
        hard_ratio_raw = sz_hard / sz_plain
        vm_ratio_raw = sz_vm / sz_plain

        report["benchmarks"]["checked_math"] = {
            "plain": {"size_bytes": sz_plain, "build_ms": round(b_plain, 1)},
            "standard": {"size_bytes": sz_std, "size_ratio": round(std_ratio_raw, 3), "build_ms": round(b_std, 1)},
            "hardened": {"size_bytes": sz_hard, "size_ratio": round(hard_ratio_raw, 3), "build_ms": round(b_hard, 1)},
            "hardened_vm": {"size_bytes": sz_vm, "size_ratio": round(vm_ratio_raw, 3), "build_ms": round(b_vm, 1)},
        }

        compute_dir = tmp_dir / "compute_bench"
        (compute_dir / "src").mkdir(parents=True, exist_ok=True)
        (compute_dir / "package.blood").write_text(COMPUTE_PKG_BLOOD, encoding="utf-8")
        (compute_dir / "src" / "main.blood").write_text(COMPUTE_MAIN_BLOOD, encoding="utf-8")

        c_plain = tmp_dir / f"compute_plain{ext}"
        c_std = tmp_dir / f"compute_std{ext}"
        c_hard = tmp_dir / f"compute_hard{ext}"
        c_vm = tmp_dir / f"compute_vm{ext}"

        run_cmd(["blood", "build", "--release", "-o", str(c_plain)], compute_dir)
        run_cmd([str(curdle), "build", "--preset", "standard", "--seed", args.seed, "-o", str(c_std)], compute_dir)
        run_cmd([str(curdle), "build", "--preset", "hardened", "--seed", args.seed, "-o", str(c_hard)], compute_dir)
        run_cmd(
            [str(curdle), "build", "--preset", "hardened", "--vm", "hot_mix", "--seed", args.seed, "-o", str(c_vm)],
            compute_dir,
        )

        rt_plain_raw = measure_runtime_ms(c_plain, ["full"])
        rt_std_raw = measure_runtime_ms(c_std, ["full"])
        rt_hard_raw = measure_runtime_ms(c_hard, ["full"])
        rt_vm_raw = measure_runtime_ms(c_vm, ["vm"])

        report["benchmarks"]["compute_loop"] = {
            "plain_4m_ms": round(rt_plain_raw, 2),
            "standard_4m_ms": round(rt_std_raw, 2),
            "hardened_4m_ms": round(rt_hard_raw, 2),
            "vm_40k_ms": round(rt_vm_raw, 2),
        }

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
        self_ratio_raw = sz_self_hard / self_plain
        report["benchmarks"]["curdle_self"] = {
            "plain_size_bytes": self_plain,
            "hardened_size_bytes": sz_self_hard,
            "size_ratio": round(self_ratio_raw, 3),
            "hardened_build_ms": round(b_self_hard, 1),
        }

        budgets = {
            "checked_math_standard_max_ratio": 1.5,
            "checked_math_hardened_max_ratio": 2.0,
            "checked_math_vm_max_ratio": 2.5,
            "curdle_self_hardened_max_ratio": 2.5,
            "curdle_self_hardened_max_build_ms": 240000.0,
            "compute_standard_4m_max_ms": 2000.0,
            "compute_hardened_4m_max_ms": 4000.0,
            "compute_vm_40k_max_ms": 15000.0,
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
        if b_self_hard > budgets["curdle_self_hardened_max_build_ms"]:
            violations.append(
                f"curdle_self hardened build {b_self_hard:.1f}ms > {budgets['curdle_self_hardened_max_build_ms']}ms"
            )
        if rt_std_raw > budgets["compute_standard_4m_max_ms"]:
            violations.append(
                f"compute_loop standard {rt_std_raw:.2f}ms > {budgets['compute_standard_4m_max_ms']}ms"
            )
        if rt_hard_raw > budgets["compute_hardened_4m_max_ms"]:
            violations.append(
                f"compute_loop hardened {rt_hard_raw:.2f}ms > {budgets['compute_hardened_4m_max_ms']}ms"
            )
        if rt_vm_raw > budgets["compute_vm_40k_max_ms"]:
            violations.append(
                f"compute_loop vm {rt_vm_raw:.2f}ms > {budgets['compute_vm_40k_max_ms']}ms"
            )

        if args.check_budgets and violations:
            report["passed"] = False
            report["violations"] = violations

    print("Curdle Benchmark Report:")
    print(
        f"  checked_math: plain={sz_plain}B | "
        f"std={sz_std}B ({round(std_ratio_raw, 3)}x) | "
        f"hard={sz_hard}B ({round(hard_ratio_raw, 3)}x) | "
        f"vm={sz_vm}B ({round(vm_ratio_raw, 3)}x)"
    )
    print(
        f"  compute_loop: plain_4m={round(rt_plain_raw, 2)}ms | "
        f"std_4m={round(rt_std_raw, 2)}ms | "
        f"hard_4m={round(rt_hard_raw, 2)}ms | "
        f"vm_40k={round(rt_vm_raw, 2)}ms"
    )
    print(
        f"  curdle_self:  plain={self_plain}B | hard={sz_self_hard}B ({round(self_ratio_raw, 3)}x, build={round(b_self_hard, 1)}ms)"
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
