#!/usr/bin/env python3
"""drawlist.py BRK.txt OUT.txt: one line per draw from a brk.py run with checkpoints on
lrand48 in its bank (name "lrand48") and on the resident stub (name "lrand48s"): a bank stop
right after a stub stop is the same draw and is dropped; a bank stop reached through a bank's
own stub (lrand48@bankcallN, return into nh_bankcall first) is rewritten with the caller's
bank and return addresses from the stack (nh_bankcall's layout: brk.py's docstring), so
align.py names its callers."""
import re
import sys


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    src, dst = sys.argv[1:3]
    lines, prev, out = open(src).read().splitlines(), '', []
    for l in lines:
        if ' lrand48 ' in l and ' lrand48s ' in prev:
            prev = l
            continue
        prev = l
        m = re.match(r'(\s*\d+) lrand48 +bank +\d+ +(T\d+) +rets 21b5 .*stack ((?:[0-9a-f]{2} ?)+)', l)
        if m:
            st = [int(x, 16) for x in m.group(3).split()]
            bank = st[2]
            r1 = (st[3] | st[4] << 8) + 1
            # the caller's caller: through nh_bankcall again (its bank must then be the same
            # for align.py to name it; otherwise the frame says so) or a plain return
            if st[5:7] == [0xb4, 0x21]:
                cb, r2 = st[7], (st[8] | st[9] << 8) + 1
            else:
                cb, r2 = bank, (st[5] | st[6] << 8) + 1
            l = '%s lrand48b     bank %3d  %s  rets %04x %04x 0000 0000 cbank %d' % (
                m.group(1), bank, m.group(2), r1, r2, cb)
        out.append(l)
    open(dst, 'w').write('\n'.join(out) + '\n')


if __name__ == '__main__':
    main()
