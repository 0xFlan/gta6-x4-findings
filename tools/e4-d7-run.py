#!/usr/bin/env python3
"""E4 D driver: the offline mesh-pipeline create harness under Wine/D3DMetal.

Runs `e4-d7.exe` once per pass over the whole pair list, resuming after a
process that died (a pass that stops short is restarted at the next index).
No title: only host D3D12 pipeline creates happen here.

  tools/e4-d7-run.py --pairs <pairs.txt> --out <dir> [--passes 3]
                     [--force-link] [--timeout 1800]

Environment it sets: VICTORY_LIBRARY=0 (no pipeline library: nothing is
loaded, nothing is stored), WINEPREFIX, the D3DMetal framework paths. It
leaves the title alone: no game folder, no runner.
"""
import argparse
import os
import signal
import subprocess
import sys
import time

PROJ = os.environ.get("E4_PROJ", os.path.expanduser("~/gta6-mac-tl"))
ENGINE = os.path.expanduser(
    "~/Library/Application Support/Highball/engines/x64-sikarugir10.0_6-r29"
)
WINE = f"{ENGINE}/engine/bin/wine"
FRAMEWORKS = f"{ENGINE}/frameworks"
EXE = f"{PROJ}/../VIctory-upstream/target/x86_64-pc-windows-gnu/diag/examples/e4-d7.exe"
BOOK = f"{PROJ}/cache/pipelines/known-shaders.bin"


def env(force_link, knockout=None, no_ps=False):
    e = dict(os.environ)
    e["WINEPREFIX"] = f"{PROJ}/prefix"
    e["WINEARCH"] = "win64"
    e["WINEDEBUG"] = "-all"
    e["WINEDLLOVERRIDES"] = "mscoree,mshtml=;d3d12=n,b;d3d11=n,b;d3d10core=n,b;dxgi=n,b"
    e["DYLD_FALLBACK_FRAMEWORK_PATH"] = (
        f"{FRAMEWORKS}:{ENGINE}/renderers/d3dmetal/external"
    )
    e["DYLD_FALLBACK_LIBRARY_PATH"] = (
        f"{FRAMEWORKS}:{FRAMEWORKS}/GStreamer.framework/Versions/1.0/lib:"
        f"{ENGINE}/lib:{ENGINE}/engine/lib"
    )
    for k in ("MTL_HUD_ENABLED", "MTL_HUD_LOG_ENABLED", "D3DM_MAX_FPS",
              "VICTORY_PSO_RETRY", "VICTORY_D3D12_DEBUG", "VICTORY_RECORD",
              "VICTORY_CAPTURE", "VICTORY_PRUNE_MESH", "E4_FORCE_LINK",
              "E4_KNOCKOUT", "E4_NO_PS"):
        e.pop(k, None)
    e["VICTORY_LIBRARY"] = "0"
    if force_link:
        e["E4_FORCE_LINK"] = "1"
    if knockout:
        e["E4_KNOCKOUT"] = knockout
    if no_ps:
        e["E4_NO_PS"] = "1"
    return e


def kill_wine():
    subprocess.run([f"{ENGINE}/engine/bin/wineserver", "-k"], env=env(False),
                   capture_output=True, timeout=60)


def run_pass(pairs, pairs_path, out_dir, pass_no, force_link, timeout,
             knockout=None, no_ps=False, first=0):
    """One process per pass, resumed at the next index after a death."""
    start = first
    n = len(pairs)
    while start < n:
        log = os.path.join(out_dir, f"pass{pass_no}-from{start}.log")
        cmd = [WINE, EXE, BOOK, os.path.abspath(pairs_path), str(pass_no), str(start)]
        began = time.time()
        with open(log, "wb") as f:
            proc = subprocess.Popen(cmd, cwd=out_dir,
                                    env=env(force_link, knockout, no_ps),
                                    stdout=f, stderr=subprocess.STDOUT,
                                    start_new_session=True)
            try:
                code = proc.wait(timeout=timeout)
                timed_out = False
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
                kill_wine()
                code, timed_out = "timeout", True
        wall = time.time() - began
        text = open(log, "rb").read().decode("utf-8", "replace")
        last = None
        for line in text.splitlines():
            if line.startswith("RESULT "):
                try:
                    last = int(line.split()[1])
                except (IndexError, ValueError):
                    pass
        done = any(line.startswith("END pass=") for line in text)
        print(f"  pass{pass_no} from={start} exit={code} wall={wall:.1f}s "
              f"last={last} ended={done} log={os.path.basename(log)}")
        if done or timed_out or last is None:
            return last, done, timed_out
        start = last + 1
    return last, True, False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--passes", type=int, default=3)
    ap.add_argument("--force-link", action="store_true")
    ap.add_argument("--knockout", default=None,
                    help="E4_KNOCKOUT set (needs a binary built with e4-knockout)")
    ap.add_argument("--no-ps", action="store_true",
                    help="keep the pixel partner's render targets, drop its program")
    ap.add_argument("--from", dest="from_", type=int, default=0,
                    help="start the first pass at this index (after a hang)")
    ap.add_argument("--timeout", type=int, default=1800)
    a = ap.parse_args()
    pairs = [l for l in open(a.pairs).read().splitlines() if l.strip()]
    os.makedirs(a.out, exist_ok=True)
    print(f"pairs={len(pairs)} passes={a.passes} force_link={a.force_link} "
          f"knockout={a.knockout!r} no_ps={a.no_ps} exe={EXE}")
    if not os.path.exists(EXE):
        sys.exit(f"no {EXE}")
    results = []
    for p in range(1, a.passes + 1):
        last, done, timed_out = run_pass(pairs, a.pairs, a.out, p, a.force_link,
                                         a.timeout, a.knockout, a.no_ps,
                                         a.from_ if p == 1 else 0)
        results.append((p, last, done, timed_out))
    bad = [r for r in results if not r[2]]
    print("passes:", results)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
