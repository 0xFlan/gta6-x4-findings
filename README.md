# GTA VI on Apple Silicon: the X4 shader store-order finding

This repository holds the notes, patches and tools from an attempt to run the Xbox Series build of
GTA VI on an Apple M4 Mac through Wine, VIctory and Apple's D3DMetal. Work stopped on
11 December 2026. The game never presented a world frame.

The repository is private. It holds no game files.

## The finding

Apple's Metal compiler crashes on some mesh shaders with the message "Instruction does not dominate
all uses". The cause is in how the shader translator writes a mesh shader's output stores.

The Metal converter packs the stores of one output element into a single vector store, placed where
the first component's store was. If the translator converts and stores one component at a time, a
later component's conversion is defined after that vector store. The store then reads a value that
is defined below it. The compiler rejects the program.

The fix adds no instructions. The translator computes every component's value first, then writes the
same stores, in the same order, inside the same guard. The emitted program differs only in line
order: the same instructions, the same register numbers, the same store order.

Commit: `c145065` in the VIctory patch, and the first commit in the LarpCity patch.

## Evidence

Test set: 59 mesh and pixel pairs taken from one title run. `docs/pairs.txt` lists them by hash.

| test | baseline | with X4 |
|---|---|---|
| D3DMetal pipeline create on the M4 (strict: status ok and no error line) | 17 of 59 | 59 of 59 |
| Metal compiler, M4 offline | 17 of 59 | 59 of 59 |
| Metal compiler, M2 offline and online | 54 of 59 | 59 of 59 |
| LLVM verifier on the emitted DXIL | 53 of 59 invalid | 59 of 59 valid |
| LarpCity (a VIctory fork), M4 offline | 44 of 59 crash | 59 of 59 |
| LarpCity, M2 online | 23 of 59 crash | 59 of 59 |

The failure was attributed to a single rule violation: an element's first component store sits
before a later component's definition. The baseline has 1,210 such sites in 59 of 59 mesh shaders.
X4 has none, in any shader.

The two store orders were also compared as IR. Of 118 emitted shaders, 95 differ byte for byte (59
mesh, 36 pixel), and every pair has the same set of lines after sorting. No instruction was added.

## What is still open

These items were open when the work stopped. None of them has a fix in this repository.

1. Nineteen pipeline failures in the last recorded run are not XPC: 15 mesh-function, 3 fragment,
   1 vertex. They are separate Metal compiler or pipeline-state failures.
2. The run stops at frame 3420 inside D3DMetal, in `EncodeDispatchMesh`, on a NULL call. A build
   with X4 was made but never run, so it is not known whether X4 clears this stop.
3. Flicker: a texture picked by index changes after its upload. LarpCity's fed heap and per-frame
   view sweep are the lead, not a fix.
4. Speed: one thread prepares and submits every frame, at 18.6 ms and 244 MB per frame on the M4.
5. Runtime-compiled compute does nothing on this stack. D3DMetal runs DXIL; Wine's compiler emits
   DXBC, which D3DMetal accepts and never runs.

## Contents

- `docs/` the reports, in the order the work was done, plus the lab notebook and the 59 pair
  hashes.
- `patches/0001-victory-x4.patch` the VIctory change: the export store loop, the D3DMetal test
  harness, and the diagnostic examples. Apply with `git am`.
- `patches/0002-larpcity-x4.patch` the LarpCity change: the same store loop with a
  `LARP_STORE_ORDER=old` switch, a `LARP_SKIP_REPLACE_BUILD` switch for builds without dxc, and a
  `LARP_TRANSLATE_SAVE` switch that writes the emitted DXIL from the offline batch.
- `tools/` the scripts used for the D3DMetal sweep, the offline check and the translation runs.

## Rebuild

The original machine was an M4 iMac, macOS 27, with Rust 1.98.1.

VIctory, D3DMetal test harness:

    cargo build --profile diag --target x86_64-pc-windows-gnu -p victory-gpu \
        --features e4-d7 --example e4-d7
    python3 tools/e4-d7-run.py --pairs docs/pairs.txt --out <dir>

LarpCity, Windows build without dxc:

    LARP_SKIP_REPLACE_BUILD=1 cargo xwin build --release \
        --target x86_64-pc-windows-msvc -p larp

LarpCity, offline translation of the 59 pairs, one run per store order:

    LARP_SHADER_REPLACE=0 LARP_TRANSLATE_SAVE=<out> <larp.exe> translate <containers>
    LARP_STORE_ORDER=old LARP_SHADER_REPLACE=0 LARP_TRANSLATE_SAVE=<out> <larp.exe> translate <containers>

The DXIL checks use LLVM 23:

    llvm-dis <bitcode>
    opt --data-layout="e-m:e-p:32:32-i1:32-i8:8-i16:16-i32:32-i64:64-f16:16-f32:32-f64:64-n8:16:32:64" \
        -passes=verify -disable-output <bitcode>

`tools/bitcode-patch.py` rewrites the data layout of a DXIL container so `llvm-dis` accepts it.

## What is not here

Game files, shader containers, emitted DXIL, run logs and captures. They are game data and do not
belong in a repository. The scripts expect a `known-shaders.bin` from the title's own cache and a
pair list; both must come from the user's own copy of the game.

## Credits

VIctory by Marvisak, LarpCity by larpcity, and the D3DMetal and Wine work they build on. The Metal
compiler bench on the second machine was run by a second tester.

## License

The patches are GPL-3.0-or-later, as the two upstream projects. `LICENSE` is the GPL-3.0 text. The
reports may be reused with credit.
