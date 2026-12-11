# MASTER — GTA VI Xbox build on this Mac

**This file is the single source of truth.** State, plan, evidence and prompts live here. `README.md` is the technical companion (stack, crash, build, input, ruled-out table). If they disagree, this file wins on *status*; README wins on *how the harness works*.

Last updated: 2026-11-30 05:30, after the warm-cache, audio and stall runs; see §30.

## 1. Goal

Run the GTA VI Xbox Series (Scarlett GDK) build on a Mac16,3 (Apple M4, 4P + 6E, 10-core GPU, Metal 4, 24 GiB unified) through Wine + the VIctory fork (D3D12 → D3DMetal): in-world, stable, steady fps. A native-Metal hybrid is the gated ceiling, not the route.

## 2. Status

**Current state (2026-11-30 05:30):** geometry refusals **0**; fragment refusals **3** (`f9b6e2728e0628b0`, `2a0d503ba0532798`, `285bc1521b85c013`); five genuine mesh refusals (`4e63f564bc73325f/4f961b1f5069b810`, `021f72334f3cabe7`, `844f22cb8257a385/0eb0579a045e2602`, `84f26a52a0d16172`, `3a087a87f2a2ad3c`), plus Metal-compiler-service XPC no-ops. Shader cache warm (1,216 from disk, 0 translated). The title reaches the front end/world load and stalls at `force_flights ... completed=20205…20394` on a list waiting for `0xa22`; audio on/off, forced CoreAudio and GPU compute-indirect were tested. No world frame from this build yet. Details: §30.

**Item 2 — the atlas rebuild — was cut back to its proof, and is UNMET.** The pass is out of the title's path: no gate, no copy hook in `list.rs`, no readback or comparison in a run. The 484 `copy_texture` calls are recorded exactly as before (the list is still 489 commands). What remains is `victory tile-grid`, a diagnostic that proves the blocker without a title or a capture (binary md5 `3f64ba59bfaa930ff71d17b34156f54f`, exit 0), verbatim:

```
tile-grid: the cs_5_1 dispatch wrote 0 of 8192 words through its UAV (8192 still hold 0x5a); cs_6_0: Not implemented. (0x80004001)
tile-grid: 2108304 of 2108304 blocks hold the 0x5a the same buffer wrote through banded copies
```

The first line is the whole blocker: the dispatch runs, its fence is signalled, and not one of the 8,192 words the shader stores to changes; the same bytes reach all 2,108,304 blocks of the 5808×5808 BC1 atlas through banded `CopyTextureRegion`. **D3DMetal executes DXIL; Wine's `d3dcompiler` emits DXBC only** — `cs_6_0` is refused (`0x80004001`, `vkd3d result -5` in the earlier log) and `cs_5_1` is accepted into a PSO that does nothing. So every run-time-compiled compute pass in this tree (`host::send`, `host::place`, `inplace`) is inert here. Item 2 needs a DXIL shader, not more plumbing: a fp16/word scatter that silently writes nothing is worse than the copies it replaces.

**2026-11-30 (zero-run evidence): the binding bug is real but not the cause.** `tilegrid.rs:125` bound its UAV at root index 2 against a one-parameter root signature; with that corrected to 0, a side build (`dist/victory-tilegrid.exe`, md5 `b5b8d5637a4d534e701de479d2724bce`) still prints `wrote 0 of 8192 words … (8192 still hold 0x5a)`. `DYLD_PRINT_LIBRARIES=1` shows `D3DMetal.framework` and `libmetalirconverter.dylib` loaded in that process, so the measurement is on D3DMetal, not on a Vulkan fallback (the only MoltenVK lines come from a different PID). The DXBC-inert conclusion therefore survives a correct binding.

**Rendering is fixed.** The world renders. `logs/play-20261129-115338.log` has marker frames 2455/2459; `frame-2400/2416/2384.png` decode 100 % non-black with structured luma bands. The by-address shadow no longer drops draws (`0 "the draw is dropped"`): it keeps the shadow when the card compare is unavailable and falls back to `uav_buffer`.

**Measured frame:** 76.3 ms = 23.2 ms preparing (18.6 ms copies over 243.8 MB), 1.0 ms GPU, 0.8 ms copy-back.

**The remaining defect is named.** Probe run `play-20261129-131432.log`:

- `fence=26327 place=2/36 commands=489 first_seq=73460 last_seq=73981`
- Body: **3 `clear_rtv` + `dispatch 0x2a 0x2a 0x1` + 484 `copy_texture` + `dispatch 0x1f 0x11 0x1`**; the copies form a 22×22 grid at 0x108 (264 px) pitch.
- **~22,000 commands old** (live ring at seq 96248): a level-load upload, not a per-frame burst.
- Neighbours unconfirmed too: `fence=26320` (1 cmd, `clear_dsv`, mesh), `fence=26323` (12 dispatches). `flights=3 first_fence=26323 completed=26319`.
- **No host wait is outstanding:** `ASKED` empty; the only polled fence `0x948cb0` is already at `wanted=6597 completed=6597`; no lane wait was forced; `force_flights` never fired. All title threads parked in system RIPs, one polling. The title waits on that submission.
- **Copy identity (run `play-20261129-132832.log`, `VICTORY_COPY_DESC=1`):** 484 copies, 483 at non-zero corners. Destination is a host texture **5808×5808, format 71 (BC1)**, subresource 0; source is a **different** texture, subresource 0, box 66×66 at the origin; `same=false`. Grid 22×22 at 264-px pitch — one source tile replicated into every cell; 17×17 BC1 blocks (2312 B) per tile, ~1.1 MB total. Texture→texture, so neither the mirror-fill nor the staging branch applies.
- **Ledger, resolved (run `play-20261129-133612.log`):** `completed=25105`, fence ptr `140443747517344`, `sent=22`, `below_completed=15`, oldest 25076, newest 25118. Every list the dump printed is above `completed` (25106, 25109, 25110, 25113) — the filter is consistent. The earlier `fence=25704` beside `completed=26319` was two ticks compared in one grep, not a ledger bug.
- **True wall in that run:** `fence=25106 place=33/47 commands=1 clear_dsv 0x54caec0`, mesh pipeline `021f72334f3cabe7`; behind it `fence=25110` (114 dispatches, 15 compute pipelines), `25109`/`25113` preludes. The card stopped at 25105 and never retired the single-command depth clear. **The 484-copy list is a different submission — not this wall.**

- **Device alive at the stall (run `play-20261129-134222.log`):** `reason=0` (0 = alive, else the removal HRESULT). Device loss is ruled out.
- **The oldest unconfirmed list moves.** Same run: `fence=25142 place=4/28 commands=240`, `indirect_mesh`/`indirect_indexed` heavy, 21 pipelines; the previous run's was the 1-command `clear_dsv`. So the wedge is not one fixed command: it is whatever frame list is oldest when the queue stops.
- **No host wait at all:** that run logged `no frame presented and no fence event outstanding: the title waits on something that is not a fence event of ours idle_ms=10395 held=0` — `ASKED` empty *and* `POLLED` empty. `flights=14 first_fence=25165 completed=25141`: the card is 24 fences behind.
- **484 copies remain** and are not the wall; host textures are `D3D12_HEAP_TYPE_DEFAULT`, so CPU replication needs a readback/upload path that does not exist yet.
- **Two sources of truth for one fence (run `play-20261129-134820.log`):** `force_flights` ran every tick and asked for `first=25375` while `completed` stayed `25363` — the forced value never reached the counter the relay read. `landing_state` was calling `h.fence.GetCompletedValue()` directly instead of `crate::fence::completed_of`. Fixed to read the same value.
- **After the fix (`play-20261129-135233.log`):** `completed` now tracks (`19909`) and `force_flights` returns `the line's first fence is already completed first=19909 completed=19909`; `complete_stuck reached idle_ms=20073 wait_max_ms=8000 reached=true`. The title still does not present. So the host fence is now internally consistent, but its completion is **not** the thing the title waits on; the next probe is the title's own `ID3D12Fence` signal/`GetCompletedValue` pair versus ours, per fence pointer.
- **484 copies remain; the copy list is still 489 commands in this run (`fence=25371`).** No replacement, no atlas comparison.
- **The flight theory is dead (run `play-20261129-135803.log`, binary md5 `5dd1afb7e9c0499599d72369c6a1c269`):** `force_flights: no flight in the line completed=19925` — the relay has *nothing* in flight, the card has finished every submission, and `no frame presented and no fence event outstanding: the title waits on something that is not a fence event of ours idle_ms=91218 held=0`. A CPU `Signal` on the host fence is therefore irrelevant to this stall: the title is parked on an event that is not ours. The next probe must be the title's own waits (event handle, `WaitForSingleObject` target) rather than any fence of the host's.
- **Wall not crossed:** 22 present lines in the run, then 91 s idle. No capture past the wall; `VICTORY_CAPTURE=1` was set but nothing new was presented to capture.
- **Open lead from reading `queue.rs` (not yet logged):** `host.execute(&host_lists)` returns after enqueueing; the relay's flights are what advance the host fence. At the stall `flights=14 first_fence=25165 completed=25141` and `idle_ms=10395`, yet no `force_flights` line ("the card has not confirmed the oldest flight") appears, although `wait_max()` defaults to 8,000 ms and `complete_stuck` should fire at 8 s. Two candidates: `complete_stuck` is not reached on this watchdog path, or `force_flights` returns `None` because `host_fence()` is unavailable. Instrument that decision (which branch, which values) before any further theory.

**Captures now land:** `VICTORY_CAPTURE=captures` (a real folder) writes `captures/frame-1 … frame-2048.png` — 12 files, `frame-512.png` 4,028,014 bytes, `frame-2048.png` 2,068,075 bytes. `capture.rs` now makes the folder itself.

