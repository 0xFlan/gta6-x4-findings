#!/usr/bin/env python3
"""Rewrite the datalayout of a DXIL module's LLVM bitcode (to a new file).

DXIL's datalayout says `i8:32`; LLVM 17+ refuses to parse that ("i8 is not
8-bit aligned"), so Apple's clang cannot print the IR of our own output. The
bitcode is unabbreviated records only (see victory-shader emit/bitcode.rs), so
this reads the bitstream into events, swaps the MODULE_CODE_DATALAYOUT string
`i8:32` for `i8:08` (same character count, valid 8-bit alignment), and writes
the stream back. The round trip is checked to be byte-identical before the
patch is applied.

    tools/bitcode-patch.py in.dxil out.dxil
"""

import struct
import sys

MAGIC = b"BC\xc0\xde"
DATALAYOUT = (
    b"e-m:e-p:32:32-i1:32-i8:32-i16:32-i32:32-i64:64-f16:32-f32:32-f64:64-n8:16:32:64"
)


class Reader:
    def __init__(self, data):
        assert data[:4] == MAGIC, "not LLVM bitcode"
        if (len(data) - 4) % 4:
            raise SystemExit("bitcode is not word-aligned")
        self.words = struct.unpack("<%dI" % ((len(data) - 4) // 4), data[4:])
        self.pos = 0  # bit position in those words

    def read(self, width):
        v = 0
        for i in range(width):
            p = self.pos
            v |= ((self.words[p >> 5] >> (p & 31)) & 1) << i
            self.pos += 1
        return v

    def vbr(self, width):
        v = 0
        shift = 0
        hi = 1 << (width - 1)
        while True:
            c = self.read(width)
            v |= (c & (hi - 1)) << shift
            if not c & hi:
                return v
            shift += width - 1

    def align32(self):
        self.pos = (self.pos + 31) & ~31

    def parse_block(self, blockid, width):
        length = self.words[self.pos >> 5]
        self.pos += 32
        end = self.pos + length * 32
        body = []
        while self.pos < end:
            abbrev = self.read(width)
            if abbrev == 0:
                self.pos = end
                return ("block", blockid, width, body)
            if abbrev == 1:
                subid = self.vbr(8)
                newwidth = self.vbr(4)
                self.align32()
                body.append(self.parse_block(subid, newwidth))
            elif abbrev == 3:
                code = self.vbr(6)
                n = self.vbr(6)
                body.append(("record", code, [self.vbr(6) for _ in range(n)]))
            else:
                raise SystemExit(
                    "abbreviation %d in block %d at bit %d" % (abbrev, blockid, self.pos)
                )
        raise SystemExit("block %d ran past its length" % blockid)

    def stream_end(self):
        return len(self.words) * 32


class Writer:
    def __init__(self):
        self.words = [struct.unpack("<I", MAGIC)[0]]
        self.cur = 0
        self.bits = 0
        self.stack = []

    def width(self):
        return self.stack[-1][0] if self.stack else 2

    def emit(self, v, width):
        self.cur |= v << self.bits
        self.bits += width
        while self.bits >= 32:
            self.words.append(self.cur & 0xFFFF_FFFF)
            self.cur >>= 32
            self.bits -= 32

    def vbr(self, v, width):
        hi = 1 << (width - 1)
        while v >= hi:
            self.emit(v & (hi - 1) | hi, width)
            v >>= width - 1
        self.emit(v, width)

    def align(self):
        if self.bits:
            self.words.append(self.cur & 0xFFFF_FFFF)
            self.cur = 0
            self.bits = 0

    def enter(self, blockid, width):
        self.emit(1, self.width())
        self.vbr(blockid, 8)
        self.vbr(width, 4)
        self.align()
        self.words.append(0)
        self.stack.append((width, len(self.words)))

    def exit(self):
        self.emit(0, self.width())
        self.align()
        _, start = self.stack.pop()
        self.words[start - 1] = len(self.words) - start

    def record(self, code, ops):
        self.emit(3, self.width())
        self.vbr(code, 6)
        self.vbr(len(ops), 6)
        for o in ops:
            self.vbr(o, 6)

    def finish(self):
        self.align()
        return struct.pack("<%dI" % len(self.words), *self.words)


def rebuild(block, out):
    _, blockid, width, body = block
    out.enter(blockid, width)
    for ev in body:
        if ev[0] == "block":
            rebuild(ev, out)
        else:
            out.record(ev[1], ev[2])
    out.exit()


def module_datalayout(module):
    _, blockid, _, body = module
    assert blockid == 8
    for ev in body:
        if ev[0] == "record" and ev[1] == 3:
            return ev
    return None


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    raw = open(sys.argv[1], "rb").read()
    at = raw.find(MAGIC)
    if at < 0:
        raise SystemExit("no LLVM bitcode magic in %s" % sys.argv[1])
    data = raw[at:]
    data = data[: len(data) & ~3]
    r = Reader(data)
    if r.read(2) != 1:
        raise SystemExit("bitcode does not start with an ENTER_SUBBLOCK")
    blockid = r.vbr(8)
    width = r.vbr(4)
    r.align32()
    module = r.parse_block(blockid, width)
    if r.pos < r.stream_end() - 32:
        raise SystemExit("trailing stream data at bit %d of %d" % (r.pos, r.stream_end()))

    out = Writer()
    rebuild(module, out)
    if out.finish() != data:
        raise SystemExit("round trip changed the stream; not patching")

    ev = module_datalayout(module)
    if ev is None:
        raise SystemExit("no datalayout record")
    s = bytes(ev[2])
    if s != DATALAYOUT:
        raise SystemExit("unexpected datalayout: %r" % s)
    patched = s.replace(b"i8:32", b"i8:08")
    ev[2][:] = patched

    out = Writer()
    rebuild(module, out)
    open(sys.argv[2], "wb").write(out.finish())
    print("%s -> %s (bitcode at +%d, %d bytes), datalayout %s" % (sys.argv[1], sys.argv[2], at, len(data), patched.decode()))


if __name__ == "__main__":
    main()
