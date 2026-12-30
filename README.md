# Curdle

Curdle is a release obfuscator for the [Blood](https://github.com/anomalyco/blood) programming language.

It hides private names, strings, and source paths in your release binaries without changing your original `.blood` files.

## What Curdle does

- **Renames private symbols:** Replaces `priv fn` and `priv const` names with random-looking `_c...` hashes. Public APIs, `main`, struct fields, methods, and crypto/TLS modules stay intact.
- **Hides strings:** Converts string literals into byte arrays decoded at runtime by a build-specific stream cipher. In `hardened` mode, Curdle also hides raw strings (`r#"..."#`), static text around `${...}` and `$IDENT`, and strings inside `${...}` expressions.
- **Strips metadata:** Removes code comments, passes `--strip-blame`, and strips `source_filename` and debug lines from LLVM IR shards during release builds.
- **Works on packages and workspaces:** Stages a temporary copy of your project (including assets and non-Blood files), builds the release binary, copies it back to your folder, and deletes the temporary files.
- **Verifies behavior:** `curdle verify` builds both stock and obfuscated binaries, checks that their output and exit codes match, and reports binary size and leak reduction.

## Requirements

- [Blood](https://github.com/anomalyco/blood) `0.0.26` or newer on your `PATH`
- Clang 16+ and LLD (required by `blood build` to link native executables)

## Quick start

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

   For stronger string hiding and a smaller binary:

   ```bash
   curdle build --preset hardened --tiny -o app
   ```

4. **Check that behavior still matches a stock build:**

   ```bash
   curdle verify --preset hardened -- --help
   ```

## Before and after

**Original Blood code:**

```blood
namespace app

// Check if the user has a valid Pro license
priv const API_VER: u64 = 2

priv fn expected_license() -> str {
    "PRO-2026-SECRET-KEY"
}

priv fn api_endpoint(user_id: u64) -> str {
    "https://internal-billing.example.com/v$API_VER/users/${user_id}"
}

pub fn verify(key: str, user_id: u64) -> str {
    if key == expected_license() {
        api_endpoint(user_id)
    } else {
        "access denied"
    }
}
```

**Obfuscated with `curdle source --preset hardened --seed demo2026`:**

```blood
namespace app

priv const _ce9ecdc5a1b144ef6: u64 = 2

priv fn _ce082cfba08179118() -> str {
    _cb27817492cb0887e([118,22,92,60,209,88,104,141,103,141,83,79,232,24,84,16,12,153,59], 2915455603413821647)
}

priv fn _c4455629909af713b(user_id: u64) -> str {
    "${_cb27817492cb0887e([177,23,38,20,225,8,220,190,210,4,80,191,237,63,87,216,93,0,87,66,42,210,226,146,160,98,134,166,178,150,130,214,27,23,161,60,28,95], 7329254214109095709)}$_ce9ecdc5a1b144ef6${_cb27817492cb0887e([245,29,75,117,160,203,4], 744704709030110871)}${user_id}"
}

pub fn verify(key: str, user_id: u64) -> str {
    if key == _ce082cfba08179118() {
        _c4455629909af713b(user_id)
    } else {
        _cb27817492cb0887e([223,71,163,39,139,167,36,11,96,29,242,225,163], 14007114159869834365)
    }
}
```

*(Curdle also adds one private decoder function per namespace with the build's key constants embedded inside.)*

## Commands

| Command | What it does |
| --- | --- |
| `curdle init [--force]` | Creates a starter `curdle.toml` file |
| `curdle build [ENTRY] [-o OUT] [--preset noop\|standard\|hardened] [--tiny] [--seed HEX]` | Obfuscates and builds a Blood package or workspace |
| `curdle verify [ENTRY] [--preset standard\|hardened] [-- ARGS...]` | Compares stock and obfuscated builds and prints a leak report |
| `curdle source <IN.blood> -o <OUT.blood>` | Obfuscates a single `.blood` source file |
| `curdle package <SRC_DIR> -o <OUT_DIR>` | Stages an obfuscated copy of a whole package or workspace |
| `curdle ir <IN.ll> -o <OUT.ll>` | Obfuscates a text LLVM IR (`.ll`) file directly |
| `curdle inspect <BINARY>` | Scans a binary for leaked `.blood` paths, runtime markers, and panic hints |
| `curdle reverse <CRASH_LOG> --map curdle-map.json` | Decodes obfuscated symbol names in a crash log |

## Configuration (`curdle.toml`)

```toml
preset = "standard"

[passes]
strip_blame = true
rename_symbols = true
encrypt_strings = true

[symbols]
exclude = [
  "main",
  "__blood_",
  "std.crypto.",
  "pkg.tls.",
]
```

- Omit `seed` to use a fresh random seed on every build.
- Set `seed = "..."` (or pass `--seed`) for reproducible CI builds.
- Curdle rejects unknown keys, sections, flags, and presets.

## Security limits

Obfuscation raises the cost of reverse engineering, but it cannot protect secrets shipped inside a client binary.

- String hiding removes readable text from `strings` and hex editors, but the decoder ships in the binary and strings exist in memory at runtime.
- Never embed API keys, passwords, or private server secrets in a client executable.

## License

MIT — see [LICENSE](./LICENSE).
