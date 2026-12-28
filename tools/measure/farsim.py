#!/usr/bin/env python3
"""farsim.py - replay the far references of a C64 game (tools/measure/c64prof.py refs) through
other page caches: how many faults the far runtime would take with more frames, another
policy, or some pages kept in RAM for good (docs/C64-PROFILE.md).

usage: tools/measure/farsim.py REFS.log BUILD [--frames 8,10,12,16] [--keep N,...]
       tools/measure/farsim.py REFS.log BUILD --layouts col,row,8x4,16x2 [--frames 8]

The log has one tracepoint line and one register line a far reference; the space comes from
the routine the tracepoint is in, the page from A or X. A near pointer (below $80, or below
the character space's first page) is not a reference. The policies:

  clock   the runtime's own: the hand moves on one frame a fault and skips the frame of the
          page translated last (farlast); the compiler's pins (farpins) are not in the log,
          so they are left out
  lru     the least recently translated page goes
  second  CLOCK with a reference bit set by each translation (second chance)

--keep N also keeps the N most referenced pages in RAM outside the cache, N more pages of
RAM, so --keep 4 at 8 frames costs what 12 frames would.

--layouts needs a log with the low bytes (c64prof.py refs traces them): each reference to
the level's three grids in space 3 (locations, 8-byte squares; objects and monsters, 2-byte
pointers; each a column of ROWNO after another, x-major, as the C64 keeps them) is put to
its square and laid out again: col (as now), row (y-major), WxH tiles of a page each, or gW
(groups of W columns, a row of the group after another: levl[x][y] as column x's pointer
indexed by y * W, so the code keeps its indexing),
then every reference goes through the runtime's clock policy. Each grid starts on a page
of its own, so a tiled grid's padding costs REU only.
"""
import argparse
import collections
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import c64prof  # noqa: E402

LINE = re.compile(r"^\.C:([0-9a-f]{4}) .* - A:([0-9A-F]{2}) X:([0-9A-F]{2}) ")


def references(log, build, with_lo=False):
    pts = c64prof.trace_points(open(os.path.join(build, "nethack.map")).read())
    # the character space's pages start where its translation routine's cmp says
    chars_lo = {}
    for addr, (space, reg) in pts.items():
        chars_lo[addr] = 0x80
    prg = open(os.path.join(build, "nethack.prg"), "rb").read()
    load = prg[0] | prg[1] << 8
    for addr, (space, reg) in pts.items():
        if reg == "A" and prg[2 + addr - load] == 0xC9:
            chars_lo[addr] = prg[2 + addr - load + 1]
    out = []
    lo_of = {}
    for line in open(log, errors="replace"):
        if not line.startswith(".C:"):
            continue
        m = LINE.match(line)
        if not m:
            continue
        addr = int(m.group(1), 16)
        if addr not in pts:
            continue
        space, reg = pts[addr]
        a, x = int(m.group(2), 16), int(m.group(3), 16)
        if reg == "lo":
            lo_of[space] = a
            continue
        if space is None:
            space, page, lo = a, x, 0
            if page < (0xC1 if space == 6 else 0x80):
                continue
        else:
            page = a if reg == "A" else x
            lo = lo_of.pop(space, 0) if reg == "A" else a
            if page < chars_lo[addr]:
                continue
        out.append((space, page, lo) if with_lo else (space, page))
    return out


COLNO, ROWNO = 80, 21
GRIDS = ((0, 8), (COLNO * ROWNO * 8, 2), (COLNO * ROWNO * 10, 2))   # offset, cell size


