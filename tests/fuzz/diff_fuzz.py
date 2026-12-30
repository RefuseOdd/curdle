#!/usr/bin/env python3
"""Reproducible differential fuzzer for Curdle (stock vs standard vs hardened vs VM)."""

import argparse
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def rand_i64_const(rng: random.Random) -> int:
    choices = [
        rng.randint(2, 500),
        rng.randint(10_000, 999_999),
        rng.randint(10_000_000, 2_000_000_000),
        -rng.randint(2, 50_000),
    ]
    return rng.choice(choices)


def rand_i32_const(rng: random.Random) -> int:
    choices = [
        rng.randint(2, 250),
        rng.randint(1000, 500_000),
        -rng.randint(2, 50_000),
    ]
    return rng.choice(choices)


def gen_expr_i64(rng: random.Random, lhs: str, rhs: str) -> str:
    op = rng.choice(["wrap_add", "wrap_sub", "xor", "and", "or", "checked_add", "checked_sub"])
    c = rand_i64_const(rng)
    if op == "wrap_add":
        return f"({lhs}.wrapping_add({rhs})).wrapping_add({c})"
    if op == "wrap_sub":
        return f"({lhs}.wrapping_sub({rhs})).wrapping_sub({c})"
    if op == "xor":
        return f"({lhs} ^ {rhs}) ^ {c}"
    if op == "and":
        return f"({lhs} & {c}) ^ {rhs}"
    if op == "or":
        return f"({lhs} | {c}) ^ {rhs}"
    if op == "checked_add":
        small = rng.randint(2, 1000)
        return f"(({lhs} & 1048575) + ({rhs} & 1048575)) + {small}"
    small = rng.randint(2, 1000)
    return f"(({lhs} & 1048575) - ({rhs} & 1048575)) - {small}"


def gen_program(rng: random.Random, idx: int) -> tuple[str, list[str]]:
    pkg = f"fuzz_{idx}"
    c_cmp = rand_i64_const(rng)
    c_mul = rng.randint(3, 97)
    c_32a = rand_i32_const(rng)
    c_32b = rand_i32_const(rng)
    loop_n = rng.randint(3, 7)

    e1 = gen_expr_i64(rng, "a", "b")
    e2 = gen_expr_i64(rng, "acc", "i")
    e3 = gen_expr_i64(rng, "acc", "t")

    secret = f"FUZZ-SECRET-{idx}-{rng.randint(10000, 99999)}"
    src = f"""namespace {pkg}

priv fn f_vm_0(a: i64, b: i64) -> i64 {{
    let t: i64 = {e1}
    let acc: i64 = t
    let i: i64 = 0
    while i < {loop_n} {{
        if (i & 1) == 0 {{
            acc = {e2}
        }} else {{
            acc = acc.wrapping_mul({c_mul}) ^ i
        }}
        i = i + 1
    }}
    if acc == {c_cmp} {{
        {e3}
    }} else if acc < 0 {{
        acc.wrapping_add({rand_i64_const(rng)})
    }} else {{
        acc.wrapping_sub({rand_i64_const(rng)})
    }}
}}

priv fn f_vm_1(x: i32, y: i32) -> i32 {{
    let p: i32 = (x & 32767) + (y & 32767)
    let q: i32 = p - ({abs(c_32a) % 1024 + 2})
    if q == {c_32b} {{
        q ^ {rand_i32_const(rng)}
    }} else {{
        q
    }}
}}

priv fn f_ov_trap(a: i64, b: i64) -> i64 {{
    a + b
}}

priv fn f_byte_at(s: str, i: u64) -> u8 {{
    s.byte(i)
}}

priv fn f_match(k: str) -> u64 {{
    match k {{
        "ALPHA" => 11,
        "BETA" => 22,
        "{secret}" => 99,
        _ => 0,
    }}
}}

pub fn main() -> u8 needs {{ std.sys.Env, std.sys.Stdio }} fails {{ std.sys.IoError }} {{
    let args = std.os.args()
    let mode = if args.len() > 0 {{ args[0] }} else {{ "a" }}
    if mode == "ovf" {{
        let v = f_ov_trap(9223372036854775807, 1)
        std.sys.Stdio.write_out("${{v}}\n")?
        return 0
    }}
    if mode == "oob" {{
        let b = f_byte_at("XYZ", 5)
        std.sys.Stdio.write_out("${{b}}\n")?
        return 0
    }}
    if mode == "m" {{
        let v = f_match("{secret}")
        std.sys.Stdio.write_out("m=${{v}}\n")?
        return 0
    }}
    let r0 = f_vm_0({rng.randint(-5000, 5000)}, {rng.randint(-5000, 5000)})
    let r1 = f_vm_1({rng.randint(-1000, 1000)}, {rng.randint(-1000, 1000)})
    let b0 = f_byte_at("HELLO", 1)
    std.sys.Stdio.write_out("r0=${{r0}} r1=${{r1}} b0=${{b0}}\n")?
    0
}}
"""
    cases = ["a", "m", "ovf", "oob"]
    return src, cases


