#!/usr/bin/env python3
"""E4 X4-D: run the D harness one pair per process for one arm.

usage: sweep.py <out dir> <e4-d7.exe> <pairs.txt> <pairs.tsv> [passes]

Each pair is its own process, killed at once on a stack overflow, a page fault,
or the END line. The strict rule: a pair builds only when RESULT status=ok AND
no D3DMetal ERROR line ("Failed to create pipeline state" or "Failed to
compile ... function") sits between its BEGIN n and its RESULT n.
"""
import importlib.util
import os
import signal
import subprocess
import sys
import time

RUN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "e4-d7-run.py")
spec = importlib.util.spec_from_file_location("e4run", RUN)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

out, exe, pairs_path, tsv_path = sys.argv[1:5]
passes = int(sys.argv[5]) if len(sys.argv) > 5 else 1
pairs = [l for l in open(pairs_path).read().splitlines() if l.strip()]
cls = {}
for line in open(tsv_path).read().splitlines():
    f = line.split("\t")
    if len(f) >= 4 and f[0].strip().isdigit():
        cls[f[1]] = f[3]
print("classes:", len(cls), flush=True)
os.makedirs(out, exist_ok=True)
env = m.env(False)
wineserver = f"{m.ENGINE}/engine/bin/wineserver"
ERR_MARKS = ("Failed to create pipeline state", "Failed to compile")


def kill(p):
    for fn in (lambda: os.killpg(p.pid, signal.SIGKILL), p.kill):
        try:
            fn()
        except (ProcessLookupError, PermissionError):
            pass
    try:
        p.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass
    subprocess.run([wineserver, "-k"], env=env, capture_output=True, timeout=60)


rows = []
for n in range(passes):
    for i, pair in enumerate(pairs):
        mesh, pixel = (pair.split() + ["-"])[:2]
        d = os.path.join(out, str(i))
        os.makedirs(d, exist_ok=True)
        pf = f"/tmp/x4d-pair-{i}.txt"
        open(pf, "w").write(pair + "\n")
        log = os.path.join(d, f"pass{n + 1}.log")
        began = time.time()
        with open(log, "wb") as f:
            p = subprocess.Popen(
                [m.WINE, exe, m.BOOK, pf, str(n + 1), "0"],
                cwd=d, env=env, stdout=f, stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            marked = False
            while time.time() - began < 120:
                if p.poll() is not None:
                    break
                try:
                    text = open(log, "rb").read()
                except OSError:
                    text = b""
                if not marked and (b"overflowed its stack" in text
                                   or b"Unhandled page fault" in text):
                    marked = True
                    kill(p)
                    break
                if b"END pass=" in text:
                    kill(p)
                    break
                time.sleep(0.4)
            else:
                kill(p)
                marked = True
        wall = time.time() - began
        text = open(log, "rb").read().decode("utf-8", "replace")
        lines = text.splitlines()
        # Errors are attributed to the pair whose BEGIN precedes them.
        errs = []
        for line in lines:
            if line.startswith("BEGIN "):
                errs = []
            elif any(k in line for k in ERR_MARKS) and "ERROR" in line:
                errs.append(line.strip())
            elif line.startswith("RESULT "):
                res_line = line
        res = [l for l in lines if l.startswith("RESULT ")]
        last = res[-1] if res else ""
        ok = "status=ok" in last
        if "overflowed its stack" in text:
            state = "overflow"
        elif "Unhandled page fault" in text:
            state = "fault"
        elif ok:
            state = "build"
        elif res:
            state = "err"
        else:
            state = "killed"
        code = "-"
        for e in errs:
            if "Code=" in e:
                code = "Code=" + e.split("Code=")[1].split()[0]
        clean = 1 if (ok and not errs) else 0
        rows.append((i, mesh, pixel, cls.get(mesh, "?"), state, int(ok), clean,
                     len(errs), code, wall, errs, last))
        print(f"pass{n + 1} {i:2d} {mesh[:8]} {cls.get(mesh, '?'):8s} "
              f"{state:8s} ok={int(ok)} clean={clean} errs={len(errs)} "
              f"{code} {wall:.1f}s", flush=True)

with open(os.path.join(out, "summary.tsv"), "w") as s:
    s.write("idx\tmesh\tpixel\tclass\tstate\tok\tclean\terrs\tcode\twall\n")
    for r in rows:
        s.write(f"{r[0]}\t{r[1]}\t{r[2]}\t{r[3]}\t{r[4]}\t{r[5]}\t{r[6]}"
                f"\t{r[7]}\t{r[8]}\t{r[9]:.1f}\n")
with open(os.path.join(out, "errors.txt"), "w") as s:
    for r in rows:
        if r[6] == 0 and (r[5] == 0 or r[7] > 0):
            s.write(f"--- pair {r[0]} {r[1]} {r[2]} state={r[4]} "
                    f"ok={r[5]} clean=0\n")
            for e in r[10]:
                s.write(e + "\n")
            if r[11]:
                s.write(r[11] + "\n")
            else:
                s.write("(no RESULT line; process did not finish)\n")
by = {}
for r in rows:
    k = (r[3], r[4])
    by[k] = by.get(k, 0) + 1
print("BY CLASS/STATE:", dict(sorted(by.items())))
print("TOTALS ok=%d clean=%d of %d" % (sum(r[5] for r in rows),
                                       sum(r[6] for r in rows), len(rows)))
print("SWEEP DONE")