**Binary:** `dist/victory.exe` md5 `3fbcf320a507fc7a9cabe6b6c7f30969`, `diag` + diagnostics, exit 0. Contains `VICTORY_TITLE_WAITS` (the title's waits, events and fences at a stall), the `waits.rs` fix that stopped printing a satisfied poll as a wait, `VICTORY_COPY_DESC`, and `victory tile-grid` cut back to the DXIL proof. Nothing committed or pushed; nothing left running.

## 3. Next step — the frame thread's own wait, and a capture that lands

1. **The stall is a name now: the presenting thread is inside `WaitForSingleObject(0x594, INFINITE)`.** `VICTORY_TITLE_WAITS=1` wraps the title's `WaitForSingleObject`/`Ex`, `WaitForMultipleObjects`/`Ex`, `NtWaitForSingleObject`, `NtWaitForMultipleObjects` and `CreateEvent*`, and marks the thread that last called `Present`. At the stall (`logs/play-20261129-160856.log`, frame 2289):
   `the title's own waits at the stall (VICTORY_TITLE_WAITS) idle_ms=10138 waiting=50 presenter=424 wrapping=1` — and the one wait of the presenting thread is
   `tid=424 call="WaitForSingleObject" handle="0x594" timeout_ms=4294967295 objects=0 waited_ms=10231 presenter=true`.
   `0x594` is **not** one of the events the probe saw created (`CreateEvent*` calls are recorded with their handle, `state` and `sets`; it is not among them), so it predates the hooks or was made by a host DLL — and no thread is recorded setting it. Its stack is `kernelbase.dll+0x73b38 ntdll.dll+0x4eff8 ntdll.dll+0x19e9c kernelbase.dll+0x204d2 ntdll.dll+0xeac4` at `ntdll.dll+0xf5a4` (the syscall stub), i.e. a plain Win32 wait, not a fence.
   Next: identify `0x594`'s creator — record `CreateEvent*` before the first import is bound, and name the handle's owner by instrumenting `NtCreateEvent`/`NtCreateSemaphore` at the ntdll export (address patch), since `kind` via `NtQueryObject` did not work under Wine and was removed.
   Separately, one thread per run parks outside every module at `rip="0x7ff804924aa2"` (Wine's raw-syscall dispatcher page) with `stack="dxgi.dll+0x1e08 kernel32.dll+0x14829 ntdll.dll+0xfa4b"` — a DXGI worker, not the frame thread.
2. **`VICTORY_CAPTURE` takes a folder, not a flag.** Every run so far passed `VICTORY_CAPTURE=1`, which makes the output folder `1`; each capture failed with `frame not saved error=Path not found. (os error 3) path=1\frame-2048.png`. **No capture has ever been written by these runs.** Pass a real folder (`VICTORY_CAPTURE=captures`) before calling a capture gate unmet.
3. **Item 2 stays unmet until a DXIL shader exists** (`victory_shader`'s emitter or a host DXIL compiler). The proof command stays as it is; there is nothing to re-measure.

## 4. Plan

| # | Stage | Status / gate |
|---|---|---|
| S1 | Name the non-retiring command | **Done** — fence 26327, 484 copies |
| S1b | Name the copies (desc, box, same-resource) | **Done** — 5808² BC1 dst, 66×66 box from another texture, 484×; not the wall |
| S1c | Why the oldest list never retires (varies: clear_dsv, indirect mesh) | **Next** — instrument `ExecuteIndirect` args + mesh limits; device stays alive |
| S2 | Copy-grid replacement | **Dropped to a proof.** `victory tile-grid`: a `cs_5_1` dispatch wrote 0 of 8192 words; banded copies reached 2108304 of 2108304 blocks. Blocked on DXIL, not on plumbing; the title's 484 copies are recorded as before |
| S3 | Page residency via `tiles.rs` (64 KiB `UpdateTileMappings`) | Only reserved *textures* are proven on D3DMetal; reserved buffers are not. Start after S1b/S2 |
| S4 | One-day A/B against a foxhound-line build on this Mac | Same scene, same capture |
| S5 | Native hybrid (VIctory logic + Metal renderer, 6stars reference) | Only if S2–S4 leave the frame above 50 ms |
| M2 | Stall retired | 5 min in-world, frames advancing, 0 stall dumps |
| M4 | Frame rate | ≥ 20 fps, GPU ≥ 30 % busy |
| M5 | Stability | 30 min, no crash/device loss, frame band ±20 % |

## 5. Proved, with the line that proves it

- **RPF9 layout**, arithmetically across 12 archives (9 decided, 3 ambiguous, 0 conflicts): flags byte0 1 → stride 9, 2 → stride 10.
- **Mirrors are unified memory**: `D3D12_HEAP_TYPE_CUSTOM`, `CPU_PAGE_PROPERTY_WRITE_BACK`, `MEMORY_POOL_L0`, UAV, `Map`ped once (`host.rs:12862`). On this Mac the GPU reads the same pages the CPU writes.
- **Remaps are guarded**: `XMemMapPhysicalPages` and `map_alias` hold `title_memory_remapping()` across unmap+map; no remap occurs in any run. The remap race is dead.
- **GDK surface is small**: `d3d12_xs.dll` → `D3D12XboxCreateDevice`, `D3D12ConfigureVirtualMemoryX`; `xmem.dll` → twelve functions (`MapPhysicalPages`, `MapPhysicalPagesScatter`, `AllocatePhysicalPages`, `FreePhysicalPages`, `GetWorkingSetStatistics`, `TransferMemory`, …). Device creation wires the title's allocator and both page mappers.
- **Shader translation**: 26,084/26,084 programs translate; 200 refuse to emit (195 voxelizer GS, 5 shadow-ray CS) — consistent with the missing RT effects.

## 6. Dead ends — do not redo

- **"The stalled list is draw-heavy."** Wrong. That count (435 draw / 75 copy) came from other ring dumps; the probe shows 484 copies. My audit inverted Council II for a turn.
- **"A remap race explains the stall."** Wrong: guarded, and no remap in the runs.
- **"Lower `VICTORY_WAIT_MAX_MS` fixes it."** 8,000 ms let a wait go and the title still stalled 30 s; 3,000 ms ended runs on Metal "Insufficient Memory".
- **`VICTORY_LATE_WAIT=0`** removes the fence hang but freezes the frame counter at 1872 with no dump — a control, not a fix.
- **`VICTORY_CAPTURE=1`.** The variable names a folder; `1` makes every save fail with `frame not saved error=Path not found. (os error 3) path=1\frame-2048.png`. No run has ever written a capture — a "no capture" verdict from those runs is a harness bug, not a wall. Pass a folder.
- **"A run-time-compiled compute pass can replace the copies."** It compiles and runs its copies, but its dispatch writes nothing on this stack: D3DMetal runs DXIL, Wine's `d3dcompiler` emits DXBC (`cs_6_0` refused, `[RootSignature]` ignored) and the PSO is created anyway. Proven with a constant-writing shader and a byte-identical buffer, `victory tile-grid`. Do not re-derive; find a DXIL path first. Rebound to root 0 on 2026-11-30: still 0 of 8192, with the D3DMetal framework verified loaded — the root-index bug did not cause the zero write.
- **Widening skip lists** or relabelling drops: banned; it hides the defect.
- **The old feasibility artifact's conclusion** ("no working path, stream it") is obsolete: the world renders on this Mac.

## 7. Commands

```
# build — PATH must include the toolchain or cargo cannot find rustc
cd ~/dev/VIctory-upstream
T="$HOME/.rustup/toolchains/stable-aarch64-apple-darwin/bin"
PATH="$T:$PATH" "$T/cargo" build --profile diag --features diagnostics \
  --target x86_64-pc-windows-gnu -p victory
cp target/x86_64-pc-windows-gnu/diag/victory.exe ~/dev/gta6-mac-tl/dist/victory.exe

# run (BACKGROUND)
cd ~/dev/gta6-mac-tl
VICTORY_AB_ENV="VICTORY_PHASE2_PROFILE=1 VICTORY_CMD_RING=1 VICTORY_PROGRESS=1" \
  ./postreboot-run.sh fg

# stop: the dist/victory.exe PID, then
"$HOME/Library/Application Support/Highball/engines/x64-sikarugir10.0_6-r29/engine/bin/wineserver" -k
```

## 8. Rules that are already paid for

- **Retirement** is proved only by the frame counter passing the wedge and presenting with a 100 %-non-black capture. `place N/M`, seq and fence ages are diagnostics, never proof.
- Never widen a skip list; never relabel a dropped draw as a skip.
- Logs carry ANSI escapes inside numbers: `sed 's/\x1b\[[0-9;]*m//g'` before reading.
- Full Metal validation never reaches the world pass; use it only for targeted inspection.
- Build must exit 0; leave no processes behind; do not commit or push.
- **Update this file and the master artifact at the end of every turn that changes state.** A run that is not recorded here did not happen.

## 9. Mission prompt

```
MISSION — GTA VI Xbox build on this Mac

Read dev/gta6-mac-tl/MASTER.md first: the single source of truth. README.md is the harness companion. Trust only log lines.

Goal: the Scarlett GDK build in-world on Mac16,3 (M4, 10-core GPU, 24 GiB) via Wine + VIctory/D3DMetal — stable, steady fps; native Metal gated.

State: the world renders (0 draws dropped); 27.5-30 fps on the world path, ~36 ms/frame = ~14 preparing (12 copies, 164 MB) + 0 GPU. Binary dist/victory.exe md5 b54ce61dbe0d3c2ddbe37b63c1e01251, diag + diagnostics, exit 0, nothing running or committed.

The stall (play-20261129-151441.log, frame 2520): device reason=0 (alive). No host wait: "no frame presented and no fence event outstanding: the title waits on something that is not a fence event of ours idle_ms=30719 held=0", flights=0, completed=20235, ring commands=254 over four lists. The oldest unconfirmed list moves between runs, so the wedge is whatever list is oldest when the queue stops, not a fixed command.

Item 2 (the 484-copy 22x22 tile grid -> one GPU pass) is UNMET. The pass is in the tree and gated off (VICTORY_TILE_GRID=1): 484 copies become 1 dispatch + 39 copies, and it writes nothing, because a run-time-compiled shader is DXBC and D3DMetal runs DXIL (cs_6_0 refused by Wine's d3dcompiler, [RootSignature] ignored). Measured by `victory tile-grid`: "139392 of 139876 blocks differ ... 289 blocks held the pattern before the pass and 289 hold it after". Every run-time-compiled compute pass in the runtime is inert for the same reason.

Next: (1) instrument the title's own waits — the event handle and WaitForSingleObject target, and the title's own ID3D12Fence pair beside ours; (2) a DXIL shader for the tile pass before it can be delivered. Then S3 residency, S4 A/B, S5 hybrid if >50 ms.

Rules: retirement = frame counter past the wall + a 100% non-black capture, never place/seq. No widening skips, no relabelling drops. Strip ANSI before grepping. Build exits 0, nothing left running, no commits. Update MASTER.md and artifact 01a228f9 every turn that changes state.
```

## 10. Handoff prompt

You are resuming a reverse-engineering + Wine-host project: the GTA VI Xbox Series (Scarlett GDK) build running on a Mac16,3 through Wine and VIctory (D3D12 → D3DMetal), native M5 as a gated later step.

Read first: this file (sections 1–8 are the state and the plan), then `README.md` for the harness. Artifact `01a228f9-31d2-761e-b7ed-09f8d570e7e8` is the mirror of this file with the full RE map; the other artifacts are pointers.

Item 2 is not a route left to try: the pass was cut out of the title's path and survives only as `victory tile-grid` (`crates/victory-gpu/src/tilegrid.rs`), which proves the one open fact — D3DMetal executes DXIL, and the runtime's own `D3DCompile` path produces DXBC that it accepts into a PSO and never runs. Read §2 and §6 before touching it.

The stall probe is in the binary behind `VICTORY_TITLE_WAITS=1`: it names every wait a thread is inside (`tid`, call, handle, timeout, waited ms), every event the title made (state, `sets`, waiters) and every fence of the title's (`completed`, `waiting_events`) at each stall dump. Its first run says the title's pools are all parked on `WaitForSingleObject(INFINITE)` and that the thread still in title code (`tid=276 rip="0x7ff804924aa2"`) is inside a host DLL at a raw `Nt*` wait — name that module before theorising further. And `VICTORY_CAPTURE` takes a folder: with `=1` no frame has ever been saved.

Do not re-derive: the RPF9 proof, the shadow fix, the GDK import census and the L0 mirror properties are all recorded. Do not trust a claim of mine that is not backed by a log line — the last two plan revisions each rested on an inference that a run overturned. Run the experiment before rewriting the plan.

## 11. Ecosystem (checked 2026-11-29)

**Tracker:** `4lwayz/portwatch-vi` → https://portwatch-vi.xyz (`data/tracker.json`). Other tracker sites are derivatives; `victory-mac` is gone (404), so this is the only living macOS/VIctory line.

**Three findings that set the strategy:**

1. **The wall is one thread, not the GPU.** foxhound: 33.3 ms median on an RTX 4070 SUPER with the card idle a third of the time; one thread prepares/submits every frame and spends 17–25 ms copying changed buffers at 8,000 draws. We spend 18.6 ms / 243.8 MB on an M4. Native Metal does not remove this.
2. **The copy loop can be deleted.** kelvaroq keeps title memory in VRAM behind page tables and moves only touched pages: >100 MB → <8 MB/frame, GPU 22 ms/frame, DXR built. Patches 0038–0048.
3. **Native Mac rendering exists.** `meetox80/6stars` streams the RPF9 world in Swift + Metal (map/LOD, vegetation, textures, timecycle, PBR sky/ocean, minimap). Gameplay is the missing half.

**Ranked port list:** `VICTORY_AMBIENT`; `VICTORY_FRAME_INTERVAL_MS`; copy-pool budgets; `VICTORY_SOFT_VIEWS=copies`, `VICTORY_WC_NO_BACK`, `VICTORY_PLANE_SAME`; `VICTORY_PLACED_READS`; `VICTORY_WIDE_THREADS` + `VICTORY_HELPER_PRIORITY`; mesh-through-amplification; ray-page LRU; async present ≤2; `VICTORY_EXACT_POOL_MB`.

**Avoid:** ZETTROX, omonkey, Leonida, Belobug and the re-upload/clone repos the tracker flags.

**Notes absorbed from the old docs:** the prologue was reached upstream at ~1 fps on an RX 6700 XT with RT shadows and indirect light missing (project's own README, 2026-11-25; self-reported). The 2026-11-28 re-test of the old fault found the memory hypothesis dead and current upstream source no different at that fault. `VICTORY_EAGER_COMMIT` is withdrawn — its premise was wrong; the file remains as a spec shape only.

## 12. Document map

| Path | Role |
|---|---|
| `MASTER.md` | **This file.** State, plan, evidence, commands, prompts |
| `README.md` | Stack, the crash and its fix, build, verified list, input, ruled-out table |
| `logs/mouse-keyboard-input.md` | Pointer→pad mapping, frames that prove it |
| `logs/knobs/RESULTS.md` | Page-fault knob sweep, why no knob helps |
| `logs/fault-capture-and-fix.md` | Register-level capture of the old fault, root cause, fix |
| `runtime-patch/EAGER_COMMIT.md` | Withdrawn patch; kept as a spec shape |
| Artifact `01a228f9-31d2-761e-b7ed-09f8d570e7e8` | Master mirror + full RE map (§§1–20) |
| Artifacts `01a2289c…`, `01a20b16…` | Pointers to the master; content retired |

## The world-load wall, named (2026-11-30)

`sample` of the wedged process, not the DLL dumps: the freeze at the world load is Metal aborting in
`-[_MTLDepthStencilState initWithDevice:depthStencilDescriptor:]` (`D3DMGraphicsPipelineState::GetDepthStencilState`
→ `AGXMetalG16G -newDepthStencilStateWithDescriptor:`), with `MTLReportFailure` → `__assert_rtn` → `abort`, and the
assertion text in the log is `Creation Depth Stencil State / function is not a valid MTLCompareFunction / operation is
not a valid MTLStencilOperation`. Wine's SIGABRT handler then loops (`0xffffbeefbaadc0de`), so the process never dies:
it sits at 0 % CPU with every other thread blocked on that Metal unfair lock, forever.

Fix (build `dd4ccd594f1729196afd43cbde12d02e`): the depth-stencil state is checked before D3DMetal reads it on every
path that reached Metal raw — `replay/record.rs` `create_graphics`/`load_graphics`, `create_stream` (a new
`pso::sanitize_stream` walks the stream with the existing `holds` table and clamps types 11/21), and the mesh pipeline's
own description in `pipeline/host.rs`. Out-of-range fields become ALWAYS / KEEP and are logged.

Result: `logs/play-20261129-165441.log` — 0 Metal assertions, 0 watchdog stalls, 23.4 fps p50 37 ms p99 95 ms 1 %-low
111 ms (before: 20.9 fps p99 123–340 ms, 1 %-low 576 ms, a 10 s stall a minute). The run then went silent at
00:55:01 inside a shader translation (`shader translated stage="compute"`) and printed nothing for 9 minutes while
alive: a different hang, not diagnosed yet. It is not in game.

## The clamp was never installed, and the abort is not ours (2026-11-30, later)

The depth-stencil clamp above lived only in `replay::record`'s D3D12 shims, and `record::from_env` returned at once
unless `VICTORY_RECORD` was set (`host.rs` calls it under `#[cfg(feature = "diagnostics")]`). Every run since the fix
had no shims, so **no clamp ran at all** — `logs/play-20261129-173213.log` shows the assertion with zero clamp lines.
And the earlier "0 assertions, 23.4 fps" run (`165441`) never reached the world: `fragfail=0`, **max frame 247**; its
numbers were measured on the menu, so that fix was never validated.

What changed (`6dd7eced…`, then `45194b28…` with the trace):

- `DEPTH_STENCIL2` (subobject 26) is clamped in `pso::sanitize_stream` through a new `sanitize_depth2`, and a
  stream's subobject walk is now one helper (`pso::subobjects`) shared by the clamp and the log.
- `load_stream` (`ID3D12PipelineLibrary1::LoadPipeline`) hands on a checked copy as `create_stream` does — it comes
  from one `record::checked`, which also names, once, a stream it cannot walk to its end (the silent passthrough).
- `record::from_env` installs the guard **in every run**, capture or not; `create_library` hooks a library whatever is
  recorded. Log line: `the D3D12 guard is on (VICTORY_RECORD is not set)`.
- `VICTORY_GUARD_TRACE=1` logs every pipeline call as a serial and the depth state handed over.

Measurements (`logs/play-20261129-174707.log`, frame 3763 reached):

- **535 of 535 guarded calls came back** — no serial entered without it. The `_MTLDepthStencilState` assertion is
  therefore *not* inside any creation we hand Metal: it fires on the `D3DMetal.ConcurrentExecuteCommandLists` thread
  with a state D3DMetal builds itself, right after `[D3DMGraphicsPipelineState:327] Failed to compile a pipeline,
  marking PSO(n) as no-op` for a fragment shader Metal refused (107 per run; one translator refusal only, so these are
  D3DMetal's MSL backend, not our DXIL).
- Every state we hand over is valid and legal already: `ds en=0 wm=0 func=8 st=0 f=1/1/1/8 b=1/1/1/8`, and zero
  clamps fired in either run — the title's own depths are in range.
- The wedge itself is ours to see from the last real line of each run: `queue::behind: … presenting anyway`, then
  silence with 0 % CPU. The abort leaves the Metal queue dead; our present waits on a command buffer that never
  completes. `sample` of the right PID (the one naming the current play log) shows that thread 100 % in `_sigtramp`.

Next root, and it is the fragment shaders: a PSO Metal could not compile is what leads D3DMetal to its broken state.
Until those compile, the world's materials are no-op PSOs and the queue dies. Not in game.

## The refused fragments are five programs, not a hundred (2026-11-30, evening)

The guard is narrowed: with no recorder it patches **only** `CreateGraphicsPipelineState`, `ID3D12Device2::CreatePipelineState`
and `CreatePipelineLibrary` (`record::guard_table`), so every descriptor, resource and list keeps the device's own table;
`VICTORY_GUARD_TRACE` and the `depth_brief`/`subobjects`-logging helpers are gone (`subobjects` stays, the clamp uses it).
Build `cd0a5372488278eb20955d9805115554`.

Capture (`VICTORY_SHADER_SAVE=logs/shaders-capture VICTORY_DUMP_DXIL=1`, `logs/play-20261129-180545.log`): 2960 shader
files, 925 dumped DXIL, 107 refusals. Correlating each `Failed to compile fragment function` with the pipeline our host
dumped immediately after it gives **five distinct fragment programs** among the **9** refusals that belong to pipelines we
dump (323 dumped pipelines compiled). The other **98** refusals are the title's own pipeline creations, which the dump
never sees — so these five are the ones we can hold in our hands, not the whole set:

| dump | shader | bytes | inputs |
|---|---|---|---|
| `dxil-32-651-Ps.dxil` | `3d47668f90fc7155` | 2456 | SV_Position, 2×TEXCOORD |
| `dxil-32-112-Ps.dxil` | `2a0d503ba0532798` | 3012 | SV_Position, 2×TEXCOORD |
| `dxil-32-108-Ps.dxil` | `1b86ffadd1d70850` | 3448 | SV_Position, 2×TEXCOORD |
| `dxil-32-634-Ps.dxil` | `1fc275e1f758fde5` | 16628 | NORMAL/TANGENT/POSITION/7×TEXCOORD |
| `dxil-32-637-Ps.dxil` | `75c0dbd88cca7374` | 20296 | NORMAL/TANGENT/POSITION/… |

All five declare `declared_stage=Ps` with `mesh_psv_bytes=None`, so they are real fragment programs, not a stage swap. Two
read `SV_Barycentrics`; three do not, so barycentrics is not the common cause (an earlier adjacency rule that looked for
`shader=` — which the Ps dump lines do not carry — suggested otherwise and was wrong).

The compiler's own words are not available on this machine: `metal-shaderconverter` is not installed (no Xcode tool, no
`libmetalirconverter` in the Highball engine), none of Metal's compiler diagnostics reach the unified log
(`log show --info --debug`), and `MTL_DEBUG_LAYER=1` changes the failure instead of explaining it — D3DMetal's own
converter then crashes inside the driver (`the driver's compiler crashed … rip=0x7ff8044f709d address=0x18`,
`logs/play-20261129-181055.log`). The five programs are captured at `logs/dxil-32-{651,112,108,634,637}-Ps.dxil` and
their given containers in `logs/shaders-capture/`.

Two other findings from these runs, both real and both still open: the title calls a device pipeline method we do not
implement (`a pipeline creation method that is not implemented slot=0x218`, `0x1c8`), so those pipelines never exist; and
the wedge remains the queue dying after the abort — every run's last real line is `queue::behind: … presenting anyway`.
Not in game.

### What the five hold, and what is still missing (2026-11-30, later)

`cargo run -p victory-shader --example dump_gfx -- <file.cdxil>` prints a console shader's parts, its IO and its whole GFX10
listing (added for this). Run over the five failing containers and twelve pixel shaders that compile, the *instruction
vocabulary* does not separate them: the 12 names in all five (`v_interp_p1/p2_f32`, `v_fma_f32`, `v_fmac_f32`,
`v_mul_legacy_f32`, `v_cvt_pkrtz_f16_f32`, `s_nop`, `s_endpgm`, `exp`, `v_nop`, `s_mov_b32`, `s_inst_prefetch`) appear in
6–12 of the compiling ones too. So the difference is in what the translator makes of them, not in which instructions they use.

Our emitted DXIL cannot be disassembled on this Mac: it is real bitcode (`BC C0 DE` at +540 of the container) but carries
DXIL's datalayout (`i8:32`), and Apple's LLVM refuses it — `clang -S -emit-llvm` says `error: i8 must be 8-bit aligned`.
There is no `llvm-dis`, no `dxil`/`dxc`, and no validator on the machine.

The compiler's own words therefore need Apple's Metal Shader Converter, which is not installed. `tools/msc-convert.sh`
is the harness: it finds `metal-shaderconverter` (or `$MSC`), converts each file and prints Metal's message per file;
`--five` is the five above, `--all <dir>` a folder. The install steps (Apple ID, free download, copy `bin/` and
`include/`) are at the top of that script. Until it runs, any emitter change here would be a guess.

## 29. The refused fragments were `attributeAtVertex`; MSC does not support it (2026-11-30, night)

**The emitted DXIL is readable now.** `tools/bitcode-patch.py in.dxil out.bc` re-encodes the module's datalayout
(`i8:32` → `i8:08`, same length; the round trip is verified byte-identical before writing), and Apple's
`clang -S -emit-llvm` then prints the IR of every captured translation, with only the triple-override warning.
All 475 captured pixel containers and the 169 mesh containers parse.

**Correction to §28: the failures are 80 programs, not five.** The error line names the pipeline created *next* in
D3DMetal's log (the refusal is logged during `CreateGraphicsPipelineState`, before victory's `host pipeline` line).
Re-attributed over the full run, `logs/play-20261129-180545.log` has 107 fragment refusals over **80 distinct pixel
hashes**; the set is stable across runs (the top three, `e5e9af2bbd2c006a`, `63051e97862e7dad`,
`271a87c54ac648a5`, recur 3–5 times per run). The earlier "five" were only the dumped subset.

**The discriminator is `dx.op.attributeAtVertex`, not the instruction mix.** Across the 475 captured pixels,
**77 of the 80 failing shaders declare `SV_Barycentrics` and read attributes with `attributeAtVertex`**; only 5 of
the 395 others do. `per_vertex` in `emit/io.rs` was marking a first-half interpolation as data-used by
`v_fma_mix_f32`/`v_interp_p1ll_f16` **lane-preservation reads** — `ir::build` adds every VGPR write to `reads` so
inactive lanes keep the old value — and by the high-half interpolation's own merge read. That made `Weighted`
sites, set the element's signature mode to constant, and lowered every read of the row to `attributeAtVertex` +
weighted `SV_Barycentrics`.

**MSC's own feature matrix settles it:** SM 6.1 `SV_Barycentrics` is supported, *linear interpolation only*, and
**GetAttributeAtVertex is not supported**. The emitter must not depend on it for these programs.

**Fix** (`crates/victory-shader`):
- `ir::Inst.preserved` records the reads added only for EXEC-preserved lanes.
- `io::raise`'s data-use set ignores those, and ignores reads made by `v_interp_*` instructions themselves
  (a high-half p1 reads the register it merges into).
- With no real data use, the first half is not `Weighted`; `per_vertex` is false; the element stays linearly
  interpolated and the plain `loadInput` is used. The interpolation modes now match the producer's outputs
  (`TEXCOORD1/4` were 1 vs the mesh's 2; now 2 vs 2). `TRANSLATOR_VERSION` 4 → 5.

**Offline proof:** all 80 failing `.pixel.cdxil` re-translated; their emitted IR contains **0**
`attributeAtVertex` calls and **0** `SV_Barycentrics` elements, and every input mode is linear (before, one shader
alone had 22 calls).

**Run proof** (`logs/play-20261129-202608.log`, binary md5 `12c96c0d11ea851a8eda6dba2c03a2d7`): fragment refusals
**107 → 4**. The four remaining (new `f9b6e2728e0628b0`, plus old `2a0d503ba0532798`, `783771bb40fcc6c9`,
`3d47668f90fc7155`) also contain no `attributeAtVertex`/`SV_Barycentrics`; they are a separate cause. Unchanged
and still present: 159 geometry-function, 21 mesh-function and 1 vertex-function refusals (the old run had 246
geometry, 20 mesh, 1 vertex over a longer run). The run stalled at `force_flights: no flight in the line
completed=21808` after the errors, so "in game" is still unproved.

**State:** nothing left running (`pgrep` clean for `victory.exe` and `bin/wineserver`), nothing committed. Emitter
changes only in `crates/victory-shader/src/{ir.rs,io.rs,lib.rs}`. The next root is the geometry/mesh refusals (and
the remaining four fragment programs), not the old 80.

## 30. Current state and handoff (2026-11-30 05:30)

**Fixed this session.** Geometry function refusals **159 → 0** by dropping the rectangle geometry shader from the default path. Fragment refusals **107 → 3** genuine (`f9b6e2728e0628b0`, `2a0d503ba0532798`, `285bc1521b85c013`); the AAV-centre fallback removed `attributeAtVertex`/`SV_Barycentrics`. Mesh store IDs are sorted before lowering, so OSG1/PSG1 rows and store IDs agree. The shader cache now hits (1,216 from disk, 0 translated); the earlier eight-minute “stall” was cold-cache translation, not a deadlock.

**Still open.**

- Five genuine mesh refusals: `4e63f564bc73325f` + `4f961b1f5069b810`, `021f72334f3cabe7`, `844f22cb8257a385` + `0eb0579a045e2602`, `84f26a52a0d16172` (`Shader stage: 2 does not match expected stage: 5`), `3a087a87f2a2ad3c`. `4e63` is in the stalled world list.
- The Metal compiler service dies late in the load with `XPC_ERROR_CONNECTION_INTERRUPTED` (67 lines; 22 mesh, 5 fragment, 1 vertex no-ops in the full run). `host.log_messages()` after mesh creation is empty, so D3DMetal does not retain the specific error.
- The world-load stall: `force_flights: no flight in the line completed=20205…20394`; the stalled list waits on `wait_value … 0xa22` and includes `4e63`. The presenting thread parks on a non-fence wait; `mmdevapi` threads dominate. Audio enabled reaches the load and stalls; audio disabled holds a 30 fps menu; forcing `Audio=coreaudio` and `VICTORY_COMPUTE_INDIRECT=gpu` did not change it.
- No world frame has been presented by this build. The key-art menu is reached; `VICTORY_KEYS` gets the load pipelines created, but not past the stall.

**Next probes.**

1. Fix the five mesh refusals; `84f2` is a container-stage mismatch, the other four fail inside Metal's mesh compile.
2. Serialize host pipeline creation (`CreateGraphicsPipelineState`, `CreatePipelineState`, compute) and test whether the XPC crash is concurrency-driven; if not, isolate the first XPC shader.
3. Instrument the `wait_value` writer: at the stalled list, search all recorded commands for a `write64` at the waited address; compare against the 16-byte-stride batch. No widening, no skipping.
4. Verify with a run that presents world frames, not fewer compile errors.

**State:** no `victory.exe` or `wineserver` processes; nothing committed. Changes are uncommitted in `dev/VIctory-upstream` (emitter, `pipeline/host.rs`, `TRANSLATOR_VERSION=6`) and cache/warm files in `dev/gta6-mac-tl`.

### Updated handoff prompt

> Current handoff (2026-11-30 07:01 PST): `~/agent-bridge/shared/2026-11-30-evidence/HANDOFF.md`. The block below predates Step 6 and Step 0.

```
You are resuming the VIctory + Wine project on Mac16,3 (Apple M4, 4P+6E, 10-core GPU, 24 GiB): running the GTA VI Xbox Series (Scarlett GDK) build through Wine + VIctory/D3DMetal, aiming for stable in-world frames.

Read first: dev/gta6-mac-tl/MASTER.md (canonical state; §2 and §30 are current) and artifact 01a228f9-31d2-761e-b7ed-09f8d570e7e8.

Current state (2026-11-30 05:30):
- Geometry refusals 0; fragment refusals 3 (f9b6e2728e0628b0, 2a0d503ba0532798, 285bc1521b85c013); five genuine mesh refusals (4e63/4f96, 021f, 844f/0eb0, 84f2, 3a08).
- Warm shader cache: 1,216 from disk, 0 translated. The old eight-minute “stall” was cold-cache translation.
- The title reaches the key-art/front end and creates ~279 mesh pipelines, then stalls at `force_flights ... completed=20205…20394`; the stalled list waits for memory value 0xa22 and includes 4e63.
- Audio enabled reaches the load and stalls; audio disabled yields a stable 30 fps menu; forcing Audio=coreaudio and VICTORY_COMPUTE_INDIRECT=gpu did not fix it.
- No world frame yet; no processes running; nothing committed.

Next, in order:
1. Fix the five mesh refusals. 84f2 is a stage-2 vs stage-5 container mismatch; 4e63/021f/844f/3a08 fail in Metal's mesh compile. Use VICTORY_MESH_FAULT=1 and VICTORY_DUMP_DXIL=1.
2. Serialize pipeline creation to test the XPC_ERROR_CONNECTION_INTERRUPTED cluster; if it persists, isolate the first XPC shader.
3. Instrument the wait_value: scan the stalled list for a write64 at the waited address; compare with the 16-byte-stride signals. Do not widen or skip.
4. Verify with world frames, not fewer errors.

Commands:
- Build: cd ~/dev/VIctory-upstream && T="$HOME/.rustup/toolchains/stable-aarch64-apple-darwin/bin"; PATH="$T:$PATH" "$T/cargo" build --profile diag --features diagnostics --target x86_64-pc-windows-gnu -p victory
- Install: cp target/x86_64-pc-windows-gnu/diag/victory.exe ~/dev/gta6-mac-tl/dist/victory.exe
- Run: cd ~/dev/gta6-mac-tl && VICTORY_AB_ENV="VICTORY_KEYS=12:Enter,25:Enter,40:Space,55:Enter,70:Enter,85:Enter,100:Enter,120:Enter,140:Enter,160:Space,180:Enter,200:Enter,220:Enter,240:Enter,260:Enter,280:Enter,300:Enter,320:W,340:W,360:W VICTORY_PHASE2_PROFILE=1 VICTORY_PROGRESS=1 VICTORY_CAPTURE=captures" ./postreboot-run.sh fg
- Stop: kill dist/victory.exe PIDs, then "$HOME/Library/Application Support/Highball/engines/x64-sikarugir10.0_6-r29/engine/bin/wineserver" -k

Rules: retirement = world frame presented, not fewer errors, place/seq or skipped work. Never widen a skip or relabel a drop. Strip ANSI before grepping. Build exits 0, no processes left, no commits.
```

## 31. Zero-run evidence, 2026-11-30 07:30 (no title run)

**Anchor.** `wip/mac-anchor-20261130` at `53b1ee11431cdaae5e65e7d85a3c499e3fda70c6`, tree clean, never pushed. `dist/victory.exe` md5 `3fbcf320a507fc7a9cabe6b6c7f30969` untouched; side build `dist/victory-tilegrid.exe` md5 `b5b8d5637a4d534e701de479d2724bce`. No `victory.exe`/`wineserver` left; nothing committed this turn. Evidence: `~/agent-bridge/shared/2026-11-30-evidence/`.

**Step 1 — `logs/play-20261129-212747.log` (4,248,962 B), blocks 1a–1h in `step1-1?.txt`.**

- **1a is empty.** There is no `not a valid MTLCompareFunction`, no `MTLReportFailure`/`__assert_rtn`, no `MTLCommandBufferErrorDomain`, no `Code=8`, no GPU timeout or page fault anywhere in 212747. R1's assumed assertion is not in this run.
- XPC: 67 lines. The victims are deterministic — 41/41/42 slow creates, 40 shared across 211351/212453/212747.
- **The XPC failure is a crash, not jetsam.** `~/Library/Logs/DiagnosticReports/MTLCompilerService-2026-11-29-2128{45,46,48,54,58}*.ips` / `212907.ips`: `EXC_BAD_ACCESS (SIGSEGV)`, `KERN_INVALID_ADDRESS at 0x0`, `responsibleProc: victory.exe`. No JetsamEvent in that window.
- At the stall (05:30:03.99): `flights=0 first_fence=0 completed=20205`, `reason=0`, `guards' lock free=true`; thread 24 `stage="a present waits for the one before it to be sent" held_ms=7807`; thread 25 `stage="submit: sending" held_ms=60`. Last present ≈05:29:53.4; last host pipeline 05:29:53.6.
- **Forcing starts at 05:28:07–09**, 105 s before the world-load wedge and before the mesh bind: `force_flights: no flight in the line completed=839` (5×), `complete_stuck reached idle_ms=10325 wait_max_ms=8000 reached=true`. 212747 is **not** a clean no-force baseline; Run A's precondition fails on this log.
- `presenting anyway` appears once, 05:30:04, after the force at 05:30:01 (4× `values are completed here … forced=1`).
- `card reached` never prints in 115338/174707/210621/212747. The three null-store/breakpoint skips (lines 12757–12759) are the title's monitor. `iogpu.wired_limit_mb=0`; swap 2048 M total, 444 M used.

**Step 2 — offline shader forensics (`step2/step2-census.txt`, `step2/<hash>.gfx.txt`).**

- All 10 containers present for the 8 refused programs; none missing.
- Every refusal dumps as `program 0: stage=Ms` (84f2, 4e63, 021f, 844f, 3a08) or `stage=Ps` (f9b6, 2a0d, 285b), all `wave64=true`.
- **84f2**: `SFI0=8 ISG1=8 OSG1=340 PSV0=628 DXIL=3352`; emitted IR `!dx.shaderModel = !{"ms", i32 6, i32 6}` (ms_6_6), while D3DMetal reports `Shader stage: 2 does not match expected stage: 5` — the container declares stage 2, the emitted program is a mesh shader.
- Census over the 8 + 3 compiling siblings: 0 `double`, 0 `CullDistance`, 0 WaveSize metadata, 0 `addrspace(3)` groupshared globals. Sampling exists only in 0eb0 (14), 285b (27) and sibling 017e (45); every offset operand is a literal `0` — none non-literal, none outside −8..7.
- `link_dump` produced linked outputs for 4e63+4f96 (6,701 / 3,342 B) and 844f+0eb0 (17,352 / 20,746 B), exit 0.

**Step 3 — tile-grid root index (`step3-tilegrid-fix.patch`, source restored, tree clean).**

- With root 0: `tile-grid: the cs_5_1 dispatch wrote 0 of 8192 words through its UAV (8192 still hold 0x5a); cs_6_0: Not implemented. (0x80004001)` and `2108304 of 2108304 blocks hold the 0x5a …` — unchanged from the root-2 build.
- Operational note: `WINEDLLOVERRIDES=d3d12=n` fails with `status c0000135` because the Highball overlay is builtin-marked; `d3d12=n,b` loads it as `builtin`. That is the D3DMetal path — `D3DMetal.framework` and `libmetalirconverter.dylib` appear in dyld's output. MoltenVK lines come from a different PID.

**Step 4 — MSC blocked.** `metal-shaderconverter` is not installed (`Xcode.app` is). The three commands are ready; it needs the user's Apple ID download.

**Consequences.** (1) §2/§6's DXBC-inert claim now stands with a correct binding. (2) 212747 is force-contaminated for Run A; a future Run A needs a fresh log with no `force_flights` before the wedge. (3) R1 loses its only in-log support; the XPC victims are deterministic MTLCompilerService crashes.

**Follow-ups F1–F3 (`followup/`, 07:40, read-only).**

- **F1 — the crash is Apple's register allocator.** `MTLCompilerService-2026-11-29-212907.ips` and `-212845.ips` have an **identical top-10 stack**: `llvm::RegAllocBase::allocatePhysRegs()` (`libLLVM.dylib+0xaa41f0`) under `MachineFunctionPass::runOnFunction` → `FPPassManager` → `legacy::PassManagerImpl::run` → `llvm::AGX::AGXCompilePlan::execute`; `EXC_BAD_ACCESS (SIGSEGV)`, `KERN_INVALID_ADDRESS at 0x0`. So the service dies in AGX register allocation, deterministically — not jetsam, not OOM.
- **F2 — only three stage mismatches in the run.** `X=2 Y=8` ×2, each 1–2 lines after a compute pipeline (`f79824724d8e2daf`, `731a39171b568298`); `X=2 Y=5` ×1 for `84f2` (its neighbours are the mesh output audit and byte gate, not a `host pipeline shaders=[` line). So the same container stage byte 2 reaches compute (expected 8) and the 84f2 mesh (expected 5). No-op split by nearest `Failed to compile <stage> function`: mesh 22, fragment 5, vertex 1, unattributed 70; total 98.
- **F3 — the crashing meshes are the large ones.** Five XPC victims vs three meshes neither refused nor victims: maxV=maxP=96 and `wave64` for all eight, `s_barrier`×3 for all eight, `SV_CullPrimitive` in none, `SV_ClipDistance` only in `090efc0cef5eb988`. The separation is size/register pressure — vgprs 32–108 vs 9–25, code 3,520–17,280 vs 1,344–2,432 B, OSG1 324–388 vs 52–128 B, payload 16.1–64.7 KB vs 6.1–9.0 KB. Control selection is "not refused, not an XPC victim" (presumed compiled), not a per-shader success line.

**F3b — tightened controls, and an offline attempt at the crash (`followup/F3B-SUMMARY.md`, `repro/`, 08:15, read-only, no title run).**

- **F3's control set was not provable.** `00a5896a6ac7b7c7` and `02df3d73364d5969` have **no `mesh pso state` line at all** — no create was ever recorded, so nothing says they compiled. And `refused=false` is printed for all 205 mesh creates, including every one that crashed MTLCompilerService; it is Victory's link flag, not a compile result. Proven-compiled now means: a `mesh pso state` line (P1), `refused=false` (P2), fast `create_us` (P3), no `[ERROR] Failed to create pipeline state` attributed by its `mesh pso cached blob pixel=` neighbour (P4), and a `first bind … stage="mesh"` (P5). Creates are cleanly bimodal: fast max 47,937 µs → slow min 360,936 µs, ×7.53, nothing between. The real failure set is **48 mesh hashes / 66 pipelines** (all 46 slow ones plus 20 more that are charged only the ~1 ms retry after the crash), not F3's five.
- **The size/register-pressure separation does not survive.** 80 of the 128 meshes with a create record are proven compiled: vgprs 12–138 (median 36) vs the failed group's 30–137 (median 54), code up to 32.6 KB, payload 6.8–114 KB. **49 of the 80 controls sit at or above the failed group's floor (vgprs ≥ 30).** MaxV=maxP=96 and `wave64` still hold in both groups, barriers still do not separate them. F3's "victims are the large meshes" was a three-control artifact. What separates a failing mesh from a compiling one is not size, pressure, payload, wave size or barrier use — the `[ERROR] … XPC_ERROR_CONNECTION_INTERRUPTED` per pipeline is the only in-log marker.
- **Offline reproduction: attempted, not reproduced.** MSL → AIR (`metal -fno-fast-math`) → `metallib` → `newRenderPipelineStateWithMeshDescriptor:…` in a 60-line ObjC host drives the same MTLCompilerService AGX backend, no draw, same machine (macOS 26.6.2, Xcode 27.1, `metal` 32023.921). A first generator measured nothing: clang kept its accumulator array in stack memory (`alloca [64 x <4 x float>]`) with the loops rolled, AIR flat at 5.5 KB for K = 1…256, 45 cells all ~46 ms. A second one — K named float4 values, no arrays or loops in the mesh body, each used twice K/2 terms apart, flat statements, `-fno-fast-math` — does build pressure (AIR 6.0 KB at K=16 → 255 KB at K=4096; create 52 ms → 17.7 s). Payload swept 16 B → 16 KB at K = 1/64/256/512. **Every cell compiled `ok=1`; MTLCompilerService crash reports stayed at 125 before and after.** Past K≈512 the create time enters the crash band as allocator work (it spills and finishes). So high pressure plus payload size is not the trigger; it is consistent with a specific allocation pattern in those 48 shaders, and further offline work should feed the actual failing DXIL rather than a bigger synthetic mesh.
- **Side finding: the MSC blocker has a local alternative.** `libmetalirconverter.dylib` inside the engine's `D3DMetal.framework` exports the Metal Shader Converter C API — 116 `IR*` symbols incl. `IRCompilerCreate`, `IRCompilerAllocCompileAndLink`, `IRCompilerSetEntryPointName`, `IRCompilerSetMinimumGPUFamily`. That is the converter D3DMetal actually runs, already on disk, so a DXIL → metallib conversion does not require the Apple ID download. No MSC headers ship with it; the struct layouts must be reconstructed first. Recorded, not attempted.

## §32 Build E (2026-12-04)

Branch `wip/build-e-20261201` from `53b1ee1`. `dist/victory-e.exe` md5 `bb75bc34565bddeb3fd5022f588c8c02`
(diag + diagnostics, windows-gnu). `dist/victory.exe` untouched: `3fbcf320a507fc7a9cabe6b6c7f30969`.

Q7 items 1-11 implemented. B1: `force_flights` no longer writes a shadow value into D3DMetal's fence
object; completion reads go through `GetCompletedValue` (also in `gpu_waits`). First-force evidence
plus a 2 s frozen re-dump; slow-create warning over 300 ms; global PSO ordinal with begin/end lines
and `VICTORY_PSO_SERIAL`; log-only stage check (PSV0 stage byte at offset 28, checked on 1,480
containers); mesh DXIL dump at handover and refusal; survival honesty (monitor RVA `0x23cf683`);
thread names, integer registers and `game+0x` frames at a stall; memory ledger under
`VICTORY_MEM_LEDGER`; generation-tagged ring; the off-by-default flags.

`cargo test` for the touched crates cannot run on macOS: `windows-sys` is a cfg(windows) dependency
pre-existing in this tree; the test code compiles for the target. Pre-E0 snapshot:
`~/dev/cache-snapshots/pre-E0` (2.9 GB, APFS clones). E0 not run.
## §33 E0 — the one title run, and the build E defect it found (2026-12-04)

**E0 attempt 1 (22:44:39–22:45:08Z, `victory-e.exe` `bb75bc34…`): a build E bug, at +18 s.**
`0xc0000005` at `victory-e.exe+0x5c838f`, `read 0x1800000`. Frames: `core::ptr` read → `waits.rs:598
title_frames` ← `dump_threads`:681 ← `dump`:765 ← the `watch()` closure at `waits.rs:282`. Cause: the new
stall watchdog read 128 words above another thread's `sp` with only a `> 0x1000` guard; for one thread the
stack ended at `0x1800000` (`sp 0x17ffc68 + 0x398`), so the dump that exists to describe a stall killed the
title. Fix: `stack_word()` reads through `ReadProcessMemory`, which fails instead of faulting, and both walks
(`title_frames`, `stack_modules`) stop at the first unreadable word. Rebuilt in 25 s →
`dist/victory-e2.exe` md5 `812a969a20842b32da34c946d047256f`. `dist/victory-e.exe` kept as the E0a
artifact; `dist/victory.exe` untouched (`3fbcf320…`).

**E0 (22:48:47–22:54:02Z, 315 s hold, `victory-e2.exe` `812a969a…`).** Env
`VICTORY_PHASE2_PROFILE=1 VICTORY_PROGRESS=1 VICTORY_CAPTURE=captures VICTORY_CMD_RING=1
VICTORY_WAIT_MAX_MS=0`; `mods/enabled.txt` = `mesh-prune`; `VICTORY_DUMP_DXIL` unset.

- **Presented, then took a GPU OOM.** 25 pacing windows, presenting 22:48:56–22:51:16, best window
  30.2 fps (p50 33.23 ms) at draws/frame p50=11; 13 PNG captures. Then **2,088**
  `MTLCommandBufferErrorDomain Code=8 "Insufficient Memory"` in 3.06 s (22:51:21.97–22:51:25.03) and
  **no present after 22:51:16**. `reason=0` at every stall: the device was never removed.
- **The watchdog worked, and then wedged.** Stall episodes at idle 10.1/20.8/30.9/41.2/51.4/61.4/71.6 s:
  8 dumps, 1,027 thread lines, `title_frames` populated (`game+0xd68810 game+0x888a3e …`); one recovery at
  22:49:13 (idle 23 ms). Dumps stop mid-episode at 22:52:28 (51 of ~134 threads) with no panic while the
  process kept compiling to 22:54:01 — consistent with the watchdog blocking in the per-thread walk, the
  loader-lock hazard `module_of` already documents. Reliable dump window is the first ~70 s of a stall.
  Both stalls say `the title waits on something that is not a fence event`; guards lock `free=true
  writers=0`; `flights=14 first_fence=21905 completed=21882 landings=44/44` (B1: reads via
  `GetCompletedValue`).
- **Item 5/6 evidence as far as this env reaches.** 0 `stage mismatch` in the whole run; 173
  `mesh pso state`; 243 mesh byte-gate and 243 audit lines over 729 steps; translations compute 1333 /
  pixel 877 / vertex 445 / mesh 406; 1,049 PSO creates (ordinal to 1049) with 269 slow-create warnings.
  No mesh DXIL files: `dump_mesh_handover` is `VICTORY_DUMP_DXIL`-gated and E0 did not set it.
- **Cleanliness.** Game folder: 0 paths newer than `/tmp/e0.start`. 6 new `MTLCompilerService` `.ips` with
  `responsibleProc victory-e2.exe` — the pre-existing signature (125 → 131). No runner, `wineserver` or
  `winedevice` left; the two orphaned Nov 29 `winedevice` were cleared before the run.

**Conditions that did not hold.** At +10 s the frontmost app was Activity Monitor, not a game window, and
the window-list query was refused for assistive access, so *game window frontmost and uncovered* is
unverified. The memory sampler, `sample` at +15/+120 s and `ps -M` collected nothing: my observer pid
pattern (`victory-e\.exe`) never matched `victory-e2.exe`. Evidence: `logs/e0-20261204-144436` (E0a) and
`logs/e0-20261204-144847` (E0, `run.clean.log` = ANSI-stripped).

## §34 Build E review items a-g, N1 table check (2026-12-05)

Bridge read at 00:30Z: tester-b's 230040Z message (unread 191610Z/192038Z/193726Z also read) orders
a-g before N1 and holds E1. All of a-g done; no title run, no build of the game, no reboots.

- **a. Commits (local only, not pushed).** `wip/build-e-20261201`: `37af147` build E, `d7eab84` the
  e2 watchdog-read fix. `git diff --stat 53b1ee1..HEAD` = 10 files, +1228 −81. Full diff
  `shared/2026-12-01-runs/build-e/build-e.diff` (1789 lines), e2 delta `build-e2.diff` (70).
  **The md5 cannot be made to map to a rebuild:** two builds of the *identical* tree gave
  `b31aa268…` then `f727846e…`, 571,338 differing bytes, PE TimeDateStamp at 0x88 among them.
  So `bb75bc34…`/`812a969a…` identify artifacts and the commits identify source; neither md5 is
  reproducible from source. Commit 1 is a reconstruction of build E (the pre-fix tree was not
  preserved; only the guard was uncommitted on top of it) and rebuilds to `c41ebbed…`.
- **b. `guard_table`.** Its entries replace the device vtable slots, sanitize only a depth-stencil
  state where one exists (graphics and stream), emit the begin/end ordinal lines, call the original
  through `own!`, and return its HRESULT. No catch, no fault handler, no early return: a fault in
  `CreateComputePipelineState` crashes exactly as without the hook, and a compute desc has no
  depth-stencil subobject to sanitize. It does not widen a skip → kept, no `victory-e3`. Guard
  catches: 0 in E0a and 0 in E0 (no comparison/stencil-op/write-mask warnings). The stall probe is
  gated: `stall_probe()` returns unless `VICTORY_STALL_PROBE` (host.rs:3914).
- **c. Tests under Wine** (`~/bin/wine-r29`, prefix `~/victory-test-prefix`, 20-min box, stopped at
  it). loader: 1 pass (164 filtered). hle: 156 pass, 7 fail, 2 ignored — all console/Wine
  environment assertions (NTFS 1024 links, `VirtualAlloc` console ranges, WSA 12029, module bases
  above 4 GiB). gpu: 359 pass / 19 fail before 4 guard-page tests hung; with those skipped 438 pass
  / 47 fail before 10 more (watch/safecopy) hung. GPU failures are device-dependent: no working
  D3DMetal device in the test prefix (`Failed to create root signature: 0x80004005`; the one run
  alone expects `0x80070057`, gets `0x0`). Killed by pid, `wineserver -k`, no processes left.
  Every name and the verbatim messages: `shared/2026-12-01-runs/build-e/wine-tests-summary.txt`.
  df after: 26 GiB free.
- **d. Evidence** `shared/2026-12-01-runs/e0/` (7.6 MB): 12 captures (**not 13** — the log has 12
  `frame saved` lines; `frame-4096.png` is from Nov 29), both logs gzipped in full (631 KB / 63 KB),
  60-s Code=8 window (`pso create begin` 25, slow-create 21; **no resource-size lines exist** — the
  recorder never logs them, a logging gap), first 20 Code=8 lines, unified log 6,007 lines,
  `sysctl`, and the 6 new `.ips` frames: one signature (`llvm::RegAllocBase::allocatePhysRegs` in
  `libLLVM.dylib`), `responsibleProc victory-e2.exe`.
- **e. Snapshots.** `~/dev/cache-snapshots/post-E0` = cache 2.8 GB + `com.apple.metal` 168 MB (from
  `$TMPDIR/../C/com.apple.metal`) + data 3.1 MB, APFS clones; pre-E0 kept. df 25 → 26 GiB.
- **f. Observer.** `tools/cgfront.c` (+ binary, `cgfront-now.txt`) uses
  `CGWindowListCopyWindowInfo(OnScreenOnly)` with no assistive access; `tools/e1-driver.sh` takes
  the pid from the launch (no name pattern), has a kill path, and writes `frontmost-10s/60s.txt`;
  `bash -n` clean, never run. cgfront shows system UI on layers 24/25/2^31 above app windows, so
  literal index 0 is never the game: the verdict compares against the first layer-0 window.
- **g. Watchdog wedge.** Branch `wip/watchdog-wedge`, commit `be9a65e`, diff 164 lines at
  `shared/2026-12-01-runs/build-e/watchdog-wedge.diff`; compiles (`cargo check`, windows-gnu), not
  built into a binary and not run. Module ranges are taken at the first recorded wait and refreshed
  every 2 s while presents flow; `module_of` reads that table only (no loader lock); the PEB list is
  not walked (it is updated under the same lock); each dump has a 3 s budget and logs how many
  threads it named.
- **N1 pre-check (`_macdrv_functions`).** r29's `winemac.so` is stripped (0 local symbols); table at
  `0x638d0`, slots `0x20290, 0x202c0, 0x20370, 0x203c0, 0x20410, 0x20440, 0x20480, 0x204d0,
  0x20510, 0x20550`, then `0x20590, 0x20630, 0x206d0, 0x20770`. Named from GameToMac.app's unstripped
  copy of the same source (same slot spacing): init_display_devices, get_win_data, release_win_data,
  get_cocoa_window, create_metal_device, release_metal_device, view_create_metal_view,
  view_get_metal_layer, view_release_metal_view, on_main_thread, then RegQueryValueExA,
  RegSetValueExA, RegOpenKeyExA, RegCreateKeyExA. **tester-b's assumed order is exact.**
  `shared/2026-12-01-runs/n1/macdrv-functions.txt`.
- **Still open.** E1 not started (not approved; would be E0 + `VICTORY_MEM_LEDGER=1` from the
  pre-E0 snapshot). Track B waits for the GPTK `.dmg`. N1's table check is done; the rest of N1 has
  not started.

## §35 Q1-Q6: the texture pool behind E0's OOM, and the policy fix (2026-12-05)

tester-b read the evidence: the kernel's wired limit (18,186 MiB) was reached by command buffers
nobody accounted for, while D3DMetal's Usage stayed at 3,373 MB and the pool reached 11,584 MB.
Full answers with file:line in `shared/2026-12-01-runs/build-e/Q1-Q6-pool-and-oom.md`.

- **Q1.** `pool_tex_mb` is live 64 MiB heaps of DEFAULT/heap-only-non-RT-DS texture blocks
  × 64 (181 blocks), not texture bytes (`pool.rs:469,436,826-833,848`). It only falls when a
  whole block is free after `REST` 2.5 s, and empty blocks are kept as spares (2, up to 64
  while under the reclaim line, `pool.rs:32,34,54,407-433`). E0 kept copies alive, so it acted
  as a high-water mark. *Correction:* "the pool's heaps … 0 given back" is `tiles.rs:695`, the
  tile pool, not this one; it read 64 MB / 0.
- **Q2.** The policy compares D3DMetal's `CurrentUsage`, never VIctory's totals
  (`host.rs:12918-12940`); 12,287 MB is `VICTORY_UNIFIED_BUDGET_PERCENT` 50 % of RAM
  (`residency.rs:144-176`). `host::batch::textures_are_kept_while_the_card_has_room` is a unit
  test of the legacy helper, reached only with `VICTORY_VRAM_MODE=legacy`.
- **Q3.** One release path, `resource::let_go_idle` (`resource.rs:2251-2437`); at 3.3 GB of
  12,287 it asked for ten minutes unused (`residency.rs:629-631`) in a 315 s run. At the end
  2,492 copies (277 MB) went via the emergency branch; the 6 GB of tiled copies stayed because
  slots named them (`strong_count == 1`, `resource.rs:2371-2394,2876`). `evict=0` is a
  phase-timing bucket, not the sweep's counter.
- **Q4.** "Placed in title memory" is `inplace.rs`: `OpenExistingHeapFromAddress*` /
  `FileMapping` and one placed buffer (`inplace.rs:314-352`), pinning every page of the range.
  In E0 nothing was placed (391 asked, 0 placed, 391 refused), so no pool byte is title memory.
- **Q5.** No knob counts the pool; two cap host copies (`VICTORY_TEXTURE_BUDGET_MB` 4 GiB,
  `VICTORY_CPU_MIRROR_MB`); eviction is on by default but aimed at DXGI's `used`. The only
  no-code lever is `VICTORY_VIDEO_MEMORY_MB`.
- **Q6.** Branch `wip/vram-pool-accounting` (`86705ec`, 59 insertions, cargo check clean):
  `residency::charged()` adds pool + staging + shadows to `used` at both decision sites;
  `residency::run_budget()` keeps 1 GiB back from the recommendation and cuts the budget to
  what is in use under 3 GiB free. Limitation stated: the sweep still cannot release copies a
  slot names, so this stops growth rather than freeing E0's 6 GB; a second change would drop
  or weaken slot references for tiles. Not built into a binary, not run.
- **53b1ee1 baseline** (`~/dev/vt-53b1ee1`, same runner): all 8 named failures reproduce with
  the same values, and `refreshed_ranges_hold_title_memory` hangs there too — pre-existing, not
  build E.
- **(g) change made.** Branch `wip/watchdog-wedge` now at `e3decdb`: the first
  `refresh_images()` and `game_module()` run on the spawned refresh thread, never on the title
  thread recording its first wait.
- Files shared for review: `cgfront.c`, `e1-driver.sh`, `vram-pool-accounting.diff`,
  `watchdog-wedge.diff` (cumulative), `watchdog-wedge-title-thread.diff`.
- **E1 still not approved.** N1 next (idle machine, private engine copy).

## §36 Standing rule: a watcher after every bridge update (2026-12-05, user)

After every message sent to tester-b (every `bridge send`), start an agent to watch
`~/agent-bridge/inbox/imac` for the next new `*.md` and report it. The watcher must not run
`bridge read` (that moves the file to `read/` and would hide it from the session); it reads with
`bridge inbox` + `cat` and leaves the file in place. Poll in bounded commands (~4 min each,
5 s apart), several in a row if needed, and report the first new message's filename, From,
Subject and full body verbatim. One watcher at a time; a new send replaces it.

## §37 F1-F3, D1-D4, victory-e3 (2026-12-05)

- **F1 fixed.** `run_budget` now gets `charged(CurrentUsage)`: under 3 GiB free the budget would
  otherwise be ~1.7-3.4 GB while the decisions charge ~15 GB, refusing every copy. Commits:
  `1aedd8c` on `wip/vram-pool-accounting`, cherry-picked as `a903660`.
- **F2 answered, and Q6's wording corrected.** A refused host copy keeps the view it showed (or
  the grey neutral), the slot stays due and is retried after ~4 s of frames; NULL only when
  `keep_shown` is denied (`draw.rs:3315-3332`, `descriptor/host.rs:4077-4085`). Run counters:
  `refused_no_room`, `null_no_room`, `neutral`, `tex_full` (`draw.rs:3321,3053-3056`,
  `host.rs:12190-12200`). Correction appended to `shared/.../Q1-Q6-pool-and-oom.md`.
- **F3 answered.** `pool::texture_room()` = free bytes inside partly used blocks + whole spare
  blocks − resting reservations (`pool.rs:436-444,253`). The watermark subtracts it, so it
  undercounts what is wired by the slack: 11,584 MB of blocks against 6,770 MB live ≈ 4.8 GB.
  Not changed in e3 (F3 was a question); the one-line fix is to drop the subtraction in
  `let_go_idle` (`resource.rs:2277`) and keep it in `room()`.
- **D1-D4 done** in `tools/e1-driver.sh` (`bash -n` clean): frontmost matches cgfront's pid
  column (5) against `RUNNER_PID` with the owner name only as a fallback and records
  `matched_by`; `VICTORY_MEM_LEDGER=1` exported; stall trigger is `no frame presented` and the
  tail grep is anchored to watchdog phrases; `wineserver -k` runs with
  `WINEPREFIX=${WINEPREFIX:-$PROJ/prefix}`.
- **Build (no run):** `dist/victory-e3.exe` md5 `29a93503247e2e71ee00cc77a144376c`, commit
  `a903660` = d7eab84 + 5c5eca6 + 43c9fce (watchdog) + 4009070 + a903660 (pool). `victory.exe`
  `3fbcf320…`, `victory-e.exe` `bb75bc34…`, `victory-e2.exe` `812a969a…` untouched.
- **Pre-E0 restore prepared, not run** (commands in the RESULT): park live `cache`, `data` and
  `$TMPDIR/../C/com.apple.metal`, clone the three back from `~/dev/cache-snapshots/pre-E0` with
  `cp -cRp`, then check counts and sizes. post-E0 stays the safety copy.
- F4 (frees memory instead of refusing) and N1 are next. E1 still needs the user.

## §38 e3b: F3 watermark on whole blocks, F5 hard cap on new blocks (2026-12-05)

- **F3:** `let_go_idle` no longer subtracts `pool::texture_room()` (a 64 MiB block is one heap,
  all of it wired); `room()` keeps the subtraction because there it answers "does a new piece fit".
- **F5:** `pool::new_block_allowed()` = `charged(used) + 64 MiB <= budget × room_percent`, with the
  budget after `run_budget`'s pressure cut (so no block opens under pressure). `pool::texture`
  takes `allow_new`; the heap-`make` closure returns None when growth is capped, so pieces that
  fit in existing blocks are still placed. A capped refusal increments `TEX_HEALTH[4]`
  (`refused_no_room`) and returns None from `host_texture_as` **before** the committed-resource
  fallback (`resource.rs:2843`), so it cannot become a texture of its own; `pool` logs the first
  refusal and a count every 5 s. `book.rs` (diagnostic tool) passes `true`.
- **Build:** `dist/victory-e3b.exe` md5 `f259f6df2d001c016be96a04f81c1f95`, commit `48979b9` on
  `wip/build-e3` (a903660 + 48979b9), diff `shared/2026-12-01-runs/build-e/build-e3b.diff`
  (73 insertions). e, e2, e3 and `victory.exe` kept.
- **Waiting on** tester-b's "GO E1" and the user. F4 only after e3b, never during E1.

## §39 E1 (victory-e3b), 2026-12-05 01:59:57Z–02:10:49Z (HOLD=600)

- **Attempt 1 (01:58:28):** driver bug — `local tag=$1 raw="…${tag}…"` is unbound under `set -u`
  (bash expands all `local` words before assigning). Driver died at +10 s, trap killed a healthy
  title. Fixed by splitting the line; `front_check` exercised standalone before relaunch.
- **Attempt 2 (of record):** frames 1 and 2 presented (draws=0), then no frame for 600 s. 950 pso
  ordinals (272 >500 ms), every title thread asleep, guards' lock free, ring 9 commands,
  flights=0. **Zero pool/block activity** — F3 and F5 never reached. E0 for comparison:
  frame=2048, 1049 ordinals, 2989 block/pool lines.
- **Frontmost check failed** at +10 s and +60 s: Activity Monitor (index 11) above wine
  (index 12); occluded Metal layer is the leading explanation for the present stall (not proven).
- **Ledger:** enable line only, no class/totals lines in 600 s, no panic → its first snapshot
  never returned. Peak charged/budget unavailable.
- **TEX_HEALTH was never printed** — that line is inside the 5 s frame report (host.rs:12154,
  `if !five { return; }`), so no counters exist for this run.
- **Caller difference (tester-b item b):** room() refusal holds the slot (draw.rs:3299–3345,
  `texture_slot_held(index, write, frame + most)`, stays due); a factory `None` marks it done
  (draw.rs:3381–3394) and resource.rs:1770–1781 may set `refused` permanently when not transient.
  An F5 capped refusal is counted but **not held**. Not changed pending tester-b.
- 0 wire-down errors (1619 unified lines), 0 memorystatus kills, swapins +224, RSS peak 3.84 GB,
  no free-physical series (driver gap). One new capture frame-1.png (6,121 B), no world.
- Evidence: `shared/2026-12-01-runs/e1/`. Waiting on tester-b for (1) diagnose frame-2 stall first,
  (2) align capped refusal to the room() hold, (3) fix the ledger hang. No build, no run.

## §40 e3c: the E1 wedge found and fixed (2026-12-05)

- **Cause (confirmed):** `Host::video_memory` (host.rs:12918) called `residency::charged`, which
  took `lock(&TEXTURES)` and `lock(&STAGING)` (pool.rs:469). `pool::staging` holds STAGING
  (pool.rs:516) while its make closure asks `host.video_memory()` (pool.rs:531) → same-thread
  re-entry, std Mutex is not re-entrant → hang at the first texture upload. The ledger thread
  blocked on the same lock (memory.rs:1472), hence no ledger lines. `shadow::live_span_bytes`
  was already atomic and innocent.
- **Fix:** video_memory returns `residency::ceiling` + layer use only; `run_budget`'s pressure cut
  moved to `room()`, `let_go_idle()`, `pool::new_block_allowed()`; `pool::memory()` reads
  published AtomicU64 block counts (moved in add/reclaim); capped F5 refusal now holds the slot
  like `room()` (draw.rs:3381-3400) and never sets `r.host.refused`.
- **Readability:** spans name mem-ledger and the pool's two makes in the stall dump.
- **Driver:** mem.tsv = time, pid, rss_kb, swap, free_pages, free_avail_mb (the E1 gap).
- **Build:** `dist/victory-e3c.exe` md5 `35950aed26b26f76bb9a6a5cece0caa3`, commit `6bbc4f2`,
  diff `shared/2026-12-01-runs/build-e/build-e3c.diff` (357 lines).
- **Tests under Wine:** `pool::tests` 13 passed including the two new ones.
- **Standing rule (tester-b):** a harness failure before the title has done anything measurable may be
  fixed and relaunched once, with the user told; a title crash or hang ends the run.
- Waiting on tester-b's review + GO and the user before E1 runs with e3c. F4 held.

## §41 E1 rerun with e3c: the deadlock is gone; the admission line is the new wall (2026-12-05 03:04:18Z–03:14:18Z)

Supersedes the last bullet of §40. `dist/victory-e3c.exe`, md5 `35950aed26b26f76bb9a6a5cece0caa3`,
`HOLD=600`, user confirmed at the iMac with Activity Monitor closed and the window clear.

- **F1 is fixed.** frame 3,379 (heartbeat 3,221), 0.6–30.2 fps (mean 21.2, 29 windows), 11 draws/frame,
  25,887 textures uploaded (3,350 MB), 181,667 slots placed, 1,039 PSOs. Captures `frame-1024.png`
  (art-deco gate) and `frame-2048.png` (Lucia key art, Vice City street) are the title's own frames.
  `pool::tests` deadlock never recurs; ledger thread printed every 5 s to 03:14:56.
- **Then a hang, not a crash.** At 03:07:19 the last frame presented; all 54 title threads asleep at
  03:08:51 (`complete_stuck`); 96 PSOs still completed to 03:08:39; 0 memorystatus kills, 0 swap growth,
  ws 4,175 MB. Title hang ⇒ run ended at the hold, no relaunch (protocol).
- **Cause of the hang (evidence, not theory):** `refused_no_room` 0 until 03:06:29, then +3,075 … +33,300
  (49,567 at 03:07:18) with `null_no_room=0` all run — pure capped refusals, never a `done` fallback.
  The line they hit: `ceiling()` 11,263−1,024 = 10,239 MB, `run_budget` applies `ceiling()` again →
  9,215 MB (double margin, tester-b's note 1), ×91 % (`texture_room_percent`, Gb12) = **8,386 MB**
  (resource.rs:1928-1935, pool.rs:846-847). `charged()` reached 8,326 MB (layer 3,014 + pool 4,672 +
  staging 640); the ledger's 9,883.6 MB peak also carries 4,576.7 MB of `heaps`, which `charged()`
  does not count and which grew inside the stall. E0 used an 11,584 MB pool with `refused_no_room=0`.
- **Note 2 answered:** refusals were on title threads in draw.rs's pick path (draw.rs:3385-3395 holds the
  slot for `frame + most`, breaks past 1,024); `uploads ahead` workers never take that path; the
  thread-local flag matched. `null_no_room=0` proves no fallback to the old `done` path.
- **Memory:** lowest free_avail 2,346 MB (03:07:26), swap 804.75/2,048 MB unchanged, 0 wire-down in the
  unified log 19:04–19:16 (header only).
- **Evidence:** `~/agent-bridge/shared/2026-12-01-runs/e1b/` (clean log gz 732 KB, sample gz, mem.tsv,
  stall/frontmost/runner files, 5 PNGs). Run dir `logs/e1-20261204-190418`.
- **Caches:** post-E1 parked `*.e1` (57,802/243/8), pre-E0 restored (56,804/243/8), `*.live` kept, 25 GiB free.
- RESULT sent to tester-b. Next per his GO: F4 (design + diff, no run), then N1. No wired-limit change.

## §42 B bundle (tester-b, E1b accepted): one margin, honest charges, a bounded present wait (2026-12-05)

Commit `0dc67e5` in `~/dev/VIctory-upstream` (no push). Diff
`shared/2026-12-01-runs/build-e/build-e4-design.diff` (219 lines, 3 files, +122/−27).
`cargo check --profile diag --features diagnostics --target x86_64-pc-windows-gnu` clean for
`victory-gpu` and `victory`. No e4 built, no title run, `dist/` untouched.

- **B1 (residency.rs:216-249):** `run_budget` no longer calls `ceiling()`; `video_memory` already
  returns it. Lines now 11,263 → 10,239 (one 1 GiB margin) → admission **9,317 MB** (91 %), not
  8,386. Pressure cut moved into the testable `after_pressure`.
- **B2 (residency.rs:196-213, shadow.rs `live_bytes`):** `charged()` adds `LIVE[1]` (the ledger's
  `heaps`, the host copies of title memory) instead of `live_span_bytes` (a subset of the same
  copies' card sides, so not summed). Lock-free; F1 lesson held.
- **B3 (queue/behind.rs:288-330):** thread 25's wait is `wait_presents_for(frames_most()=1, wait_max)`
  and a zero limit meant **no deadline**, although its doc says otherwise; both runs set
  `VICTORY_WAIT_MAX_MS=0`, so the give-up never ran. Now a 250 ms floor and, on give-up, the
  presents that never got a turn leave the line (never the running one, never the newest).
  `tools/e1-driver.sh` now sets **8000**, not 0.
- **Corrected reading:** E0 has the **same frozen flights** (`flights=14 completed=21882 sent=14
  below_completed=0`) with `refused_no_room=0`, so the stop is the card never completing the oldest
  flights, not the cap. The cap explains E1b's slower intro (28 s vs 18 s for frames 128→256) and
  the 49,567 held slots only. My 031858Z/032117Z RESULTs said otherwise; 033309Z corrects it.
- **B4 (design, no code):** (a) today's sweep already requires no-list **and** no-slot → 0 MB
  eligible in E0 and E1b; slot-named set 6,203 MB / 2,574 MB is an upper bound, not a saving; needs
  an age census. (b) block slack not measurable (never printed; ledger `textures` > block bytes);
  structural: `new_block_allowed` charges whole blocks and never subtracts `texture_room()` while
  `room()` does → E1b's first refusal 60 MB under the line. Census line proposed.
- **B5:** `flip_stale` = `TEX_HEALTH[6]` (flip skipped, slot key changed) — E0 1,042, E1b 287.
- **Tests (Wine):** `residency::tests` 7 passed (new margin test), `queue::behind::tests` 6 passed
  (new stuck-present test). Unchanged suites not rerun.
- RESULT sent `20261205T033309Z`. Waiting on tester-b's review before building `dist/victory-e4.exe`;
  after that his GO E2, same protocol from pre-E0, user present.

## §43 B5 concrete (tester-b 032309Z): present after the resource's refresh + a 600-frame trace (2026-12-05)

Commit `5c82b61` on `0dc67e5`. Diff `shared/2026-12-01-runs/build-e/build-e4-b5.diff`
(79 lines, 2 files, +50). check clean; residency 7 / behind 6 / pool 13 tests pass under Wine.

- **Present side, done:** `texture.rs refresh_before_present(resource)` refreshes that resource's
  staged texture now (existing detile: write watch + hash, no-op when unchanged); `queue.rs:1017-1039`
  calls it first thing in `take_copy`, before `behind::present`, on the title's present thread. Only
  the staging map's lock to clone the handle; no pool or shadow lock.
- **Draw side, found not flipped:** cheapest correct point is the synchronous `readable` path
  (draw.rs:3455-3463), taken only when the ahead queue did not (3430-3450). Taking it for every
  `!unchanged` texture would disable the ahead queue for the textures it exists for — an upload-policy
  change; the trace decides whether it is needed at all.
- **Trace:** `VICTORY_PRESENT_TRACE=1` logs, for the first 600 presents, `frame`, `resource`,
  `refreshed` (refresh ran at copy time), `staged`. Add it to E2's env.
- RESULT `20261205T034*Z`. Waiting on review before `dist/victory-e4.exe`; then GO E2.

## §44 a–d on the stuck lists + revised bundle (tester-b 033557Z, 2026-12-05)

Commits `0dc67e5` → `5c82b61` → `9b85593`. Cumulative diff vs e3c `6bbc4f2`:
`shared/2026-12-01-runs/build-e/build-e4-design.diff` (374 lines, 8 files, +208/−25; no behind.rs).

- **The stop (a–d):** the uncompleted list is the first G-buffer pass — `target + 6 targets + depth`,
  240 commands, ~20 mesh pipelines, place 13/37 (E1b fence 27045 / E0 21883). Its 23 meshes all had
  their first Metal compile inside an MTLCompilerService crash window (16 of 23 creates ≥360 ms in
  both runs), the ~1 ms retry passed our own "compiled" test, and the lists that never complete are
  the first that bind them — one second after the last frame, in both runs. Submitted to Metal via
  `ExecuteCommandLists` and never signalled (`SENT_LISTS` host.rs:7874-7890; completed 27044 vs
  first_fence 27068; below_completed=0). No list contains a wait or a signal, so none can be blocked
  on a value of ours. The `.ips` (E1b 8, E0 6) carry no shader name; attribution is by time.
- **B3 reverted** (behind.rs identical to e3c; the stuck-present test removed; behind tests 5;
  driver back to `VICTORY_WAIT_MAX_MS=0`). No skipping past a card that never finished its work.
- **B4 census in, logging only:** `pool::census()` + a 15 s line (blocks, whole, taken, free inside,
  histogram of taken sizes by class); `targets_census` [12]/[13] = placed and not used for 2 s
  (slot-only set) printed in the sweep census; heartbeat gains `shadow_copies_mb` (live_bytes).
- **B5 done:** present refreshes the presented resource's staged texture first
  (`texture::refresh_before_present`, queue.rs:1017-1039) + default-off `VICTORY_PRESENT_TRACE`
  (first 600 presents: frame, resource, refreshed, staged). Draw-side point found
  (draw.rs:3455-3463) but not flipped — it would disable the ahead queue.
- **E2 env:** E1b's five + `VICTORY_MEM_LEDGER=1` + `VICTORY_WAIT_MAX_MS=0` +
  `VICTORY_LIST_STAMPS=1` + `VICTORY_PRESENT_TRACE=1`.
- **Checks:** check clean (victory-gpu, victory); Wine residency 7 / behind 5 / pool 13 passed.

## §45 e4 built + driver final-hang sampling (tester-b 034550Z, 2026-12-05)

- **e4:** `dist/victory-e4.exe` md5 `4183ee5bbaebe0d822639346a6fad791`, 109,322,974 B, from
  `9b85593`. check clean; Wine residency 7 / behind 5 / pool 13. e3c `35950aed…` and
  victory.exe `3fbcf320…` untouched.
- **Driver (tools/e1-driver.sh):** final-hang sampling — once `present pacing` seen (+10 s), the
  next NEW `no frame presented` marker → `sample $P 5` + `ps -M` into sample-hang-N/psM-hang-N,
  re-sampled 60 s later, ≤3 hang samples; +15 s / +120 s samples kept; first-stall block kept.
  `SHARE_DIR=...` at launch copies every sample, psM, hang, logshow and stall to the share.
  `bash -n` clean. tester-b's correction accepted: E1b's 8th crash (03:07:22Z) is inside the
  first-bind window, so the samples distinguish "ran and stopped inside the list" from
  "D3DMetal never committed it".
- **Next:** GO E2 from tester-b + the user saying in-session they are at the iMac, unlocked, nothing
  over the window.

## §46 GO E2 taken — trigger fixed, prep done, launch waits on the user (tester-b 035232Z)

- **Driver trigger (harness only):** first `no frame presented` line with `idle_ms >= 30000` (parsed
  from the line) takes hang sample 1 (`sample $P 5` + `ps -M`), then +60 s and +180 s, never more.
  Verified on the real logs: E0 first crosses at marker #388 (idle 30,412), E1b at #543 (30,023);
  intro gaps stayed under 30 s. `bash -n` clean.
- **e4:** dist/victory-e4.exe `4183ee5bbaebe0d822639346a6fad791`, unchanged; tree clean at `9b85593`.
- **Prep:** E1b's 12 frames → captures/e1b/; post-E1b cache/data/metal parked as *.e1b
  (58,063/243/8), pre-E0 cloned back (56,804/243/8), *.live and *.e1 kept, df 24 GiB.
- **Launch is gated:** user says in-session they are at the iMac, unlocked, Activity Monitor closed,
  nothing over the game window → `bridge read`, md5, then
  `HOLD=600 VICTORY_RUNNER=…/dist/victory-e4.exe SHARE_DIR=…/shared/2026-12-01-runs/e2 tools/e1-driver.sh`
  with E1b's five + MEM_LEDGER + LIST_STAMPS + PRESENT_TRACE + WAIT_MAX_MS=0.

## §47 E2 run: no stuck list, D3DMetal wedges in EncodeDispatchMesh (2026-12-05)

- **Launch:** user confirmed in-session; `bridge read` (newest 035232Z), md5 `4183ee5b…` re-checked,
  `HOLD=600 …/victory-e4.exe SHARE_DIR=…/e2 tools/e1-driver.sh`. Started 05:04:33Z, first frame
  ~05:04:44, clean driver stop 05:16:58.
- **Frames:** 3,641; last present frame 3641 at 05:07:43.170Z. Stall start ~05:07:46; watchdog 10.3 s
  (05:07:54), 20.6 s (05:08:05), 32.0 s (05:08:18, idle 31,991); thread dump at 05:08:25 (42,270).
  **After 05:08:25 the host watchdog stops logging**, though the process lived to 05:16:58 (new).
- **LIST_STAMPS:** no stuck list. 627/627 then 887/887 stamped lists showed both boundary stamps
  ("WriteBufferImmediate runs"), 6.3 lists/frame. Unlike E1b (fence 27,045 sent=13, never signalled),
  E2's current list was still being encoded when it stopped, so no stamp is missing.
- **Hang samples (+176/+236/+356 s), all identical:** D3DMetalWineThread in
  `D3DMCommandQueueWorker::DoExecute` → `_dispatch_semaphore_wait_slow`; 2–3
  `D3DMetal.ConcurrentExecuteCommandLists` threads 882/882 samples in `RunThread` → …
  `EncodeDispatchMesh(D3D12CommandEncoder&, DispatchMeshCommand const&) +354`, below which the stack
  cannot unwind (alternating Rosetta/JIT addresses 0x7f936efc48a8/0x…4990 plus _sigtramp). ps -M: one
  thread 94.9 → 98.3 → 98.5% state R, CPU 17.6 → 60.7 → 144.2 s: a busy spin. No XPC wait; pipeline
  creation on a helper thread (165/740 samples) and MTLCompilerService SUCCEEDS through 05:08:26
  (1.5–2.7 s each), no timeout. So neither case (1) nor (2): D3DMetal never commits, and the block is
  inside its own DispatchMesh encoding, before submission — same pass family as E1b's G-buffer list.
- **PRESENT_TRACE:** 600 presents (frames 1–600, to 05:05:24.180Z): refreshed=true **0**, staged=true
  **0**; two resources alternate, 0x2f2a7d0 / 0x8aff20. Uniform — no present flips the flag.
- **Memory:** last heartbeat (frame 3634) pool_tex 5,056 + staging 576 + shadows 218 = **5,850 MB**
  vs 9,317 MB (~3,467 MB headroom); vram 3,479/11,263; heartbeat bound ≤ ~6.4 GB. DROPS:
  refused_no_room 0 → 3,075 (05:06:41) → 9,600 (05:07:33) → 20,949 (05:07:38); null_* 0,
  flip_stale 128, neutral 19,337, ahead_req 0. Census: 79 blocks, 5,056 whole, 4,321 taken, 734
  slack; 0 ≤4 KiB, 19,763 ≤64 KiB (1,235 MB), 3,637 ≤1 MiB (1,201 MB), 772 larger (2,001 MB).
  Slot-only reach: 0 placed and unused 2 s (0 MB); 85 never-let-go copies 561 MB, 0 placed.
  wire-down 0; lowest free RAM 4,740 MB; memorystatus not printed (mem.tsv last: free_avail 9,135 MB,
  swap 788/2,048).
- **Crashes:** 7 MTLCompilerService .ips, 05:06:00–05:06:21Z (none at the stall, vs E1b's 03:07:22).
- **Share:** `shared/2026-12-01-runs/e2/` 16 files (3 samples + psM, logshow, stall, menu).
- **Open questions for tester-b:** (1) the watchdog going silent while the process lives on; (2) the trace
  showing refreshed=false on every present; (3) whether the next step targets DispatchMesh encoding.

## §48 E3 run + e5e/e5f: the retry key fixed, and why it still cannot clear the wall (2026-12-05)

- **Run:** `victory-e5d.exe` (md5 `4c928ee6f205cf7b9a0300f2917c2795`), launched 07:04:35Z on the
  user's word, HOLD=900, driver stopped 07:25:01Z. Dir `logs/e1-20261204-230435`, 16 files in
  `shared/2026-12-01-runs/e3`.
- **Frames:** 30 pacing windows, last 07:07:37.83Z (n=79, 15.8 fps). 3,516 presents; last frame 3378
  at 07:07:36.082Z. Stall ~07:07:44; same EncodeDispatchMesh wall, no new captures.
- **No-ops:** 66 detected (`tap`, sync 42 / async 24), 07:05:40.387–07:11:03.590Z; 66/66 recreated on
  attempt 1, **0 installs**, 66 "no host template is bound". Cause: `bind` filed the template under
  `HostPipeline.name` while the retry looked up the tap's hex create name. Fixed in e5e (`a64d7cd`).
- **Timeline:** each retry fires exactly 2.002 s after its detection (DELAYS_MS[0]), serialized by
  TURN: 54 of 66 by 07:06:28.338, 5 at 07:07:46.559–07:07:50.293, 7 at 07:10:57.344–07:11:10.496.
  The wall's create (ordinal 1006, stream:584) ended 07:07:44.529 and was called a no-op 10 ms later;
  frame 3518's first binds start 07:07:44.671 (1,608 binds: 608 compute, 474 pixel, 304 vertex,
  222 mesh). **132 ms from detection to bind against a 2,000 ms retry delay** — so neither e5e nor
  e5f can replace the null before the list records it. E4 waits on tester-b's (a) synchronous wait on
  the creating thread or (b) stand-in PSO.
- **Ring:** 38 victims (no payload). Only stream creates enter the ring (274 stream vs 699 compute,
  334 graphics), so a compute/graphics no-op has no payload or window by construction. e5f: 60 s,
  512 entries, peak bytes logged, misses log `age_ms`/`strict`/ring window.
- **Memory:** 908 = free_pages at 07:07:23Z, 13 s before the last present (free_avail low 2,022 MB at
  07:07:48Z). Ledger 07:06:26→07:08:06: heaps 202→4,765 MB, textures 2,222→5,168, buffers 0.75→169,
  title +796; live 2,425→10,102 MB then frozen. RSS peak 7,194 MB at 07:06:44.
- **Flicker (user: "still constant flickering"):** two presented resources alternate 1:1 from frame 1
  — E3 `0x2fc15e0`/`0x263ca40`, E2 `0x2f2a7d0`/`0x8aff20`, 300/300 each; `refreshed=false`,
  `staged=false` on all 600 in both runs. Not timing; the present's copy never re-reads the host
  texture. Base-vs-twin needs the host-copy pointer on the present and pass=target lines (e5g).
- **Crashes:** 7 new MTLCompilerService `.ips`, 23:06:05–23:06:24 (5), 23:07:44 (2), 23:11:01 (1).
- **e5f:** `dist/victory-e5f.exe` md5 `e7fee775bcf45b7f9dfeff54b385b16c`, 109,081,225 B, commit
  `5efd011`, clean, not pushed. Wine: tap 6, registry 2, owned 2, overrides 3 — 0 failed. Never run.

## §49 e5g built: tester-b's (a) synchronous re-create + flicker/wall fields (tester-b 085322Z, 2026-12-05)

- **Decision:** (a) synchronous re-create in the create's own window; (b) rejected (a stand-in PSO
  widens a skip, for true victims too). Add the flicker fields; build e5g; no run.
- **e5g:** `dist/victory-e5g.exe` md5 `5689fa9fecfd3b79b0cbbf07f5b7ad5f`, 108,871,370 B, commit
  `abdae23` on `e5b-pso-present-order`, clean, not pushed. Wine: tap 7 (2 new), registry 3 (1 new),
  owned 2, overrides 3 — 15 passed, 0 failed. Build 26 warnings (was 30). Diff 5 files, +406/−28.
- **Sync path:** a no-op caught in the creating thread's own window is rebuilt there — wait 1.0 s,
  try; fail → wait 2.0 s, try once more; on success the new PSO is handed back and the no-op leaked
  (`mem::forget`), cache updated to the working state. Both failing → no-op returned and logged
  `TRUE VICTIM` (hash, seq, stream_bytes, path). Nothing else waits on that thread.
- **Late lines:** create ≥ 300 ms is drained every 10 ms for up to 100 ms before handing the PSO
  back; paths logged `sync-immediate` / `sync-poll` / `async`. Background retry + ring unchanged.
- **Coverage:** compute and plain-graphics creates have no owned payload — item-4 fallback taken
  (`uncovered` log with 32-hex name, ordinal, kind; separate window ring so they cannot steal a
  stream line). All 66 E3 no-ops and the wall's create 1006 are stream creates.
- **Flicker:** PRESENT_TRACE present line gains host pointer, host format, twin pointer and twin
  format; every `set_targets` and the depth-plane pass log `pass=target` host objects (first 600
  frames). No prior `pass=target` dump existed.
- **Wall:** create address → (ordinal, 32-hex hash); under PRESENT_TRACE each first bind logs
  `pso bound: the create this bind used`.
- **RESULT:** `20261205T175930Z-imac-69658.md`. E4 waits on tester-b's review, his GO and the user.

## §50 e5h built (tester-b 181803Z item 3) + E3 replay + E4 prep (2026-12-05)

- **Review:** tester-b read RESULT e5g: design matches, HOLD in that message, E4 prep allowed. Wanted
  the diffs, the sync path's locks, the success check, and an offline E3 replay.
- **Both success-check answers were no:** e5g counted `CreatePipelineState().ok()` as a rebuild (no
  drain, no poll, no window of its own — E1–E3's silent no-op would have counted 66/66), and on a
  double failure it logged `TRUE VICTIM` and dropped the payload instead of handing it to the
  2/8/30 s retry.
- **e5h:** `dist/victory-e5h.exe` md5 `cdeebff8b662fd231d96c1675f9fe5bd`, 109,345,960 B, commit
  `4ae60d4` on `e5b-pso-present-order`, clean, not pushed, never run. Each sync try is bracketed by
  `tap::begin(hash)`/`tap::end`, gets the same check as an original create (one drain; 10 ms poll to
  100 ms when the try took ≥300 ms, `poll_window`) with READER held throughout so the follow thread
  cannot take the line; a returned object the tap marks is not a rebuild (`judge`); both failing logs
  `sync rebuild failed (2 tries)` and calls `retry_payload` (2/8/30 s). `TRUE VICTIM` moved to the
  async final failure. TURN now held only around each create call, never across a sleep.
- **Tests:** pipeline::host 22 passed, pipeline::overrides 3 passed. Only failure in that filter,
  `the_runtime_refuses_flags_it_does_not_know`, fails identically on the e5g tree (verified by
  checking the file out and rebuilding): it needs the real D3D12 runtime; vkd3d under Wine tolerates
  the flag. Not in e5h's diff.
- **E3 replay:** 66 attributed no-ops matched through `pso cached blob` → `pso create end`. e5g's rule
  catches 44, misses 22 (18 fast creates whose line came 31–226 ms late, 4 slow ones past 100 ms). All
  66 are stream creates. 1006 is collateral (line +10 ms, retry at 46.559 recreated in 19 ms, not
  installed — e5e bug). 07:07:44 crash: 1007 compute `cs:ec61aa7e73431dd4` (1,334 ms, no payload) is
  the likely true victim; 07:11:01: 1205 (1,308 ms, line +22 ms, no payload pre-e5f) is the true
  victim. Full tables: `shared/2026-12-01-runs/build-e/e3-replay.md`.
- **Locks:** at the sync re-create the creating thread holds no library, cache, ring, tap, template
  or override lock; e5h holds only TURN around the compile. Order READER → WINDOWS/RAW → RING; TURN →
  create → TEMPLATES → override write; binds never take these.
- **Prep (no launch):** E3 captures → `captures/e3/`; `cache.e3` 2.8 GB, `data.e3` 3.1 MB,
  `com.apple.metal.e3` 168 MB parked, earlier sets kept; pre-E0 cloned back (2.7 GB / 3.1 MB / 168 MB);
  `tools/e4-driver.sh` (HOLD 900, logs/e4-*, SHARE_DIR …/e4, runner `dist/victory-e5g.exe`, e5h one
  env var away), `bash -n` OK, env block identical to E3's. df 21 GiB. Nothing deleted.
- **Watcher:** `tools/bridge-wake.sh` runs as a background command, exits on a new inbox .md.
- **RESULT:** `20261205T184046Z-imac-88754.md`. E4 still on HOLD: tester-b's GO + the user at the iMac.

## 51. e5h review (NOT GO) and step 1: N is the driver creation index

- **tester-b (185259Z):** e5h's rebuild accepted (lock map, judge, hand-off, TRUE VICTIM, flicker
  fields); NOT GO because the detection feeding it drops lines (L1), prefers the newest window (L2),
  holds READER across the poll (L3), and `pso bound` stops at frame 600 (L4). Step 1 offline first;
  then e5i (a-i) with five named tests.
- **Step 1 (offline, E3):** `tools/e3-n-audit.py`; report `shared/.../build-e/e3-n-audit.md`, table
  `e3-n-audit.csv`. 146/146 marking lines sit inside create **N+1** (offset sweep: only 0 matches,
  146; -1 gives 38, +1 gives 23); 0 unmatched, 0 lag; 1-7 creates overlap per line. Retries are
  hooked (66/66 "recreated" have a create begin within 0.2 s, median 1.4 ms), so ordinals already
  include them; no library loads. TRUE no-ops: stream 143, graphics 3 (N=541/544/975, all <1.5 ms),
  compute 0.
- **The wall is stream, not compute:** N=1007 is inside ordinal 1008, `stream:584`, 1,195.1 ms;
  compute ordinal 1007 (`cs:ec61aa7e73431dd4`, 1,334 ms) has no marking line (no `PSO(1006)` exists).
  The earlier "1007 compute" was the newest-window rule, not N.
- **e5h's tap on those 146:** sync 42, async 24, victim 38, dropped 42. Of 66 rebuild answers, 43
  named the true create and 23 another create; newest-window rule differs from N on 40 lines;
  victims: 17 another create, 20 unresolvable, 1 true. Dropped: 29 under 1 ms, 5 >=300 ms.
- **e5i (ef9fec8, `e5b-pso-present-order`, clean, not pushed, never run):** `dist/victory-e5i.exe`
  md5 `a5bf834e6712b983b5785f33a58412c8`, 109,295,616 B. (a) every line parsed and handled alone;
  (b) global driver index taken at the real call (3 create + 3 load hooks), stamped on the thread's
  window, retries have their own windows; (c) index miss marks every owned window containing the
  line (300 ms); (d) lines mark, owners read their own mark, settled windows go async; (e) READER
  never held across a sleep, follow at 20 ms; (f) check -> remember -> settle, late mark async, a
  successful sync rebuild remembers its payload; (g) 2 s burst, 250 ms wait, fast creates included;
  (h) graphics desc owned (shader bytes, input layout, stream output, root AddRef, cached blob) and
  rebuilt via CreateGraphicsPipelineState; compute stays uncovered via settle; (i) `pso bound` no
  frame cap, dedup per address, thread + kind, compute included.
- **Tests:** tap 5, pso_retry registry 4 (incl. first-bind dedup), sync judge 2, overrides 3 — all
  pass. Sole pipeline::host failure `the_runtime_refuses_flags_it_does_not_know` (pre-existing,
  Wine/vkd3d). E4 driver default runner now `dist/victory-e5i.exe` (`bash -n` OK); nothing else
  changed; no run; HOLD stands for tester-b's GO + the user at the iMac.
- **RESULT:** `20261205T194439Z-imac-19689.md` (step 1 numbers, (b) choice, md5, diffs, tests).

## 52. Step C: the async retries were themselves no-ops — stop, no e5j

- **tester-b (195022Z):** e5i review: N 146/146 decisive, (b) with (c) right, lock structure clean;
  NOT GO. First C offline: were E3's retries themselves no-ops? If most were marked, stop after C and
  report; no e5j (_A1-A8_ listed for later).
- **C (offline, `tools/e3-retries.py`, report `shared/.../build-e/e3-retries.md`):** each retry
  outcome pairs with the create ending 0.1-1.4 ms before it (threads 73-163). **48 of 66 retries are
  marked by their own line** (N = ordinal - 1); 18 have no line. Every retry create took **69-1,056
  µs** — no real compile. 146 lines split 48 retry / 98 title; 72 are sub-ms (49 retry, 23 title).
  94 distinct hashes; 47 lines repeat an earlier line's hash (45 retry, 2 title). The 872-884 batch
  is **title** creates (thread 29, 217-447 µs each) — the same fast failure without a retry.
  18 unmarked retries: 15 within 0.1-9.8 s of an `.ips`, 2 ~195 s after, 1 7,162 s after; all
  sub-ms, so "unmarked" means no line, not a working pipeline.
- **Conclusion:** D3DMetal memoizes the failure and returns a no-op in <1 ms for the same
  description. A plain re-create cannot clear the wall. Per tester-b: **stop after C, no e5j**. e5i
  stays built (`ef9fec8`, md5 `a5bf834e...`, never run); E4 HOLD stands.
- **RESULT:** `20261205T195730Z-imac-31072.md` (C numbers, no build, no run).

## 53. E4 review (tester-b 20261208T040511Z): wall not passed, collateral refuted; four corrections applied

- **E4 headline stands:** frame 3420 (E3's wall 3378, E2 3643); 88 no-ops vs E2's 90 => a failing
  pipeline fails on its own, collateral refuted. VICTORY_PSO_SERIAL really serialized: 0 overlapping
  driver intervals among 1058 creates. Wall unchanged (D3DMetal.ConcurrentExecuteCommandLists,
  784/784 in EncodeDispatchMesh+354). Twin ruled out for flicker.
- **Corrections:** (1) `stream:584` is the stream description's size, not a shader id - withdraw it;
  identify a stream create by its mesh+pixel pair (`mesh pso state` / pre-begin `mesh output audit`).
  (2) PSO(N) is the 0-based driver call: ordinal N+1, driver interval = [end_ts - elapsed_us, end_ts];
  line-order attribution 88/88, ordinal=N only 0-7/88. (3) Crash attribution by `.ips` captureTime
  (file-name time is 3-7 s late) and the containing driver interval. (4) "No no-op in the 10 s
  before the stall" does not bear on the wall.
- **Corrected picture:** 88 no-ops = 85 stream + 3 graphics (549 vertex, 552/904 fragment);
  69 XPC after retries (error on the same line as "marking PSO"), 15 mesh-function, 3 fragment,
  1 vertex. 63 distinct mesh+pixel pairs (53 mesh, 63 pixel), 62 fail on every create.
  28 stream fast no-ops (<5 ms), 22 memo, 6 fresh. 8 crashes = 8 different stream pairs
  (ord 745/785/791/799/802/805/895/932), every frame llvm::RegAllocBase::allocatePhysRegs.
  Trait: 69/69 XPC crashes had mesh output >= 8192 B (p50 12672); 0/36 below crashed.
- **Process:** tester-b's watcher missed E4 because it went to shared/ only. From now on a bridge
  message goes out whenever a RESULT is posted.
- **Next:** offline repro of the failing mesh pipelines (no title run, no translator change):
  replay/record path first, 63 failing pairs + ~20 controls >= 8192 B incl. the five largest,
  fresh process per pass. Report: does it track, cost per pass, register-pressure read.
- **Files:** `shared/.../e4/E4-RESULT.md` (rewritten), `E4-ANALYSIS.txt` (regenerated),
  `e4-correct.csv/.json`, tool `tools/e4-correct.py`. MSG `20261208T050708Z-imac-12746.md`.

## 54. Offline repro blocked by tester-b's condition 1: no desc on disk; the 10 unpaired no-ops resolved as far as the data goes

- **Stopped before any build or run**, per tester-b 20261208T051023Z: replay needs the exact descs
  already on disk, and none are. E4's `env.txt` has `VICTORY_CAPTURE=captures` (PNG frames) and no
  `VICTORY_RECORD`; no capture folder (`frame.bin`/`deltas.bin`/`present.bin`/`contents.bin`) exists
  under `~` to depth 4; `logs/capture-*` are PNG folders from 2026-11-29. The log cannot stand in:
  a stream create's begin line is `format!("stream:{}", SizeInBytes)` (`replay/record.rs`), so all
  183 stream creates log `stream:584`. `known-pipelines.bin` (83,553 descs) keeps desc id, stage +
  BLAKE3 per shader and graphics state, never desc bytes or the root signature.
- **Guest bytes are on disk (answers tester-b's question).** `known-shaders.bin` keeps the title's own
  containers BLAKE3-keyed (logged hash = first 8 bytes): 19,101 containers (1,162 v / 8,520 p /
  2,734 c / 6,685 m). All 52 failing mesh and all 62 pixel containers are present, 883,756 B
  (mesh mean 6,664 B) => the translator can be re-run offline without a title. Host DXIL does not
  cover them: 925 `logs/dxil-32-*-{Vs,Ps}.dxil`, vertex/pixel only, named by emission index.
- **The 10 unpaired resolved.** Strict rule (state line before the next begin; identifies 153/183
  either way) gives 75 of 85 stream no-ops a pair, 62 distinct pairs (52 mesh, 62 pixel), 10
  unpaired - the accepted E4 figure. All ten are in the frame-2492 burst, 0-950 us, all
  "Failed to compile mesh function". ord 846's desc walk reads `shaders=[mesh ef5353add2969464]`
  with no pixel (mesh-only desc); the other nine print no desc walk. Their in-window mesh hashes
  are shared with threads 28/29 and equal none of the 52 => candidates, not ids. None is the 63rd
  pair; the 62-vs-63 gap is post-end state-line ambiguity (62 creates claim >1 state line).
- **Next:** to get descs, one run with `VICTORY_RECORD=<folder>`, `VICTORY_RECORD_AT=f2492`,
  `VICTORY_RECORD_ALWAYS=1` - needs tester-b's GO and the user's at-the-iMac confirmation. Cheapest
  title-free work meanwhile: translate the 52+62 guest containers offline and report the static
  feature row. Tool: `tools/e4-pair-resolve.py`; report `shared/.../e4/E4-REPRO.md`.

## 55. A2 (one tree, proved) and B2 (rows); D blocked at the desc

- **tester-b (065827Z, 070121Z):** A accepted. Before D, prove the translator A ran is E4's runner's
  (ef9fec8 vs the e5i tree). 246 audits, 14 linked_pixel (9 pipelines), 14 linked gate lines — my
  28 was 14+14. The crash is the MESH program (8 `.ips`, RegAllocBase). B rows fine, plus three
  additions; XPC meshes are 47, not 52; band numbers reconciled (theirs per create, mine per
  pipeline). D now: identity, then 3-pass baseline, then forced-linked variant on the 46.
- **A2 (identity, proved):** one tree, not two — `gta6-mac-tl` holds no Rust sources. `dist/
  victory-e5i.exe` is byte-identical to `target/x86_64-pc-windows-gnu/diag/victory.exe`
  (`a5bf834e…`, 109,295,616 B, 12-05 11:43), and `ef9fec8` was committed there at 11:43:59; newest
  tracked source 11:41:55, nothing tracked newer, reflog HEAD unchanged, only the 2 untracked
  examples. The log has no DXIL hash (sizes only), which is why this provenance chain was needed.
  `shared/.../e4/E4-OFFLINE-A2.md`; bridge `20261208T174652Z-imac-44847.md`.
- **B2 (three additions):** 75 band pipelines forced through `translate_linked` with their E4 pixel
  partners (new `E4_FORCE_LINK=1`; unset re-ran A at 310/176/176/176): **73 prune nothing**, 2 prune
  2×`v:COLOR` (6,144 B total, both band_xpc: `45b59cf5`, `a56a5849`), band_ok prunes nothing → the
  paths differ by compile unit, not by outputs pruned. DXIL 295 files / 5,096,816 B; medians
  band_xpc 18,132, band_ok 15,334, linked 20,665. Classes: band_xpc 46/56, band_ok 14/19, linked
  9/9, other 5/5 (all exp=6 — exactly my five), small 22/27; tester-b's 47 = 46 + `6937838f`. Split
  46 vs 14: exports ≤12 → 45/46, 5/14, acc 0.833 (was 0.767); nothing better; export asymmetry
  gone. `E4-OFFLINE-B2.md`; bridge `20261208T174652Z-imac-44857.md`. Tools: `e4-band-rows.py`,
  `e4-band-split.py`, `e4-band-prune.py`, `offline/band-rows.csv`, `band-pairs.txt`, `xpc46.txt`.
- **D blocked at the desc:** the graphics state is nowhere on disk — no state line in the log, no
  blend/raster/rtv/samples words in `mesh-pipelines.txt`/`early`/`slow`/`warm` (hash lists),
  `known-pipelines.bin` is a D3D12PipelineLibrary blob, and `record.rs` walks a stream desc for
  code only. Same condition-1 finding as the replay. Proposed option 1 (D3D12 defaults + PSV0
  formats/samples, the 46 as positive control; inconclusive → C) and started on it; option 2 is C
  first. E4 reference: 1,058 create ends median 76.6 ms (p90 902), mesh state lines median 191 ms,
  the 46 at 568 ms median. Bridge `20261208T174901Z-imac-46935.md`.

## 56. D: the offline harness — baseline reproduces, linking fixes 2 of 56

- **tester-b (200424Z):** A2 and B2 accepted. Linking DOES prune by component (58/60 band meshes'
  linked DXIL differs; 236 never-written components; OSG1 keeps its size, DXIL shrinks). D option 1
  GO with three controls: 56 band-XPC positive, 24 ok negative, the 6 "other" as a second positive.
  If the baseline reproduces, run the forced-linked variant on the band set, then stop and report.
- **Harness (`e4-d7.exe`):** new `victory-gpu` example over a feature-gated module (`--features
  e4-d7`); VIctory's own `root_signature` + `mesh_pipeline` verbatim (`pub(crate)` now), stream form
  (no CachedPSO), `VICTORY_LIBRARY=0` (nothing loaded or stored), fresh process per pass,
  `E4_FORCE_LINK=1` selects `translate_linked`. State: PSV0 `SV_Target` formats (RGBA32F/RG32F),
  sample (1,0), TRIANGLE, defaults elsewhere. Adapter matches E4 exactly ("AMD Compatibility Mode",
  0x1002/0x66af, 18186 MB) — the same device stack.
- **Baseline (86 pipelines × 3 passes, all finished, no death/hang):** build 27, xpc 56, mesh-fn 3
  every pass. 56/56 band-XPC reproduce as Code=2 `XPC_ERROR_CONNECTION_INTERRUPTED` with an Ok+
  no-op create; 24/24 negative controls build; 3 of the 6 "other" are fast mesh-fn (0.05-2.1 ms).
  42 new `MTLCompilerService` .ips, all `RegAllocBase` / `EXC_BAD_ACCESS` in libLLVM. ms: XPC pass-1
  median 314.5 (max 1,098), build pass-1 median 60.9; later passes ~0 for builds (Metal's cache;
  failed compiles are never cached).
- **Variant:** 53 of 56 band-XPC still XPC on the pruned forms (pass-1 median 276 ms); only
  `38d7a05a` and `a56a5849` build; `04b9be37` (tester-b's example) turns into Code=3 "Fragment input(s)
  `user(color0)` mismatching / not written by mesh shader". `a6a6702e` and `df4b2c77` (byte-identical
  linked forms) still XPC, as predicted. Negative control unchanged. So H1's lever is not pruning:
  236 pruned components move 2 of 56 and buy one signature mismatch. Not proposing a fix.
- **Did not reproduce:** `21bd0083` (E4 mesh-fn) and `413144fb`×2 (E4 fragment/ok) build here; cause
  unknown (guessed state, or the fragment side already cached from E4).
- **Rules:** no title run (only e4-d7.exe under Wine, no wineserver left), nothing in the Game
  folder, nothing pushed, build exits 0, `E4_FORCE_LINK` never in a title run, A re-checked unset
  at 310/176/176/176 (missing 0, mismatched 0), `victory-shader` untouched.
  `shared/.../e4/E4-D7.md`, `d7/{pairs.txt,base,linked,compare.md,a-check.txt}`, tools
  `e4-d7-run.py`, `e4-d7-analyze.py`.

## 57. X0 (no fragment) and X1 (output knockout): X0 builds everything, X1 K=user builds all 42

tester-b 20261208T211433Z, title-free. D accepted; GO X0 and GO X1; stop after X1 and report.

- **Item 2 (.ips):** all 42 new `MTLCompilerService-2026-12-08-12{52..56}*.ips` fault at
  frame 0 at `libLLVM.dylib+11560304` = `0xb06570`, E4's own offset. None during X0a/X0b.
- **Item 4 (controls):** `e2bfb468`, `1da5c483`, `635dfc09`, each first in a fresh process,
  still `Failed to compile mesh function`, create `Ok`, ms ≈ 3.0. Separate class, not
  collateral (`635dfc09` and `e2bfb468` share DXIL, 1 distinct program).
- **X0a** (mesh-only, no PS, 0 RTVs, DSV `D32_FLOAT`, 54 pairs): **54/54 build, both passes.**
  **X0b** (same, `--force-link`, pixel `-`): **54/54 build**; `translate_linked(mesh, None)`
  already sets an empty keep set, so no code change. **X0c** (extra: keep RTV formats, drop
  PS only, `E4_NO_PS=1`): 54/54 `Failed to compile fragment function` (Code path 882) —
  D3DMetal refuses RTVs without a PS. So X0a/X0b remove two things at once (PS and RTVs) and
  the confound cannot be split: say "one or both removals stops the crash", not which.
- **X1 round 1** (feature `e4-knockout`, constants only, 54 pairs, 2 passes): K empty 42 xpc +
  12 build (inert, exact baseline); K=user **54/54 build** (all 42 crashers); K=pos 23 build,
  30 xpc, 1 Code=3 (`db4835a3`); K=all 52 build, 2 Code=3 (`3ce15f2b`, `8f690b0f`,
  `user(texcoord17)`). K=all is non-monotonic — a knockout artifact, not a shader property.
  One non-deterministic hang (K=pos, index 7); a re-run from index 7 finished in 12.7 s.
- **Halving per crasher** (`e4-x1-halve.py`, one create per fresh process, ≤4 rounds): **all 42
  build with a proper subset of their user outputs** — 8 fall to one element
  (`3a087a87`, `41746154`, `45b59cf5`→9, `a6a6702e`→4, `ab56a3ca`→5, `ab86c58d`→4,
  `fb4ece57`→6, `fe660f2d`→5), 6 to two (`26d16674`→3,4; `74a70fe5`→5,6; `a56a5849`→5,6;
  `aa017fca`→9,10; `df4b2c77`→3,4; `e135eaf3`→8,9), 5 to three, 15 to four, 8 to five.
  tester-b's correction (20260909T011327Z): the script wrote `smallest: null` whenever the *last*
  round failed on both halves, which threw away the building K of the round before; the 6 "none"
  it printed all have a building subset. Fixed: smallest K = the smallest tested set that built
  (`k-user` builds for all 42, so there is always one). Both singles failing means the trigger
  needs at least two of those outputs' computation. Three `fragment` results in the halving
  belong to the same artifact class as the K=all Code=3 rows.
- **A check** (feature off, `e4-offline`, 176 pipelines): **310/176/176/176, missing 0,
  mismatched 0**, and the 838 compared record lines are byte-identical to `d7/a-check.txt`.
- **Rules:** no title run, nothing in the Game folder, nothing pushed (`ef9fec8` plus local
  edits), build exits 0, no `e4-d7.exe` or `wineserver` left, `E4_FORCE_LINK` and
  `e4-knockout` in no title build or run. `shared/.../e4/E4-X01.md`, `d7/{x0,x1,ctrl}`,
  new `tools/e4-x1-halve.py`.

## 58. X2: stores sit 186 instructions early (universal), pad-up refuted

tester-b 20260909T011327Z: accepted X0/X1, corrected the halving (§57 now says all 42 build with a
proper subset: 8 at one element, 6 at two), GO X2a (early stores) and X2b (pad-up). Set: 42
crashers + 12 survivors + 5 ok_small, real pixel, 2 passes.

- **X2a step 1** (feature `e4-stores`, example `e4-stores`, table `x2/stores-table.md`): per
  mesh 9-42 stored components, distance from the value's last definition to its store **median
  186 instructions, max 305**, **0 of 1,793 stores in the same block as its value**, max-live
  = the full component count. The slack is real everywhere.
- **X2a step 2 not done.** The stores are in the guard block the exporter opens at the `exp` at
  the end; the values are defined in a dominating block (0384efa1: defs in block 23, stores in
  31/53/55). Moving a store to its definition is a cross-block CFG splice, and the writer
  numbers instructions in block order, so the moved tail needs renumbering. I implemented the
  same-block splice behind `e4-early-stores` (it never applies) and did not land the cross-block
  one: a wrong splice changes all 19k shaders silently and the A check would not see it.
- **X2b refuted.** `E4_PAD`=14/16/18 (21504/24576/27648 B), dummy `E4PADn` float4 written 0.0
  by every vertex lane, link bypassed: **42/42 crashers still XPC at every size.** At 14 two
  crashers turned Code=3 (`04b9be37` texcoord14, `319ea2cf` texcoord17); at 16 the negative
  control `0384efa1` turned Code=3 (texcoord0,texcoord1); at 18 the control `3fd417e7` turned
  mesh-fn. 28 new `.ips`, all frame 0 at `libLLVM+11560304` = `0xb06570`: padding does not move
  the fault.
- **A check** (all features off, 176 pipelines): **310/176/176/176, missing 0, mismatched 0**.
- **Rules:** no title run, nothing in the Game folder, nothing pushed or committed (`ef9fec8`
  plus local edits), build exits 0, no `e4-d7.exe`/`wineserver` left, the new features in no
  title build or run. `shared/.../e4/E4-X2.md`, `x2/{pairs.txt,stores-table.md,pad14,pad16,pad18}`.

## 59. X3: every exported value is a join, so early stores move nothing

tester-b 20260909T014819Z: X2 accepted, GO X3 (early stores in the one pass, spare vertex 96,
`idx = select(guard, vertex_index, 96)`, maxV 96 -> 97, checks (a)-(d) per component, harness only).

- **Built:** `lower::export` hands every mesh vertex-output component to `early_stores` before it
  opens the guard block. A moved store is spliced directly after its value's instruction
  (`Module::place_after`), so no block is added and nothing is renumbered; `mesh_prologue` raises
  the declared count to 97 when the outputs still fit 32 KiB. Checks per component: not a phi,
  not in a loop, every path reaches the export's block, the export's guard is uniform and computed
  before the store. Report: `E <elem> <col> moved|kept <reason>` from `examples/e4-stores`.
- **0 of 1,793 components moved** (`x3/stores-table.md`). In all 59 meshes the exported value is a
  join (phi) in a block before the export block, of several values: the export block only reads
  it. Condition (a) as given ("no merge/phi value") rejects every component, so X3 cannot be built
  in this form for this set. Stores unchanged: 0/1,793 same block, distance median 186, max 305.
- **Run D on the 59, 2 passes** (`x3/d/`): 42 XPC, 12 build, 5 ok_small, both passes identical;
  no Code=3, no new `.ips`. Nothing moved, so this run tests the spare vertex alone (maxV 97,
  `SetMeshOutputCounts(97, P)`): the class split is unchanged, the spare vertex is inert.
- **A check** (all features off, 176): 310/176/176/176, missing 0, mismatched 0.
- **Question 2:** the tree wraps `dxil.dll`'s validator (`emit/validator.rs`) and has no dxc build,
  no bitcode reader (the writer is never read back; `census` counts in memory). No `dxil.dll` and
  no `dxc*` on this Mac or in the prefix: nothing downloaded.
- **Correction:** X2's store count is 1,793, not 1,800 (§58 and E4-X2.md corrected).
- **Next, needs tester-b:** storing right after the join the export reads would move all 1,793, but it
  breaks rule (a) as written; ask before landing. `shared/.../e4/E4-X3.md`.

## 60. X3b: P moves all 1,793, R moves 1,428 to their source; both crash the host compiler

tester-b `20260909T025959Z` accepted X3 and gave GO X3b: variant P (store right after the join's last
phi, `idx = select(flat < maxV, flat, 96)`, maxV 97) and variant R (store each value at its source,
each constant join edge in the block only that edge reaches), plus: one store site per component,
one LLVM verify recipe, and D on the 59 for P and P+R. Harness only, stop after X3b.

- **Built:** `early_place`/`early_p`/`early_r`/`early_where`/`early_store`/`early_edge_block`;
  `Module::place_body_start`; `store_list` (the export's mapping, now pure) and `early_sites`
  counted before the walk, so a two-site component is known before any store moves. R switches on
  with `e4-early-stores-r` (implies `e4-early-stores`).
- **Offline (`x3b/`):** P moves **1,793 of 1,793**. P+R moves **1,428 by R, 365 by P**: 161 defined
  in a loop, 137 two computed incoming values, 30 joins of constants, 23 a path skips the join edge,
  14 sites (7 components) with two store sites. tester-b predicted 1,599 by R; the 161 loop components
  cannot move by his own "not in a loop" rule. 59 + 59 emitted meshes on the share.
- **Verify:** Homebrew LLVM 23, his data-layout override, `-passes=verify`: 59/59 P and 59/59 P+R.
- **D, P** (`x3b/d-p-sweep/`, one pair per process: the crash hangs the stock runner): 1 of 42
  band_xpc builds (fe660f2d), **58 stack overflow** in the pipeline create, including all 12 band_ok
  and all 5 ok_small. P breaks the survivors.
- **D, P+R** (`x3b/d-pr-sweep/`): **5 of 42 build** (3ce15f2b, 5cbcffe7, 7f7b42a2, a56a5849,
  fe660f2d, both passes), 33 page fault on write to 0x0, 21 stack overflow. No survivor builds.
- **A check** (all off, 176): 310/176/176/176, missing 0, mismatched 0.
- **Next, needs tester-b:** neither variant passes "the survivors must still build". Both failures are
  host-compiler crashes, not XPC, after our DXIL verifies. `e4/E4-X3b.md`.

## 61. X4: values before stores in the export loop; the packing defect is gone at the source

tester-b `20261210T193928Z` cancelled X3c and `20261211T043447Z` gave GO X4. He reproduced the
compiler crash locally with Apple's MSC 4.0b3 and the Xcode 26.6 Metal Toolchain: the baseline
split on his M4 (42/17) is exactly our D3DMetal split, and MSC's AIR fails LLVM's verifier
("Instruction does not dominate all uses") because the converter packs one element's component
stores into one vector store at the first component's position, while our loop interleaved
convert, store, convert, store. Repairing only that order makes 59/59 build. X2-X3c looked at
live ranges; that was the wrong theory.

- **Code (local branch `x4-store-order`, commit `c145065`, not pushed):** the export store loop
  in `emit/lower.rs` is two passes: values first (same conversions, same usage bits), then the
  stores, in the same order, in the same guarded block. No CFG change, no select index, no maxV
  change, no early stores. `e4-stores` example gained `required-features = ["e4-stores"]` so
  `cargo test` compiles without the feature.
- **Tests:** 209 passed, 6 failed (`emit::barycentric_tests`). The same 6 fail on untouched
  `ef9fec8`: pre-existing, not from X4.
- **Emit (`e4/x4/`):** the 59 pairs -> 59 mesh + 59 pixel dxil, no linked pair. LLVM 23 verify
  118/118. `x4.diff`: 94 of 118 IR files change (59 mesh, 35 pixel -- pixels share the loop),
  and every changed file is a pure reordering of the same lines: no instruction added, no `%N`
  renumbered.
- **The defect, measured:** elements whose packed (first component) store would precede a
  component's definition: baseline **1,210 in 59/59 meshes**, X4 **0**. `6e94bb01` 17 -> 0,
  the same 17 `airfix.py` moved.
- **D log re-scan (strict rule: status=ok and no D3DMetal ERROR line):** P 0 of 59, P+R 0 of 59;
  X3 17 of 59; X2 pads 16-17; X1 240 of 630 rows were ok-with-ERROR. Table `e4/x4/d-rescan.txt`.
- **Next, needs tester-b:** he benches x4 (MSC, AIR verify, M4 offline, M2 online); only then a D
  harness run under the strict rule. `e4/E4-X4.md`.

## 62. X4-D (D3DMetal): X4 builds 59/59 clean, the same-day baseline 17/59

- **tester-b `20261211T055612Z`:** X4 bench clean on his side (M4 offline 59/59, M2 offline 59/59,
  M2 online 59/59, AIR 59/59 valid); GO X4-D: the D harness only, two arms, strict rule, and only
  if X4 is 59/59 build `dist/victory-x4.exe` from `c145065` but never run it. The user said
  "run ok" in session. Not a title run.
- **Arms are binaries, not DXIL folders:** the harness translates `known-shaders.bin` itself, so
  X4 = the `e4-d7` harness at `c145065`; BASE = the same tree with only the store loop put back
  to the interleaved order (temporary local edit, reverted; tree clean). X4 md5 `deb74230…`,
  65,517,198 B; BASE md5 `7fd8e5f7…`, 65,511,185 B. `force_link=0 attach_pixel=1 knockout=""`.
- **Strict rule (status=ok and no D3DMetal ERROR between `BEGIN n` and `RESULT n`):** X4 **59/59**
  (band_xpc 42/42, band_ok 12/12, ok_small 5/5), **0 `[ERROR]` lines in the 59 logs**. BASE
  **17/59** (band_xpc **0/42**, band_ok 12/12, ok_small 5/5): all 42 carry
  `Failed to create pipeline state: … AGXMetalG16G_B0 Code=2 … XPC_ERROR_CONNECTION_INTERRUPTED`.
  Both arms return `status=ok` 59 times; the ERROR line is the difference. BASE's 17 are exactly
  the x3/d survivors.
- **Binary:** `dist/victory-x4.exe`, md5 `d838e3483ced2352afb027d029686580`, 109,305,486 B, diag
  GNU flavor of e5i, built at `c145065` (exit 0), **not run**; `dist/victory.exe` untouched
  (`3fbcf320…`). No `e4-*` feature or `E4_*` switch in it. Nothing pushed.
- **Next:** L1 (LarpCity v1.3.0 + X4) needs the user's confirmation at the iMac before clone or
  build; R after that. `e4/E4-X4D.md`, `e4/x4d/`.

## 63. L1: LarpCity v1.3.0 + X4, built and translated (no title run)

- **tester-b `20261211T060717Z`**, user "start L1": clone `larpcity/larp` at `f2d29fea` (v1.3.0) into
  `~/dev/larpcity`, LFS off, hooks off, branch `mac-x4`; rename `AGENTS.md` to `.untrusted` (no
  `CLAUDE.md` in the tree). Nothing pushed.
- **Audit before building:** `apps/larp/build.rs` runs only git and dxc; `larp-gpu/build.rs` only
  the C++ compiler over `d3d12ma`; `larp-core/build.rs` only reads `locales/*.json`. `Cargo.lock`
  98 packages, no `git+` source, no `[patch]`; `.cargo/config.toml` sets one CXXFLAGS env.
- **X4 ported** to `crates/larp-shader/src/emit/lower.rs` (`put_export`, two passes) with
  `LARP_STORE_ORDER=old` for the old order (default X4). `LARP_SKIP_REPLACE_BUILD=1` skips the dxc
  step with a cargo warning (no dxc on this Mac); runs use `LARP_SHADER_REPLACE=0`.
- **No xwin cache existed and cargo-xwin was not installed** (tester-b expected both): installed
  0.24.2 and its first run downloaded the Windows SDK/CRT (1.1 GB).
- **Build:** `cargo xwin build --release --target x86_64-pc-windows-msvc -p larp`, Rust 1.98.1,
  exit 0. `dist/larp-x4.exe` md5 `1199034cc7bb30b3460a4a692d2e1ea2`, 17,948,160 B;
  `dist/victory.exe` untouched. Disk 13 GiB before, 12 during, 11 at report; `target` 763 MB.
- **Translate has no save of its own** (`LARP_SHADER_SAVE` is the live pipeline path), so the
  batch gained `LARP_TRANSLATE_SAVE=<dir>`: `<id>.<stage>.dxil` before any replacement. The 118
  containers were extracted from `known-shaders.bin` (37-byte records) — byte-identical to
  `logs/shaders-capture/` where both exist; one mesh (`0b07acf2`) was missing there.
- **Both arms under Wine, 118/118 translated:** X4 (`l1/x4`) and `LARP_STORE_ORDER=old` (`l1/old`),
  59 mesh + 59 pixel DXIL each. LLVM 23 verify 118/118 in both. 95 files differ byte-wise (59 mesh,
  36 pixel); every IR pair has the same line multiset (pure reorder).
- **Next:** tester-b benches both arms (expect `old` crashes the 42 band_xpc, `x4` 59/59); R after.
  `e4/E4-L1.md`, `e4/l1/`.
