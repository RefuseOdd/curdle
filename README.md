<div align="center">

<img src="assets/banner.png" alt="Curdle — Release obfuscator for the Blood programming language" width="100%">

[![CI](https://github.com/RefuseOdd/curdle/actions/workflows/ci.yml/badge.svg)](https://github.com/RefuseOdd/curdle/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/RefuseOdd/curdle?color=dc1f3a)](https://github.com/RefuseOdd/curdle/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](./LICENSE)

[Quick start](#quick-start) · [Before and after](#before-and-after) · [Commands](#commands) · [Security limits](#security-limits)

</div>

**Curdle** is a Blood obfuscator that hides private names, strings, logic, and source paths in your [Blood](https://github.com/anomalyco/blood) release binaries without editing your original `.blood` files.

<p align="center">
  <img src="assets/demo.png" alt="Curdle terminal demo" width="800">
</p>

## What Curdle does

- **Opt-in multi-ISA bytecode virtualization (`--vm` / `vm_functions`, `--vm-isa auto|reg|stack`):** Compiles selected sensitive functions (integers, `f32`/`f64` floats, `str`/slices/`Option`/2–4 field flat scalar aggregate structs and tuples, `ptr` loads and stores, `phi`, `select`, direct helper calls including aggregate args/returns, and checked overflow/bounds traps) into **two distinct VM architectures** — a **4-word Register VM** (`@_curdle_vmht_*`) and a **3-word Stack+Accumulator VM** (`@_curdle_svmht_*` with masked operand stack, masked accumulator, 3-lane word permutation, and distinct bytecode stream cipher & rolling-key schedule). In default `auto` mode, multi-function builds automatically mix both ISAs inside the same binary. Both ISAs use **direct-threaded `indirectbr` dispatch** (no central `vm_loop` — hot handlers fetch, decrypt, and jump directly to the next handler with per-site RTK zero-masked salts that prevent `-O2` tail-merging), **per-call dynamically masked operand, register, stack, and accumulator slots** (`%vm_rm`/`%vm_rms`/`%vm_om1..3` and `%svm_rm`/`%svm_rms`/`%svm_am`/`%svm_om1..2` mixed on every VM entry with `@_curdle_ent_*` + `llvm.readcyclecounter()` + ASLR stack entropy so no decoded operand sits in plaintext across dispatches and repeated calls use distinct encodings), **seed-shuffled handler block layout and table initialization order**, **ISA-specific fused superoperators**, **polymorphic 4-mode rolling-key update algebra**, startup-encrypted 64-entry handler address tables decrypted per dispatch, **100%-coverage volatile in-flight bytecode, branch-delta, and 3-algorithm native `.text` machine-code integrity verification** (during `curdle build`, VM interpreters, white-box evaluators, checksum helpers, VM handler-table and RTK initializers, anti-debug helpers, and indirect-call getters are placed into a dedicated executable section `curdle_x`/`__TEXT,__curdle_x`/`.curdx` — keeping the sealed region focused on core VM and security code rather than flattened function bodies — and post-link sealed across ELF64, Mach-O64 with automatic ad-hoc `codesign`, and PE32+ with **three independent digests**: forward 8B+1B avalanche, reverse backward avalanche, and stride-16 interleaved two-pass avalanche; VM bytecode and branch deltas are verified via volatile reads at startup, lazy Bank-2 init, VM entry, before every VM direct helper call, every 64 transfers, per-jump/branch dynamic-index, and before VM exit, while native `.text` in `curdle_x` is verified across all three mutually-checking verifiers via salted volatile reads at startup (`v0` + `v1` + `v2`), lazy Bank-2 init (`v1` + `v2`), VM entry—where the salted verifier output directly derives the handler-table and rolling keys so zero-returning or constant stubs fail across sites—before every VM direct helper call, and before VM exit, catching both on-disk patches and live in-memory software breakpoints across `-O2`/`-O3`), encrypted branch deltas, **atomic dual-bank runtime key derivation** (a startup bank plus a thread-safe once-initialized lazy secondary bank `@_curdle_rtk2_*` that stays zero until first protected call), per-index masked memory, diversified dual-variant affine, degree-2 polynomial, **full-width degree-4 Feistel-polynomial**, and **full-width 64-bit degree-3 nonlinear S-box encoded-domain white-box table (`@_curdle_wb_eval{0,1,2}_*`)** MBA handlers (with per-function randomized handler polymorphism across `add`/`sub`/`xor`/`and`/`or`/`mul` and direct zero-plaintext register/stack/accumulator re-keying across data-movement handlers, register/stack and fused-immediate `eq`/`ne` comparisons, and white-box-selected direct binary, `_alt`, and superoperator handlers in both ISAs using non-reassociable runtime-zero-guarded masks so plaintext operands and results are not materialized across those handler boundaries even after `-O3` (non-white-box MBA/ordered-compare/shift/mul/div/imm handlers still unmask operands)), and decoy handlers.
- **Control-flow flattening, call-graph indirection & logic obfuscation (`hardened` or `--protect`):** Flattens eligible user functions in LLVM IR into **direct-threaded indirect-branch (`indirectbr`) state machines** (per-block inline `indirectbr` for `<=12` blocks and 4 round-robin salted `indirectbr` dispatch relays for `13–64` block functions so $O(N)$ IR CFG edges cover medium-to-large functions without a plaintext `switch`) backed by startup-encrypted shuffled `blockaddress` tables (`@_curdle_cffht_*`), **key-hidden state decoding and per-edge encrypted transitions** (raising static de-flattening cost by removing plaintext state decode constants and edge deltas), **ASLR stack-entropy mixed split 32-bit state shares**, volatile dynamic-index in-flight checks on a sampled rodata word, live decoy states, barrier-free RTK-rooted opaque predicates, and atomic lazy dual-bank startup guards (with atomic Bank-1 guards also protecting unflattened hardened functions against early-constructor races, falling back to `switch i32` for mega-functions `>64` blocks or `comdat`/`available_externally` IR while skipping quoted-name functions, and supporting `switch`, intra-unit `phi`, and cross-block scalar SSA spilling). Rewrites internal calls through a startup-encrypted function pointer table (`@_curdle_icall_*`) decrypted on demand, verifies rodata, encrypted white-box encoded-domain tables (`@_curdle_wbe_*`), and VM bytecode/branch-delta tables both at startup and on lazy secondary-bank initialization to silently poison runtime keys and white-box tables on modification, rewrites 32/64-bit plain and checked `+`/`-` plus `xor`, `and`, `or`, and `mul` via randomized 1-level, 2-level, invertible affine, degree-2 polynomial, **full-width degree-4 Feistel-polynomial**, and **multi-evaluator full-width 64-bit degree-3 nonlinear S-box & ISW Boolean-masked white-box evaluation** (up to three structurally distinct helpers `@_curdle_wb_eval{0,1,2}_*` emitted on demand in shards that call them and placed in `curdle_x` when text sealing is active, with multi-shard `linkonce_odr` deduplication of `@_curdle_wbe_*`, `@_curdle_at_chk_*`, and `@_curdle_text_verify_*_v{0,1,2}`, per-evaluator permuted opcodes, permuted table layouts, three distinct post-`-O3` CFG topologies, distinct RTK slots, RTK-masked metadata at rest in `@_curdle_wbt_*`, nine seed-generated $\text{GF}(2^4)$-inversion affine-equivalent degree-3 nonlinear 4-bit S-boxes with maximum nonlinearity 4 (dynamically re-keyed on every process startup via fresh per-execution invertible $\text{AGL}(4,2)$ affine maps in `@_curdle_wb_rekey_*` seeded from `llvm.readcyclecounter()` + ASLR stack/code entropy, preserving exact degree 3 and nonlinearity 4 while giving every execution distinct in-memory S-box tables), full 64-bit per-call dynamically masked I/O encodings (advancing a thread-local stack Weyl state seeded from `@_curdle_ent_*` + `llvm.readcyclecounter()` + ASLR stack address so even repeated calls to the exact same site use fresh `a_enc`/`b_enc`/`op_enc`/`r_enc`, carry, and ISW masks), opaque-zero-guarded encoded-domain chaining across single-use consecutive `i64` white-box operations so chained intermediates are re-keyed without plaintext unmasking, evaluating the low 16 bits across four independently masked nibbles inside the per-execution nonlinear S-box domain via `E_a`/`E_b`/`T_*`/`T_not_b`/`D_r` lookup tables with five independent per-site dynamic carry mask bits across bits 0/4/8/12/16, and the upper 48 bits in place at bits 16–63 via triple-opaque-zero-guarded first-order ISW Boolean-masked gates and a 6-round masked Kogge-Stone parallel-prefix adder with pairwise-independent per-round masks and masked carry propagation from bit 15, so no plaintext input, carry, or output bit across all 64 bits of `xor`, `and`, `or`, `add`, and `sub` is ever unmasked inside the evaluator even after barrier-stripped `-O3`, defeating static-mask RAM-dump decoding-switch replacement and single-site differential trace analysis, with secret-keyed nonlinear per-call randomized opcode selectors) Mixed Boolean-Arithmetic (keeping Blood's exact overflow traps and resisting static algebraic simplifiers like GAMBA/SiMBA even after `asm`+`volatile` stripping at `-O3`), and hides `i8`/`i16`/`i32`/`i64` constants across arithmetic, shifts, divisions, direct call arguments, `select`, `icmp`, `store`, `ret`, and `switch` using dual-bank runtime key tables that survive `asm`+`volatile` stripping at `-O2`/`-O3`.
- **Opt-in continuous anti-debug (`--anti-debug` / `anti_debug = true`):** Adds live cross-platform debugger checks (Linux raw inline `syscall`/`svc #0` `openat`+`read`+`close` scan of encrypted `/proc/self/status` `TracerPid` with zero `libc` PLT hooks on `x86_64`/`aarch64`, Windows `IsDebuggerPresent` + `CheckRemoteDebuggerPresent`, macOS live `sysctl` `KERN_PROC_PID` `P_TRACED` check + thread-safe once-only `ptrace(PT_DENY_ATTACH)`), using an atomic traced-only latch across shards (never caching a clean state so post-startup late debugger attachment is caught live on every VM entry; note that each VM entry performs a live OS probe, adding a few microseconds per VM call) and placed inside the sealed `curdle_x` executable section. With `hardened`, `--protect`, or `--vm`, debugger detection silently poisons the runtime key table, white-box tables, and VM handler/rolling keys (which can cause wrong outputs, traps, aborts, or hangs); on `standard` without `--protect`/`--vm`, it traps immediately. Unsupported target triples or conflicting OS symbol declarations fail loudly.
- **Renames private symbols (and optional `pub` symbols):** Replaces `priv fn` and `priv const` names with per-build `_c...` hashes. Pass `--rename-pub` (or set `rename_pub = true` in `curdle.toml`) to also rename safe non-`main` `pub fn` and `pub const` declarations (and hide same-namespace `pub const` strings) in standalone apps. Public APIs, `main`, struct fields, methods, qualified calls, and `std`/`pkg` modules stay intact.
- **Hides strings with multiple decoders:** Converts string literals into byte arrays decoded at runtime by a build-specific stream cipher. In `hardened` mode, Curdle rotates strings across **3 distinct randomized decoders** per namespace (SplitMix, rotated XOR-add, and nibble-rotated Feistel) and also hides:
  - `priv const` string literals (promoted per namespace to mangled zero-argument functions)
  - triple-quoted block strings (`"""..."""`)
  - raw strings (`r#"..."#`)
  - static text chunks around `${...}` and `$IDENT`, plus strings inside `${...}` expressions
- **Strips metadata:** Removes comments, passes `--strip-blame`, and strips `source_filename` and debug metadata from LLVM IR shards during release builds.
- **Works on packages and workspaces:** Stages a fresh temporary copy of your project (including assets and non-Blood files), builds the release binary, copies it back to your folder, and removes temporary files automatically.
- **Decodes real crashes (`curdle reverse`):** Each build saves a private `curdle-map.json` with a `build_id`, source and IR renames, and a linker address table so `curdle reverse` translates both mangled names and raw `app.exe+0x...` crash offsets back to your original function names.
- **Verifies behavior and reports coverage:** `curdle verify` builds both stock and obfuscated binaries, checks that exit codes and output match, and prints exact flattening coverage, skip reasons, binary size, and leak counts.

## Requirements

- [Blood](https://github.com/anomalyco/blood) `0.0.27` or newer on your `PATH`
- Clang 16+ and LLD (required by `blood build` to link native executables)

## Quick start

Download a prebuilt binary from [GitHub Releases](https://github.com/RefuseOdd/curdle/releases/latest), or build from source:

1. **Clone and build Curdle:**

   ```bash
   git clone https://github.com/RefuseOdd/curdle.git
   cd curdle
   blood check
   blood test
   blood build --release -o curdle
   ```

2. **Create a config file in your Blood project (optional):**

   ```bash
   curdle init
   ```

3. **Build an obfuscated release binary:**

   ```bash
   curdle build
   ```

   For maximum string hiding and a smaller binary:

   ```bash
   curdle build --preset hardened --tiny -o app
   ```

4. **Verify output parity and measure leak reduction:**

   ```bash
   curdle verify --preset hardened -- --help
   ```

   Example output on Curdle itself:

   ```text
   curdle ir: flattened 220/360 user fns (vm=0, skipped: small=84, phi=0, ssa=0, other=56), mba=1804, consts=2575, qstr_globals=520, addr_entries=1204, build_id=b362aaf0e3f9708f, map -> map.json
   curdle verify report:
     exit code:    plain=0  obf=0
     stdout match: true
     stderr match: true
     binary size:  plain=1354752B  obf=2088960B
     ascii strs:   plain=6351  obf=3639
     source paths: plain=2072  obf=1
     rt markers:   plain=6  obf=0
   curdle verify: PASS
   ```

## Before and after

**Original Blood code:**

```blood
namespace app

// Check if the user has a valid Pro license
priv const SECRET_HOST: str = "https://internal-billing.example.com"
priv const API_VER: u64 = 2

priv fn expected_license() -> str {
    "PRO-2026-SECRET-KEY"
}

priv fn api_endpoint(user_id: u64) -> str {
    "$SECRET_HOST/v$API_VER/users/${user_id}"
}

pub fn verify(key: str, user_id: u64) -> str {
    if key == expected_license() {
        api_endpoint(user_id)
    } else {
        "access denied"
    }
}
```

**Obfuscated with `curdle source --preset hardened --rename-pub --seed demo2026`:**

```blood
namespace app

priv fn _cec59b5dc61a2ef22() -> str { _cc43bf512cafc57f8([11,67,153,5,199,8,53,165,239,42,194,242,156,244,185,131,107,179,41,154,158,10,61,79,160,133,222,198,217,218,183,83,246,155,238,81], 2915455603413821647) }
priv const _ce9ecdc5a1b144ef6: u64 = 2

priv fn _ce082cfba08179118() -> str {
    _c065cca0457117d82([171,227,121,0,186,53,249,202,190,9,77,161,109,142,225,95,86,102,104], 7329254214109095709)
}

priv fn _c4455629909af713b(user_id: u64) -> str {
    "${_cec59b5dc61a2ef22()}${_cbe465f5847365ac3([247,168], 744704709030110871)}$_ce9ecdc5a1b144ef6${_cc43bf512cafc57f8([219,16,107,55,203,169,80], 14007114159869834365)}${user_id}"
}

pub fn _c3055132bdee71d82(key: str, user_id: u64) -> str {
    if key == _ce082cfba08179118() {
        _c4455629909af713b(user_id)
    } else {
        _c065cca0457117d82([118,55,57,40,243,157,34,16,126,137,216,36,195], 4753357089290415899)
    }
}
```

*(Curdle also generates the 3 private `.black_box()` stream-cipher decoders `_cc43bf...`, `_c065cc...`, and `_cbe465...` per namespace, and during `curdle build --preset hardened` applies LLVM IR control-flow flattening, `match`-arm string hiding, 32/64-bit MBA, and comparison/`switch` constant hiding before linking.)*

## Commands

| Command | What it does |
| --- | --- |
| `curdle init` | Creates a starter `curdle.toml` file |
| `curdle build [ENTRY] [-o OUT]` | Obfuscates and builds a Blood package or workspace |
| `curdle verify [ENTRY] [-- ARGS...]` | Compares stock and obfuscated builds and prints a leak report |
| `curdle explain [ENTRY] [--vm FN] [--protect FN] [--ir FILE.ll] [--json]` | Reports per-function VM eligibility, unsupported-instruction reasons (on pre-obfuscation source IR), and CFF skip coverage |
| `curdle inspect <BINARY>` | Scans a binary for leaked `.blood` paths, runtime markers, and panic hints |
| `curdle reverse <CRASH_LOG>` | Decodes obfuscated names and `+0x...` crash offsets using your map |
| `curdle source <IN> -o <OUT>` | Obfuscates a single `.blood` file |
| `curdle package <SRC> -o <OUT>` | Stages an obfuscated copy of a whole package or workspace |
| `curdle ir <IN.ll> -o <OUT.ll>` | Obfuscates a text LLVM IR (`.ll`) file directly |

### Common flags

| Flag | Used with | What it does |
| --- | --- | --- |
| `--preset noop\|standard\|hardened` | `build`, `verify`, `source`, `package`, `ir` | Picks the protection level (default: `standard`) |
| `--rename-pub` | `build`, `verify`, `source`, `package` | Also renames safe public functions and constants |
| `--protect <FN>` | `build`, `verify`, `ir` | Hardens only chosen functions or `namespace.` prefixes (CFF + MBA + constant hiding) on `standard` builds without full-binary bloat (repeatable) |
| `--vm <FN>` | `build`, `verify`, `ir` | Runs chosen functions (integers, `f32`/`f64`, `str`/slices/`Option`/2–4 field aggregates, `ptr`, `phi`, direct helper calls) inside the bytecode VM (repeatable) |
| `--vm-isa auto\|reg\|stack` | `build`, `verify`, `ir` | Chooses the VM ISA: `auto` mixes both Register and Stack+Accumulator VMs across functions and shards, `reg` forces 4-word Register VM, `stack` forces 3-word Stack+Accumulator VM |
| `--anti-debug` | `build`, `verify`, `ir` | Enables opt-in cross-OS debugger detection (traps on `standard`, silently poisons RTK on `hardened`/`--protect`/`--vm`; macOS uses `PT_DENY_ATTACH`) |
| `--tiny` | `build`, `verify` | Optimizes for a smaller binary (`--opt z`) |
| `--seed <HEX>` / `--seeds <N>` | `build`, `verify`, `source`, `package`, `ir` | Uses a fixed seed or tests `N` random seeds (`verify`) |
| `--case <ARGS>` / `--timeout <SECS>` / `--strict-stderr` / `--json` | `verify` | Runs multiple argument cases, sets per-case timeout, enforces raw stderr comparison (fails on traps that print backtraces), or outputs JSON with failing seeds/cases |
| `--min-len <N>` | `inspect` | Sets the minimum string length to count (default: `5`) |
| `--deny <STR>` / `--fail-on-leak` / `--max-paths <N>` / `--max-markers <N>` / `--json` | `inspect` | Fails CI (exit `1`) on leaked secrets, `.blood` paths, or runtime markers, or outputs JSON |
| `--map <PATH>` / `--build-id <ID>` | `reverse` | Picks the map file and checks that it matches the binary |

### Crash decoding example

<p align="center">
  <img src="assets/demo-reverse.png" alt="Curdle reverse decoding a hardened crash log" width="800">
</p>

## Configuration (`curdle.toml`)

```toml
preset = "standard"

[passes]
strip_blame = true
rename_symbols = true
rename_pub = false
encrypt_strings = true

[symbols]
exclude = [
  "main",
  "__blood_",
  "std.crypto.",
  "crypto.",
  "tls.",
  "pkg.tls.",
]
protect = []
vm_functions = []
vm_isa = "auto"
```

- Omit `seed` to generate a fresh random seed on every build.
- Set `seed = "..."` (or pass `--seed`) for reproducible CI builds.
- Curdle rejects unknown keys, sections, flags, and presets.

## Security limits

Obfuscation raises the cost of reverse engineering, but it cannot protect secrets shipped inside a client binary.

- String hiding removes readable text from `strings` and hex editors, but the decoders ship in the binary and decoded strings exist in memory at runtime.
- Interpolated block strings (`"""..."""` containing `$` or `${...}`) and string literals that share an `if`/`match` branch with a borrowed index/slice view (e.g. `if args.len() > 0 { args[0] } else { "fallback" }`) stay unencrypted so ownership checks pass; Curdle prints a warning count for skipped strings (use `.clone()` on the borrowed branch if you want the fallback literal encrypted).
- `pub const` string hiding under `--rename-pub` applies to same-namespace constants without name clashes; cross-namespace `ns.CONST` references, field-name collisions, and constants used inside other constants stay readable.
- Linker address maps for `curdle reverse` are generated on Windows and Linux (skipped on macOS; Linux non-PIE builds may need base-offset adjustment).
- Part of the `ascii strs` drop in `curdle verify` comes from `--strip-blame` removing panic metadata in addition to string hiding.
- Tight loops in flattened/MBA functions can run ~20–75× slower (budgeted up to 85×/290ms) due to direct-threaded indirect-branch CFF, non-linear permutation-polynomial MBA, and full-width 64-bit nonlinear S-box & ISW Boolean-masked white-box evaluation; use `preset = "standard"` with `--protect` for sensitive functions or add hot function names to `exclude` in `curdle.toml` to keep them fast. Checked `+`/`-` obfuscation rewrites the result value with MBA while keeping LLVM's overflow check so traps remain exact.
- Virtualized functions (`vm_functions` / `--vm`, using either a bare name like `check_key` or a qualified `namespace.fn` name) support scalar integer (`i1`–`i64`), floating-point (`f32`/`f64`), and flat 2–4 field scalar aggregate (`str`, slices, `Option`, tuples, and small structs) parameters, locals, `phi`/`select`, direct calls, and returns, `ptr` loads and stores (preserving Blood's bounds traps on `str` accesses), local variables, loops, branches, `match`/`switch`, and `i8`/`i16`/`i32`/`i64` checked overflow traps (in multi-shard Blood builds, cross-shard `available_externally` copies of a `--vm` target are lowered to external `declare` stubs so calls always dispatch to the virtualized defining shard without leaking an inlineable plaintext body; nested or 5+-field aggregates, `sret` returns, `comdat` functions, standalone `available_externally` functions, and varargs are rejected loudly). Bytecode decryption chains a polymorphic per-function rolling key across jumps and encrypted branch deltas, verifies 100% of VM bytecode and branch deltas via volatile startup, lazy Bank-2, VM entry, pre-call (before direct helper calls), periodic 64-stride, per-jump/branch dynamic-index, and pre-exit sweeps, and (in `curdle build` binaries) verifies native `.text` machine code in `curdle_x`/`__curdle_x`/`.curdx` (covering VM interpreters, checksum/anti-debug helpers, VM handler-table and RTK initializers, and indirect-call getters, sealed post-link with 3 independent forward/reverse/stride-16 digests for ELF64, Mach-O64, and PE32+) via all three structurally distinct salted volatile verifiers at startup (`v0` + `v1` + `v2`), lazy Bank-2 init (`v1` + `v2`), VM entry (deriving the handler-table decryption key and rolling key directly from the salted verifier output and live anti-debug check when enabled so trivial zero/constant stubs or post-startup debugger attaches break dispatch), pre-call, and pre-exit (failing closed via abnormal termination—`@llvm.trap()` or fault—on any 1-bit static or mid-run bytecode, delta, or native-code patch; rodata/cross-table/native-code RTK poisoning can crash, produce wrong results, or hang), masks in-flight operand slots with RTK keys, fuses hot pairs into MBA superoperators, dispatches handlers directly via per-site threaded `indirectbr` through a startup-encrypted handler address table decrypted per dispatch (with no central dispatch loop), and diversifies hot handlers across multiple MBA implementations. Because the interpreter and key recovery logic still ship inside the binary, the VM raises reverse-engineering cost but cannot protect embedded secrets. Virtualized functions run significantly slower than native code (and in `curdle build` binaries, each VM entry, exit, and direct helper call verifies the sealed `curdle_x` section), so use them only on small, sensitive helper functions—never on tight loops, hot-call paths, or crypto.
- Never embed API keys, passwords, or private server secrets in a client executable.

## License

MIT — see [LICENSE](./LICENSE).
