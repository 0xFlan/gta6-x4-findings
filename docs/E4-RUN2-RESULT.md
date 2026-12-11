# E4, repeat run (2026-12-08 17:24:50 PST) — result

Same driver, same env, same runner as the first E4 run. The only change is the
date. Run dir: `logs/e4-20261208-172450`. Runner md5 `a5bf834e6712b983b5785f33a58412c8`.
Env from `env.txt`: `VICTORY_PSO_SERIAL=1` present, no `VICTORY_PSO_RETRY`, no
`VICTORY_STDERR_TAP`.

**Who asked:** the user, in the agent session, at the iMac. tester-b gave no GO for
this run; recorded here on 2026-12-09 at his request. The SIGTRAP after
`rosetta error: unsupported privilege level: 0` came during our own stall
thread dump.

The title did not reach the end of the hold. It wedged at +189 s, then exited
by itself at +215 s with `runner-exit=133` (SIGTRAP, after
`rosetta error: unsupported privilege level: 0`). The driver stopped the tree
and collected the evidence.

## a. Frames and the wall

| | run 2 | run 1 | E2 | E3 |
|---|---|---|---|---|
| highest frame | 3649 | 3420 | 3643 | 3378 |
| pacing windows | 36 | — | — | — |
| last pacing p50 | 49.7 ms | 36.3 ms | 36.8 ms | — |
| last pacing p99 | 311.1 ms | 87.1 ms | 326.1 ms | — |
| first idle >= 30 s | 01:28:53Z (+189 s) | 02:49:14Z | — | — |
| max idle_ms | 62726 | 164310 | — | — |

Run 2 passes E2's frame count by 6 frames and E3's by 271. It does not pass the
wall: the picture stopped at +189 s and the process died 26 s later.

## b. Creates and no-ops

- creates begun: 1115 (graphics 236, compute 712, stream 167)
- creates ended: 1109; ordinals 1110–1115 never returned
- create time: p50 0.8 ms, p90 5.6 ms, p99 2601.6 ms, max 5416.7 ms
- sub-ms creates: 669
- no-ops: 71 (run 1: 88, E2: 90, E3: 146)
- driver-compile-failure warns: 76
- 36 of the 71 no-ops are sub-ms; the no-op ordinals run 557..1029

## c. Sub-ms marked creates

36 no-ops finished under 1 ms. Their times run 70 us to 524 ms (p50 984 us).
The first is ordinal 557, not 508 as in run 1.

## d. Window around the stall

The first idle >= 30 s is at 01:28:53Z. In the 20 s before it the log shows one
no-op (ordinal 1029 at 01:28:24) and a run of compute creates at 01:28:05–07
(ordinals 983–994). Nothing in the 10 s directly before the stall.

## e. Flicker

Two present resources alternate, `0x2ab1930` and `0x3020690`, both
`(28, 3840, 2160)`. `twin=0` on all 600 traced frames. The flicker is
base+base, not base+twin, the same as run 1.

## f. Memory

- RSS peak: 7.0 GB (run 1: 10.0 GB, E2: 7.0 GB)
- free_avail min: 1667 MB (run 1: 1455 MB, E2: 1888 MB)
- swap at end: 939.94 MB used

## Crashes

28 `MTLCompilerService` crash reports, all between 17:26:32 and 17:28:53 local
(01:26:32–01:28:53Z). Run 1 produced 8. All 28 are in this folder.

## g. The user's own words about the screen

Quoted verbatim, given while watching this run:

> First account picker screen flickers between it and black/light black, then
> the intro movie of the rockstar logo flickers between the first gram and a
> account picker page, then it flickers between the loading screen art and the
> first frame of the intro and eventually a black screen also flickers in.
> Occionally it will stop flickering for a second on a black screen or a frame
> of the loading art or a frame of the intro movie then go back to flickering
> and eventually it just freezes

## What run 2 adds

- The freeze is repeatable at about the same point (+189 s here, +206 s in
  run 1), and the flicker is the same two-image alternation.
- This time the title did not stay wedged: it died with SIGTRAP 26 s after the
  freeze, after the thread dump hit the Rosetta error.
- Serial creates did not remove the no-ops (71) or the compiler crashes (28,
  up from 8).
