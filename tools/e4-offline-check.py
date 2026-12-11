#!/usr/bin/env python3
"""Compare the offline translation's lines with the ones E4's run logged.

usage: e4-offline-check.py <lines.json> <offline-out.txt>

lines.json is what e4-audit-pairs.py wrote; offline-out.txt is e4-offline's
stdout. Compares, per pipeline, the four lines a run prints:
"shader translated" (by hash), the mesh output footprint (by mesh hash), the
mesh output audit and the byte gate. Prints every difference and a tally.
"""
import json
import re
import sys

PREFIX = re.compile(r"^(INFO|WARN)\s+victory_gpu::pipeline(?:::host)?:\s+")


def body(line):
    m = PREFIX.match(line.strip())
    return line.strip()[m.end():] if m else line.strip()


def main():
    lines = json.load(open(sys.argv[1]))
    out = [body(l) for l in open(sys.argv[2]) if l.strip()]

    translated = {}
    footprint = {}
    audit = {}
    gate = {}
    current = None
    for b in out:
        m = re.match(r'^shader translated stage="(\w+)" hash=(\w+) ', b)
        if m:
            translated[m.group(2)] = b
            continue
        m = re.match(r"^mesh output footprint, element by element shader=(\w+) ", b)
        if m:
            footprint[m.group(1)] = b
            continue
        m = re.match(r"^mesh output audit shader=(\w+) shaders=\[([^\]]*)\]", b)
        if m:
            current = f"{m.group(1)}+{pixel_in(m.group(2))}"
            audit[current] = b
            continue
        if b.startswith("mesh pipeline byte gate"):
            if current:
                gate[current] = b
                current = None
            continue

    mism = []
    checked = {"translated": 0, "footprint": 0, "audit": 0, "gate": 0,
               "gate_lines": len(gate)}
    missing = []
    for key, rec in lines.items():
        for h, want in rec.get("translated", {}).items():
            got = translated.get(h)
            checked["translated"] += 1
            if got is None:
                missing.append(f"translated {h}")
            elif got != want:
                mism.append((key, "translated", want, got))
        if "footprint" in rec:
            h = key.split("+")[0]
            got = footprint.get(h)
            checked["footprint"] += 1
            if got is None:
                missing.append(f"footprint {h}")
            elif got != rec["footprint"]:
                mism.append((key, "footprint", rec["footprint"], got))
        got = audit.get(key)
        checked["audit"] += 1
        if got is None:
            missing.append(f"audit {key}")
        elif got != rec["audit"]:
            mism.append((key, "audit", rec["audit"], got))
        if "gate" in rec:
            got = gate.get(key)
            checked["gate"] += 1
            if got is None:
                missing.append(f"gate {key}")
            elif got != rec["gate"]:
                mism.append((key, "gate", rec["gate"], got))

    print("checked:", checked)
    print("missing:", len(missing), "mismatched:", len(mism))
    for m in missing[:10]:
        print("  MISSING", m)
    for key, kind, want, got in mism[:10]:
        print(f"  DIFF {kind} {key}\n    E4 : {want}\n    now: {got}")
    return 1 if (mism or missing) else 0


def pixel_in(stages: str) -> str:
    for part in stages.split(","):
        bits = part.strip().split(None, 1)
        if len(bits) == 2 and bits[0] == "pixel":
            return bits[1]
    return "-"


if __name__ == "__main__":
    sys.exit(main())
