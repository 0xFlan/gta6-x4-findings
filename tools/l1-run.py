#!/usr/bin/env python3
"""L1: translate the 59 pairs' 118 console containers with larp-x4.exe under
Wine, once per store order. No game: `larp translate` only.

usage: run.py <larp.exe>
Writes <id>.mesh.dxil / <id>.pixel.dxil to l1/x4 (X4 order) and l1/old
(LARP_STORE_ORDER=old).
"""
import importlib.util
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RUN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "e4-d7-run.py")
spec = importlib.util.spec_from_file_location("e4run", RUN)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

exe = sys.argv[1]
containers = os.path.join(HERE, "containers")
for order, out in (("x4", "x4"), ("old", "old")):
    dest = os.path.join(HERE, out)
    shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest)
    env = m.env(False)
    env["LARP_TRANSLATE_SAVE"] = dest
    env["LARP_SHADER_REPLACE"] = "0"
    if order == "old":
        env["LARP_STORE_ORDER"] = "old"
    log = os.path.join(HERE, f"{order}.log")
    with open(log, "wb") as f:
        r = subprocess.run([m.WINE, exe, "translate", containers], env=env,
                           stdout=f, stderr=subprocess.STDOUT, timeout=1800)
    text = open(log, "rb").read().decode("utf-8", "replace")
    lines = [l for l in text.splitlines()
             if l.startswith(("containers", "programs", "DXIL", "I/O", "replaced", "shader"))]
    print(order, "exit", r.returncode, "files", len(os.listdir(dest)), flush=True)
    for l in lines:
        print("  " + l, flush=True)
