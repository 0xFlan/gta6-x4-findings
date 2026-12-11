# Disk inventory (read-only), 2026-12-11 06:59 UTC — df 11 GiB free

tester-b `20261211T065756Z`: L1 accepted; send a disk inventory now, delete nothing; then R; X4-T only
when df >= 12 GiB and the user confirms at the iMac. Nothing here was deleted or moved.

Keep (tester-b): pre-E0, the newest live set, `dist/victory.exe`, `victory-x4.exe`, `larp-x4.exe`, both
source trees. `~/Downloads` (228 GB) was not scanned or touched.

## gta6-mac-tl (25 GB)

| path | size | what it is | can it be re-made |
|---|---:|---|---|
| `cache` | 2.8 GB | the live pipeline cache (current set, pre-E0 restored) | by a run; slow (hold-length) |
| `cache.live` | 2.8 GB | parked live set kept from the E runs | by a run |
| `cache.e1` | 2.8 GB | parked post-E1 set | only by re-running E1 |
| `cache.e1b` | 2.8 GB | parked post-E1b set | only by re-running E1b |
| `cache.e2` | 2.7 GB | parked post-E2 set | only by re-running E2 |
| `cache.e3` | 2.8 GB | parked post-E3 set | only by re-running E3 |
| `cache-cold` | 118 MB | cold-cache experiment | by a cold run |
| `cache-knobs` | 216 MB | knobs experiment | by that run |
| `data`, `data.e1`, `.e1b`, `.e2`, `.e3`, `.live` | 3.1 MB each | saves/config snapshots | by a run |
| `logs` | 5.7 GB | run logs, samples, crash reports | only by re-running |
| `captures` | 399 MB | screenshots/frames | only by re-running |
| `dist` | 2.1 GB | 22 exes, ~100 MB each | from source with the toolchains |
| `prefix` | 323 MB | Wine prefix for the D harness | yes (`wineboot`), cheap |
| `cache/pipelines` | 238 MB | book + pipeline lists | from a run/capture |

## Snapshots and Metal compiler caches

| path | size | what it is | can it be re-made |
|---|---:|---|---|
| `~/dev/cache-snapshots/pre-E0` | 2.9 GB | pre-E0 cache+data+metal (KEEP) | only from the title |
| `~/dev/cache-snapshots/post-E0` | 2.9 GB | post-E0 snapshot | clone of a live set after one run |
| `$TMPDIR/C/com.apple.metal.e1/.e1b/.e2/.e3/.live` | 168 MB each | Apple shader-compiler caches per run | by recompiling those shaders |
| `$TMPDIR/C/com.apple.metal` | 168 MB | current compiler cache | by recompiling |
| `$TMPDIR/C/com.apple.metal.bak-dd2` | 123 MB | old cache backup | yes |

## Build trees

| path | size | what it is | can it be re-made |
|---|---:|---|---|
| `~/dev/VIctory-upstream/target` | 10 GB | cargo artifacts, all profiles | yes, by building |
| — `x86_64-pc-windows-gnu` | 7.1 GB | gnu diag/release/test artifacts (incl. e4 harness) | yes (`cargo build`, ~2 min per exe) |
| — `debug` | 1.8 GB | host debug/test artifacts | yes (`cargo test`, minutes) |
| — `diag` | 615 MB | host diag profile | yes |
| — `release` | 323 MB | host release | yes |
| — `aarch64-apple-darwin` | 288 MB | host build | yes |
| — `x86_64-pc-windows-msvc` | 44 MB | msvc attempt | yes |
| `~/dev/larpcity/target` | 763 MB | LarpCity msvc release artifacts | yes (`cargo xwin build`, ~4 min) |
| `~/Library/Caches/cargo-xwin` | 1.1 GB | Microsoft SDK/CRT for cargo-xwin | yes, re-downloaded |

## The share's E4 builds and evidence

| path | size | what it is | can it be re-made |
|---|---:|---|---|
| `e4/x4d` | 126 MB | two harness exes (x4.exe 65.5 MB, base.exe 65.5 MB) | yes, 20 s each from `c145065` |
| `e4/run1` | 240 MB | E4 offline run output | from the book + pairs |
| `e4/sample-*.txt`, `run.log` | ~140 MB | E4 run samples | only by re-running |
| `e4/offline` | 11 MB | baseline DXIL | from the book |

## Other projects (not part of E4)

`~/dev/victory-native` 1.3 GB · `~/dev/dxmt-lab` 656 MB · `~/dev/vt-53b1ee1` 9.5 MB (worktree).

## If the user wants space (nothing done)

- `cache.e1`, `.e1b`, `.e2`, `.e3` = 11.2 GB, but each is the only record of its run's translated
  shaders; a re-run is the only way back.
- `cache-snapshots/post-E0` 2.9 GB, Metal parked sets ~0.8 GB, `cargo-xwin` 1.1 GB, `x4d` exes
  126 MB, old `dist/victory-e*.exe` ~1.6 GB.
- To reach 12 GiB, about 1 GB is enough: `x4d` (126 MB, 20 s to re-make) plus a few old exes, or the
  `debug` target (1.8 GB, re-made by `cargo test`).

df at this scan: 11 GiB free of 460 GiB.