def write_pkg(pkg_dir: Path, idx: int, src: str) -> None:
    (pkg_dir / "src").mkdir(parents=True, exist_ok=True)
    pkg_toml = f"""Package {{
    name: "fuzz_{idx}"
    version: "0.1.0"
    entry: "fuzz_{idx}.main"
    src: "src"
    ffi: Ffi {{}}
}}
"""
    (pkg_dir / "package.blood").write_text(pkg_toml, encoding="utf-8")
    (pkg_dir / "src" / "main.blood").write_text(src, encoding="utf-8")


def run_verify(
    curdle: str,
    pkg_dir: Path,
    preset: str,
    vm_fns: list[str],
    cases: list[str],
    obf_seed: str,
) -> tuple[list[str], subprocess.CompletedProcess | None, str]:
    cmd = [curdle, "verify", "--preset", preset, "--seed", obf_seed, "--json"]
    for fn in vm_fns:
        cmd.extend(["--vm", fn])
    for c in cases:
        cmd.extend(["--case", c])
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(pkg_dir),
            capture_output=True,
            text=True,
            timeout=180,
        )
        return cmd, proc, ""
    except subprocess.TimeoutExpired:
        return cmd, None, "curdle verify timed out after 180s"


def save_failure(keep_dir: str, name: str, pkg_dir: Path, cmd: list[str], reason: str) -> None:
    if not keep_dir:
        return
    dest = Path(keep_dir) / name
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(pkg_dir, dest)
    (dest / "repro.txt").write_text(
        f"reason: {reason}\ncmd: {' '.join(cmd)}\n",
        encoding="utf-8",
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="Differential fuzzer for Curdle.")
    ap.add_argument("--curdle", required=True, help="Path to curdle binary.")
    ap.add_argument("--count", type=int, default=6, help="Number of random programs.")
    ap.add_argument("--seed", type=int, default=20260202, help="PRNG seed.")
    ap.add_argument("--curdle-seeds", type=int, default=2, help="Seeds per curdle verify.")
    ap.add_argument("--keep-failures", default="", help="Directory to save failing fixtures.")
    args = ap.parse_args()

    if args.count < 1:
        print("diff_fuzz: --count must be >= 1", file=sys.stderr)
        return 1
    if args.curdle_seeds < 1:
        print("diff_fuzz: --curdle-seeds must be >= 1", file=sys.stderr)
        return 1

    curdle = str(Path(args.curdle).resolve())
    rng = random.Random(args.seed)
    total_checks = 0
    failures = 0

    with tempfile.TemporaryDirectory(prefix="curdle-fuzz-") as tmp:
        tmp_root = Path(tmp)
        for i in range(args.count):
            src, cases = gen_program(rng, i)
            pkg_dir = tmp_root / f"fuzz_{i}"
            write_pkg(pkg_dir, i, src)

            modes = [
                ("standard", []),
                ("hardened", []),
                ("hardened+vm", ["f_vm_0", "f_vm_1", "f_byte_at", "f_ov_trap"]),
            ]
            for label, vm_fns in modes:
                preset = "standard" if label == "standard" else "hardened"
                for si in range(args.curdle_seeds):
                    obf_seed = f"{rng.getrandbits(64):016x}"
                    cmd, proc, err = run_verify(curdle, pkg_dir, preset, vm_fns, cases, obf_seed)
                    fail_reason = ""
                    if proc is None:
                        fail_reason = err
                    elif proc.returncode != 0:
                        fail_reason = f"exit code {proc.returncode}"
                    else:
                        try:
                            data = json.loads(proc.stdout)
                        except json.JSONDecodeError as je:
                            fail_reason = f"invalid verify JSON: {je}"
                        else:
                            if not isinstance(data, dict):
                                fail_reason = f"verify JSON is not an object: {type(data).__name__}"
                            elif data.get("passed") is not True or data.get("cases_passed") != len(cases):
                                fail_reason = (
                                    f"unexpected verify result: passed={data.get('passed')} "
                                    f"cases_passed={data.get('cases_passed')} expected={len(cases)}"
                                )
                    if fail_reason:
                        failures += 1
                        print(
                            f"[FAIL] program=fuzz_{i} mode={label} seed={args.seed} "
                            f"obf_seed={obf_seed} ({fail_reason})"
                        )
                        if proc is not None:
                            if proc.stdout:
                                print(proc.stdout)
                            if proc.stderr:
                                print(proc.stderr, file=sys.stderr)
                        save_failure(
                            args.keep_failures,
                            f"fuzz_{i}_{label.replace('+', '_')}_{si}",
                            pkg_dir,
                            cmd,
                            fail_reason,
                        )
                        return 1
                    total_checks += len(cases)
            print(
                f"[PASS] program=fuzz_{i} (standard, hardened, hardened+vm; "
                f"{len(cases)} cases x {args.curdle_seeds} seeds)"
            )

    print(
        f"diff_fuzz: PASS programs={args.count} total_case_runs={total_checks} "
        f"seed={args.seed} failures={failures}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
