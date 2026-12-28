#!/usr/bin/env python3
"""levl_groups.py - index levl's rows through NH_LY(), for the C64's grouped layout.

usage: tools/levl_groups.py [--check] [FILE ...]   (default: port/src/*.c port/include/*.h)

On the C64 the level is far data, paged in 256 bytes at a time, and kept column by column:
a row of it, which vision reads again and again, touches every column's page.  Kept in
groups of 8 columns, a row of the group after another (port/include/rm.h), a row touches
10 pages, not 40; farsim.py on n5's first 60 commands: 33,119 faults at 8 frames become
22,318 (docs/C64-PROFILE.md).  The column table nh_levl_cols points into the groups, so
levl[x][y] becomes levl[x][NH_LY(y)], with NH_LY(y) = y * 8 there and plain y elsewhere:
the host build compiles exactly what it did.

This rewrites every levl[A][B] (and allmain.c's level.locations[A][B]) to
levl[A][NH_LY(B)], and leaves one already rewritten.  The pointer walks over levl (lev++
down a column, lev += ROWNO along a row) are hand-edited to NH_LYSTEP and NH_LNEXTX; the
script lists the lines that look like one and are not (an int named lev, too, so these
are for reading), and --check fails on a file it would still change.
"""
import argparse
import glob
import re
import sys

START = re.compile(r"\b(?:levl|level\.locations)\s*\[")
WALK = re.compile(r"\blev\s*(?:\+\+|--|\+=\s*ROWNO|-=\s*ROWNO)|(?:\+\+|--)\s*lev\b")


def close(s, i):
    """the index of the ']' matching the '[' at s[i]"""
    depth = 0
    for j in range(i, len(s)):
        if s[j] == "[":
            depth += 1
        elif s[j] == "]":
            depth -= 1
            if depth == 0:
                return j
    raise ValueError("unbalanced [ at %d" % i)


def rewrite(s):
    out, i, n = [], 0, 0
    while True:
        m = START.search(s, i)
        if not m:
            out.append(s[i:])
            return "".join(out), n
        a0 = m.end() - 1
        a1 = close(s, a0)
        j = a1 + 1
        while j < len(s) and s[j] in " \t":
            j += 1
        if j >= len(s) or s[j] != "[":      # levl[x] alone: a column, or a comment
            out.append(s[i:a1 + 1])
            i = a1 + 1
            continue
        b1 = close(s, j)
        inner = s[j + 1:b1]
        out.append(s[i:m.start()])
        out.append("levl" + s[a0:a1 + 1])
        if not inner.strip() or (re.match(r"\s*NH_LY\(", inner) and inner.rstrip().endswith(")")):
            out.append(s[a1 + 1:b1 + 1])
        else:
            out.append("[NH_LY(" + inner.strip() + ")]")
            n += 1
        i = b1 + 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("files", nargs="*")
    a = ap.parse_args()
    files = a.files or sorted(glob.glob("port/src/*.c") + glob.glob("port/include/*.h"))
    bad = 0
    for f in files:
        s = open(f, encoding="latin-1").read()
        t, n = rewrite(s)
        if n:
            if a.check:
                print("%s: %d levl[x][y] not through NH_LY" % (f, n))
                bad += 1
            else:
                open(f, "w", encoding="latin-1").write(t)
                print("%s: %d" % (f, n))
        for k, line in enumerate(t.split("\n"), 1):
            if WALK.search(line) and "NH_L" not in line:
                print("%s:%d: a pointer walk over levl? %s" % (f, k, line.strip()))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
