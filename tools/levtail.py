#!/usr/bin/env python3
"""levtail.py - reach the level's lists and flags through NH_LT, not `level` (C64-PROFILE.md)

On the C64 the level is far data, and its last 13 bytes, the object, buried-object, monster
and damage lists and `level.flags`, sit on the same far page as the end of the monsters
grid. They are read all the time (`fmon` by every monster loop, `level.flags.hero_memory` by
every `map_background`), so on n5 that one page faulted 1,172 times in 60 commands. With
NH_LEVTAIL_SPLIT (rm.h; on for the far level) they are a near struct of their own,
`nh_levtail`, and NH_LT names it; elsewhere NH_LT is `level`, so the source means what it
did. This rewrites `level.objlist`, `level.buriedobjlist`, `level.monlist`,
`level.damagelist` and `level.flags` to `NH_LT.<field>`. Idempotent.

    tools/levtail.py            rewrite port/src/*.c and port/include/*.h
    tools/levtail.py --check    exit 1 if any file would still change
"""
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIELDS = ("objlist", "buriedobjlist", "monlist", "damagelist", "flags")
# `level` as a name of its own: not a member (`x.level`, `p->level`) nor part of a word
PAT = re.compile(r"(?<![\w.>])level\.(%s)\b" % "|".join(FIELDS))
# the struct's own definition and the macro's in rm.h are left alone
SKIP_LINE = re.compile(r"#\s*define\s+NH_LT\b")


def rewrite(text):
    out, n = [], 0
    for line in text.splitlines(keepends=True):
        if not SKIP_LINE.search(line):
            line, k = PAT.subn(r"NH_LT.\1", line)
            n += k
        out.append(line)
    return "".join(out), n


def main():
    check = "--check" in sys.argv[1:]
    files = sorted(glob.glob(os.path.join(ROOT, "port/src/*.c")) +
                   glob.glob(os.path.join(ROOT, "port/include/*.h")))
    total, changed = 0, []
    for f in files:
        text = open(f, encoding="latin-1").read()
        new, n = rewrite(text)
        if n:
            changed.append((f, n))
            total += n
            if not check:
                open(f, "w", encoding="latin-1").write(new)
    for f, n in changed:
        print("%s: %d" % (os.path.relpath(f, ROOT), n))
    print("%d rewrites in %d files%s" % (total, len(changed), " (to make)" if check else ""))
    sys.exit(1 if check and changed else 0)


if __name__ == "__main__":
    main()
