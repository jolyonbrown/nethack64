#!/usr/bin/env python3
"""align.py BUILD BRK.txt DRAWS.txt FIRST LAST: line up the C128's draws (brk.py's output
with lrand48's stub as the checkpoint) with the host's draws FIRST..LAST (draws.txt, the
same command) by caller, and print both lists side by side around the first draw whose
caller differs. Names come from BUILD's map (bank and address) and from addr2line on the
host binary."""
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402


def c128_names(build):
    ranges = []
    for line in open(os.path.join(build, 'nethack.map')):
        m = re.match(r'^(--|[0-9a-f]{2}):([0-9a-f]{4}) - ([0-9a-f]{4}) : ([^,\s]+), NATIVE', line)
        if m:
            bank = None if m.group(1) == '--' else int(m.group(1), 16)
            ranges.append((bank, int(m.group(2), 16), int(m.group(3), 16), m.group(4)))

    def name(bank, addr):
        hits = [r for r in ranges if r[1] <= addr < r[2] and (r[0] is None or r[0] == bank)]
        res = [r for r in hits if r[0] is None]
        return (res or hits or [(None, 0, 0, '?%04x' % addr)])[0][3]
    return name


# the same caller under two names, because one compiler inlined a function into its caller
# (C128 name, host name): clang inlines makelevel(), sp_lev_shuffle(), load_maze(),
# m_initweap(), m_initinv(), rne(), somex(), somey(), find_branch_room() and mineralize(),
# Oscar64 squadmon()
SAME_CALLER = {('makelevel', 'mklev'), ('sp_lev_shuffle', 'load_special'),
               ('fill_zoo', 'squadmon'), ('m_initweap', 'makemon'), ('m_initinv', 'makemon'),
               ('rne', 'mksobj'), ('load_maze', 'load_special'),
               ('find_branch_room', 'place_branch'), ('somex', 'somexy'), ('somey', 'somexy'),
               ('mineralize', 'mklev')}


def same(cc, hc):
    """the C128's caller cc (a bank copy's __bN/__tN suffix, a stub's @...) is the host's hc"""
    cc = re.sub(r'__[bt]\d+$', '', cc.split('@')[0])
    return cc == hc or (cc, hc) in SAME_CALLER


def main():
    build, brk, draws, first, last = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
    name = c128_names(build)
    c = []
    for line in open(brk):
        m = re.match(r'\s*\d+ \S+\s+bank\s+(\d+)\s+T\d+\s+rets (\w+) (\w+) (\w+) (\w+)', line)
        if m:
            bank = int(m.group(1))
            r1, r2 = int(m.group(2), 16) - 1, int(m.group(3), 16) - 1
            cb = re.search(r'cbank (\d+)', line)          # drawlist.py: the caller's own bank
            fn = name(bank, r1)
            caller = name(int(cb.group(1)) if cb else bank, r2)
            c.append('%s<%s' % (fn, caller))
    exe = os.path.join(common.ROOT, 'build', 'host-clang-install', 'nethackdir', 'nethack')
    rows = [l.split() for l in open(draws)][first - 1:last]
    offs = sorted({x for r in rows for x in r[4:6]})
    out = subprocess.run(['addr2line', '-f', '-s', '-e', exe] + ['0x' + o for o in offs],
                         capture_output=True, text=True).stdout.split('\n')
    sym = {o: out[2 * i] for i, o in enumerate(offs)}
    h = ['%s<%s' % (sym[r[4]], sym[r[5]]) if len(r) > 5 else '?' for r in rows]
    k = 0
    while k < min(len(c), len(h)) and same(c[k].split('<')[1], h[k].split('<')[1]):
        k += 1
    print('C128 %d draws, host %d; callers agree for the first %d' % (len(c), len(h), k))
    for i in range(max(0, k - 8), min(max(len(c), len(h)), k + 12)):
        print('%5d  host %-40s  c128 %s' % (i, h[i] if i < len(h) else '', c[i] if i < len(c) else ''))


if __name__ == '__main__':
    main()
