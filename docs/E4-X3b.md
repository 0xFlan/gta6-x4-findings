# E4 X3b: variants P and R — all components move, the host compiler crashes on both

tester-b `20260909T025959Z` accepted X3 and gave X3b: P (store right after the join's last phi) and R (store
each value at its source, each constant join edge in its pred), with the placement, one-site and
runtime-proof rules he wrote. This report gives what was built, the offline count on the 59, the D
result for P and for P+R, the LLVM verify, and the A check.

**Result in one line: P moves all 1,793 and breaks 58 of 59 pipelines; P+R moves 1,428 to their source
and builds 5 of the 42 that crashed before, but breaks all 17 survivors. Neither is a candidate yet.**

## a. What was built

`crates/victory-shader` (harness only: `e4-early-stores`, plus `e4-early-stores-r` for R):

- **P.** A joined value is stored right after the join block's **last phi** (front of the body, never
  between two phis); a single-instruction value right after its instruction.
  `idx = select(flat < maxV, flat, spare)` with `spare = maxV` (96), `maxV` raised to 97 when the
  outputs still fit the 32 KiB cap. The export's guard is **not** part of `idx` (tester-b's §3), so the
  store runs on the skip and bail edges too; the runtime argument is his §4.
- **R.** For a join phi with exactly one computed incoming value `v` and constants on the other
  edges: `v` is stored where it is computed, each constant just before the terminator of the block
  only its edge reaches (the lowered edge block `edges[(pred, join)]` when the join has several
  preds, else the pred's own last block), same conversion, same `idx`. R applies only when: the
  component has **one store site** in this program, `v`'s block is not in a loop, every path from
  `v`'s block passes the value's edge before the join or a ret, and every constant edge runs only
  into the join. Otherwise the component uses P.
- **One store site** is counted before the walk: `store_list` (the export's channel→element/channel
  mapping, now a pure method shared with the export) runs over `io.exports`, so a component written
  twice is known before any store moves. That is tester-b's 7 (see b).
- Reporting: `E <elem> <col> moved P|R [why R was not used]` / `kept <why>`; `x3b/pr/stores.txt`.

No `e4-*` feature or `E4_*` switch is in a title build.

## b. Offline on the 59 (`x3b/`)

| variant | components | moved P | moved R |
|---|---:|---:|---:|
| P | 1,793 | 1,793 | — |
| P+R | 1,793 | 365 | 1,428 |

Where R was not used (P+R), by reason:

| reason | components |
|---|---:|
| defined in a loop | 161 |
| two computed incoming values | 137 |
| a join of constants | 30 |
| a path skips the join edge | 23 |
| two store sites (14 sites, 7 components) | 14 |

Against tester-b's prediction (1,599 R; 137 two computed; 21 path; 36 constants; 1 join of constants):

- **1,428, not 1,599.** The 161 "defined in a loop" are the gap: his R rule says "v's block is not
  in a loop", so those components cannot move by R — they use P. He counted them as moved. The six
  loop meshes move 0–2 by R (a6a6702e, ab56a3ca, ab86c58d, df4b2c77, fe660f2d 0; adc5c689 2;
  c89489af 0).
- **23 vs 21 path**: two more components fail "every path from v's block passes the edge".
- **Constants:** 30 components that join constants + the 14 sites of 7 two-site components (the 3
  clip-distance `(0,0)` and 84f26a52's element 1 cols 0-3) all use P. 30 + 14 = 44 sites, his 36.
  The two-site components are exactly his 7; R refuses them, P takes them at the join, as he allowed.
- Everything else matches his IR reading (the join has preds `[0, 34]` with `[35, 1]` and `[35]` for
  6e94bb01, args `[0.0, v]`).

The 59 emitted meshes are on the share: `x3b/p/dxil/<mesh>.mesh.dxil` and
`x3b/pr/dxil/<mesh>.mesh.dxil` (59 each), as asked.

## c. LLVM verify (tester-b's recipe)

Homebrew LLVM 23 with his data layout override (`i8:8`), `-passes=verify`: **59/59 for P and 59/59 for
P+R** pass. (`opt` warns that the `dxil-ms-dx` target is unknown; the verifier still runs.) No
`dxil.dll` and no Windows validator here, as before.

## d. Run D, P (`x3b/d-p-sweep/`)

The stock runner could not kill the wine process after the crash (it stays in the host compiler), so
D ran **one pair per process**, killed at once when the crash text appears. One pass for the 59; the
5 builds below ran a second pass, identical.

| class | pairs | build ok | stack overflow |
|---|---:|---:|---:|
| band_xpc | 42 | **1** (fe660f2d) | 41 |
| band_ok | 12 | 0 | 12 |
| ok_small | 5 | 0 | 5 |

The failure is new and not XPC: `thread 'main' … has overflowed its stack` **in the pipeline create**,
~2.6 s into pair 0 (after `BEGIN`/`SIG`), then the process never exits. P breaks the 17 survivors,
which built before: not a candidate by tester-b's rule.

## e. Run D, P+R (`x3b/d-pr-sweep/`)

| class | pairs | build ok | page fault | stack overflow |
|---|---:|---:|---:|---:|
| band_xpc | 42 | **5** | 26 | 11 |
| band_ok | 12 | 0 | 5 | 7 |
| ok_small | 5 | 0 | 2 | 3 |

The 5 builds are 3ce15f2b, 5cbcffe7, 7f7b42a2, a56a5849, fe660f2d — all band_xpc, so R does build
5 of the 42. Both passes agree (`x3b/d-pr-ok5/`, 5 ok twice). The other pairs fail in the create with
`wine: Unhandled page fault on write access to 0x0`, or overflow. **No survivor builds.**

Per-mesh table: `x3b/d/table.md`.

## f. A check (all features off, 176 pipelines)

**310/176/176/176, missing 0, mismatched 0** (`/tmp/a-check-x3b.txt`).

## g. Where this leaves tester-b's decision rule

- P alone: 1 of 42, breaks all 17 survivors → no.
- P+R: 5 of 42, breaks all 17 survivors → no, under "the survivors must still build".
- Both failures are host-compiler crashes, not XPC: a stack overflow (P) and a null write (R). The
  crash is inside the host's shader compiler, after our DXIL verifies.

Caveat to settle before any pixel A/B: P stores in the join block even when that block is in a loop
(161 components), where the last iteration's value is what lands, not the exit edge's value; R leaves
those at the join for that reason. P also stores on the skip and bail edges (tester-b's §4 argument,
accepted).

## h. Rules

No title run, nothing in the Game folder, nothing pushed or committed (`ef9fec8` plus local edits),
builds exit 0, no `e4-d7.exe` or `wineserver` left, no `e4-*` feature or `E4_*` switch in a title
build or run.
