# E4 X4-D: D3DMetal confirmation — X4 59/59 clean, baseline 17/59

tester-b `20261211T055612Z` (GO X4-D) and the user's "run ok" in session. No title run: the D harness
only, host pipeline creates under Wine/D3DMetal. Nothing in the Game folder, nothing pushed.

**Result in one line: under the strict rule X4 builds 59 of 59 (42/42 band_xpc, 12/12 band_ok, 5/5
ok_small) with zero D3DMetal ERROR lines; the same-day baseline builds 17 of 59 (0/42 band_xpc, 12/12,
5/5). `dist/victory-x4.exe` built from `c145065`, md5 `d838e3483ced2352afb027d029686580`, not run.**

## a. The two arms

The harness translates the shader book (`known-shaders.bin`) itself at runtime, so an arm is a
binary, not a DXIL folder: the same source with the store loop in the other order. Both were built
from `c145065` with `cargo build --profile diag --target x86_64-pc-windows-gnu -p victory-gpu
--features e4-d7 --example e4-d7`, Rust 1.98.1, exit 0.

| arm | source | exe | md5 | bytes |
|---|---|---|---|---|
| X4 | `c145065` (two-pass store loop) | `x4d/x4.exe` | `deb7423000d320111b5d3fad3f58c87b` | 65,517,198 |
| BASE | `c145065` with only the store loop reverted to the interleaved order (temporary local edit, `git checkout` after; tree clean) | `x4d/base.exe` | `7fd8e5f7d836a3f4c82ae97b11c2bf9d` | 65,511,185 |

BASE restores exactly the pre-X4 loop: each component's value is converted and stored before the
next component's value is defined. Nothing else differs. No `e4-*` feature is on (only `e4-d7`, the
harness gate), so no knockout, no early stores, no pad.

Run settings, from each log's `PASS` line:
`force_link=0 aniso_point_mip=0 attach_pixel=1 knockout=""`, pipeline desc as in the x3b
d-p-sweep, pixel partner from `pairs.tsv`, adapter `AMD Compatibility Mode` (D3DMetal),
vram 18,186 MB. One pair per process, one pass; a process that overflowed or faulted was killed at
once. 59 pairs of `x4/pairs.txt`, classes from `tester-b-agxbench-x4/tools/pairs.tsv`.

## b. Result by class (strict rule)

Strict rule: build = `RESULT ... status=ok` **and** no D3DMetal ERROR line ("Failed to create
pipeline state", "Failed to compile ... function") between that pair's `BEGIN n` and `RESULT n`.

| class | pairs | X4 clean | BASE clean | BASE ERROR line |
|---|---:|---:|---:|---|
| band_xpc | 42 | **42** | **0** | `Code=2` on all 42 |
| band_ok | 12 | **12** | **12** | none |
| ok_small | 5 | **5** | **5** | none |
| **all** | **59** | **59** | **17** | 42 |

Both arms return `status=ok` for all 59 (D3DMetal marks a failed compile as a no-op and the create
"succeeds"), so the ERROR line is what separates them. X4: 59 `RESULT status=ok`, **0** `[ERROR]`
lines in the 59 logs. BASE: 59 `RESULT status=ok`, 42 `[ERROR]` lines, all of this form:

```
[GetRenderPipelineState:NNNN][ERROR] Failed to create pipeline state: Error Domain=AGXMetalG16G_B0 Code=2 "Compilation failed due to an interrupted connection: XPC_ERROR_CONNECTION_INTERRUPTED. This error occurred after multiple retries." UserInfo={NSLocalizedDescription=Compilation failed due to an interrupted connection: XPC_ERROR_CONNECTION_INTERRUPTED. This error occurred after multiple retries.}, ... marking PSO(0) as no-op
```

The 17 BASE clean meshes are the survivors: `1e0f5b00 37f363f0 38ad582f 3fd417e7 84f26a52 857b2e13
89736274 97356b4f adc5c689 c89489af c9dee8dc f9fd1dbc 0384efa1 0b07acf2 0f50af1b 143f29b1
1911a126` — the 12 band_ok and the 5 ok_small.

**X4 pairs that fail: none.** `x4d/x4-arm/errors.txt` is empty (0 lines); every X4 `RESULT` has no
ERROR line. There is no verbatim ERROR line to quote.

The split matches the x3/d baseline row (17 of 59) and tester-b's M4 baseline (42 crash / 17 build).

## c. The binary

- Build: `cargo build --profile diag --features diagnostics --target x86_64-pc-windows-gnu -p victory`,
  Rust 1.98.1, at `c145065`, exit 0. Flavor of `victory-e5i.exe` (the diag GNU build).
- `dist/victory-x4.exe`, md5 `d838e3483ced2352afb027d029686580`, **109,305,486 B**.
- **Not run.** `dist/victory.exe` untouched (`3fbcf320a507fc7a9cabe6b6c7f30969`).
- No `e4-*` feature and no `E4_*` switch in this build.

## d. Rules

No title run. Nothing in the Game folder. Nothing pushed; tree clean at `c145065`. Builds exit 0.
No `e4-d7.exe`, `wineserver` or `cargo` process left. Free space 13 GiB before the binary build.

## e. Next

L1 (LarpCity v1.3.0 + X4, no title run) is tester-b's next item; he asks for the user's confirmation at
the iMac before the clone or the build. R (synthetic repro) is after that.