def relayout(refs, layout):
    """space 3's grid references laid out again; (space, page) for every reference"""
    if layout == "col":
        return [(sp, pg) for sp, pg, lo in refs]
    gw = int(layout[1:]) if layout.startswith("g") else 0
    if layout != "row" and not gw:
        tw, th = (int(v) for v in layout.split("x"))
    bases, nxt = [], 0x80
    for off, cell in GRIDS:
        if layout == "row":
            size = COLNO * ROWNO * cell
        elif gw:
            size = -(-COLNO // gw) * gw * ROWNO * cell
        else:
            size = -(-COLNO // tw) * -(-ROWNO // th) * 256
        bases.append(nxt)
        nxt += -(-size // 256)
    rest = nxt
    end = COLNO * ROWNO * 12
    out = []
    for sp, pg, lo in refs:
        if sp != 3:
            out.append((sp, pg))
            continue
        a = (pg - 0x80) * 256 + lo
        if a >= end:
            out.append((3, rest + ((a - end) >> 8)))
            continue
        g = 0 if a < GRIDS[1][0] else 1 if a < GRIDS[2][0] else 2
        off, cell = GRIDS[g]
        i = a - off
        x, y = divmod(i // cell, ROWNO)
        f = i % cell
        if layout == "row":
            n = (y * COLNO + x) * cell + f
        elif gw:
            n = ((x // gw) * ROWNO * gw + y * gw + x % gw) * cell + f
        else:
            per_row = -(-COLNO // tw)
            n = ((y // th) * per_row + x // tw) * 256 + ((y % th) * tw + x % tw) * cell + f
        out.append((3, bases[g] + (n >> 8)))
    return out


def clock(refs, frames):
    where, held = {}, [None] * frames
    hand, last, faults = 0, None, 0
    for r in refs:
        f = where.get(r)
        if f is None:
            faults += 1
            while True:
                hand = (hand + 1) % frames
                if hand != last:
                    break
            if held[hand] is not None:
                del where[held[hand]]
            held[hand] = r
            where[r] = f = hand
        last = f
    return faults


def lru(refs, frames):
    cache = collections.OrderedDict()
    faults = 0
    for r in refs:
        if r in cache:
            cache.move_to_end(r)
            continue
        faults += 1
        if len(cache) >= frames:
            cache.popitem(last=False)
        cache[r] = True
    return faults


def second(refs, frames):
    where, held, ref = {}, [None] * frames, [False] * frames
    hand, faults = 0, 0
    for r in refs:
        f = where.get(r)
        if f is not None:
            ref[f] = True
            continue
        faults += 1
        while ref[hand]:
            ref[hand] = False
            hand = (hand + 1) % frames
        if held[hand] is not None:
            del where[held[hand]]
        held[hand], ref[hand] = r, True
        where[r] = hand
        hand = (hand + 1) % frames
    return faults


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("log")
    ap.add_argument("build")
    ap.add_argument("--frames", default="8,10,12,16,24")
    ap.add_argument("--keep", default="0")
    ap.add_argument("--layouts")
    a = ap.parse_args()
    if a.layouts:
        full = references(a.log, a.build, with_lo=True)
        sizes = [int(x) for x in a.frames.split(",")]
        print("%d far references, %d to space 3" % (len(full), sum(1 for r in full if r[0] == 3)))
        print("%-8s %s" % ("layout", "  ".join("%8d" % n for n in sizes)))
        for lay in a.layouts.split(","):
            refs = relayout(full, lay)
            print("%-8s %s" % (lay, "  ".join("%8d" % clock(refs, n) for n in sizes)))
        return
    refs = references(a.log, a.build)
    count = collections.Counter(refs)
    bys = collections.Counter(s for s, _ in refs)
    print("%d far references, %d pages; by space %s" % (len(refs), len(count), sorted(bys.items())))
    print("most referenced: %s" % ", ".join("%d:$%02x00 %d" % (s, p, n) for (s, p), n in count.most_common(10)))
    sizes = [int(x) for x in a.frames.split(",")]
    print("%-6s %-6s %s" % ("keep", "policy", "  ".join("%8d" % n for n in sizes)))
    for k in [int(x) for x in a.keep.split(",")]:
        kept = {r for r, _ in count.most_common(k)}
        rest = [r for r in refs if r not in kept]
        for name, fn in (("clock", clock), ("lru", lru), ("second", second)):
            print("%-6d %-6s %s" % (k, name, "  ".join("%8d" % fn(rest, n) for n in sizes)))


if __name__ == "__main__":
    main()
