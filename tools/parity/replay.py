#!/usr/bin/env python3
"""replay.py LOG.json BUILD [--stop N --extra K ...]: the keys of a host.py game typed into
BUILD's C128 game in x128 (headless, warp, a copy of its REU image). After each command,
once the game waits for a key again (the keyboard buffer empty and the program counter in
sys_waitkey()), the VDC screen and the generator's state (nh_rng_x) are compared with the
host's; the first difference stops the replay (exit 1 for a screen, 3 for the state).

--patch ADDR:HEX pokes bytes into the game once it has loaded, for traps.

An entry with 'c128_keys' has those typed instead of its keys: where the two sides' menus
differ but the same choices are made (a bot game's options, tools/parity/README.md).

--symbols FILE (symbols.py's JSON) is for a host game whose options file remapped symbols,
which the C128 cannot (dungeon, monsters, objects and traps are set only in a file): in the
top line and the map a host glyph also matches the C128's defaults it stands for, say a
BotHack game's ']' a closed door '+'. The status lines are compared exactly.

--stop N stops before command N instead and types each --extra key (escapes allowed),
printing the screen and state after each: for looking at one command closely, with
tools/parity/host_at.py doing the same on the host.
"""
import argparse
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
from common import vice  # noqa: E402


def mem(addr, n=1):
    w = vice('mem', hex(addr), str(n)).split()
    return [int(x, 16) for x in w[1:1 + n]]


def pc():
    for line in vice('regs').splitlines():
        if line.startswith('PC'):
            return int(line.split()[1], 16)
    return -1


def idle(lo, hi, limit=600):
    t0, seen = time.time(), 0
    while time.time() - t0 < limit:
        if mem(0xd0)[0] == 0 and lo <= pc() < hi:
            seen += 1
            if seen >= 3:
                return True
        else:
            seen = 0
        time.sleep(0.05)
    return False


def norm(screen):
    rows = (screen.split('\n') + [''] * 25)[:25]
    return [re.sub(r'last build [^.]*\.', 'last build X.', r).rstrip() for r in rows]


def same_rows(h, c, table):
    """rows that differ, a host glyph matching itself or the defaults table gives for it"""
    diff = []
    for r in range(25):
        if r >= 22 or not table:
            if c[r] != h[r]:
                diff.append(r)
        elif any(a != b and b not in table.get(a, '') for a, b in zip(h[r].ljust(80), c[r].ljust(80))):
            diff.append(r)
    return diff


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('log')
    ap.add_argument('build')
    ap.add_argument('--stop', type=int)
    ap.add_argument('--extra', nargs='*', default=[])
    ap.add_argument('--symbols', metavar='FILE',
                    help="symbols.py's table: host glyphs remapped by an options file")
    ap.add_argument('--patch', action='append', default=[], metavar='ADDR:HEX',
                    help='bytes poked into the C128 once the game has loaded (a trap: code that '
                         'spins at a known address stops the replay at the command that ran it)')
    ap.add_argument('--heap', action='store_true',
                    help="a -dNH_HEAPWATCH build: print the near heap's low-water marks (the "
                         "least free, the least largest free block) every 250 commands and at the end")
    a = ap.parse_args()
    d = json.load(open(a.log))
    table = json.load(open(a.symbols)) if a.symbols else None
    log = d['log']
    sym = common.symbols(a.build)
    lo, hi = sym['waitkey']

    def state():
        return ''.join('%02x' % b for b in reversed(mem(sym['rng'], 6)))

    def heap():
        m = open(os.path.join(a.build, 'nethack.map')).read()
        at = [re.search(r'^--:([0-9a-f]{4}) - [0-9a-f]{4} : %s,' % n, m, re.M) for n in
              ('nh_heap_low', 'nh_heap_lowblk')]
        if not all(at):
            return 'no NH_HEAPWATCH in this build'
        v = [mem(int(x.group(1), 16), 2) for x in at]
        return 'near heap low-water: %d bytes free, largest free block %d' % tuple(b[0] | b[1] << 8 for b in v)

    # one REU copy per emulator, so replays on two VICE_PORTs can run side by side
    port = os.environ.get('VICE_PORT')
    common.boot_c128(a.build, os.path.join(common.WORK, 'replay-%s.reu' % port if port else 'replay.reu'))
    vice('wait-text', '--vdc', '--timeout', '280', 'Who are you')
    for pa in a.patch:
        addr, hx = pa.split(':')
        vice('poke', addr, *['0x' + hx[k:k + 2] for k in range(0, len(hx), 2)])
    if d.get('wizard'):
        vice('poke', hex(sym['flags'] + 7), '1')        # flags.debug
    vice('keys', ('wizard' if d.get('wizard') else 'Agent') + '\n')
    t0 = time.time()
    def done(rc):
        if a.heap:
            print(heap(), flush=True)
        return rc

    for i, e in enumerate(log):
        if a.stop is not None and i == a.stop:
            for x in a.extra:
                vice('keys', x.encode().decode('unicode_escape'))
                idle(lo, hi, 120)
                print('--- after %r: generator state %s' % (x, state()))
                print('\n'.join(norm(vice('screen', '--vdc'))))
            return done(0)
        vice('keys', e.get('c128_keys', e['keys']))
        if not idle(lo, hi):
            print('command %d (keys %r): the C128 did not come back to a key wait%s' % (
                i, e['keys'], ' (the host game ended here)' if e.get('eof') else ''))
            return done(0 if e.get('eof') else 2)
        cx = state()
        if e.get('rng') and cx != e['rng'][1]:
            prev = log[i - 1].get('rng') if i else None
            print('command %d (keys %r): generator state differs: host %s (draw %d, the command '
                  'before ended at draw %s), C128 %s' % (i, e['keys'], e['rng'][1], e['rng'][0],
                                                         prev[0] if prev else '?', cx))
            return done(3)
        c, h = norm(vice('screen', '--vdc')), norm(e['screen'])
        diff = same_rows(h, c, table)
        if e.get('eof'):
            # the host's program exits where the C128 waits to reset (c64sys.c)
            diff = [r for r in diff if not (h[r] == '' and c[r] == 'Press a key to reset the C128.')]
            if not diff:
                print('all %d commands: the same screens and generator state to the end of the game '
                      '(%.0f s)' % (len(log), time.time() - t0))
                return done(0)
        if diff:
            print('command %d (keys %r): screens differ in rows %s' % (i, e['keys'], diff))
            for r in diff[:12]:
                print(' %2d host %r\n    c128 %r' % (r, h[r], c[r]))
            return done(1)
        if i % 25 == 0:
            st = [r for r in c if r.startswith('Dlvl')]
            print('%5d  %6.0f s  %s' % (i, time.time() - t0, st[0] if st else ''), flush=True)
        if a.heap and i % 250 == 0:
            print('       ' + heap(), flush=True)
    print('all %d commands: the same screens and generator state (%.0f s)' % (len(log), time.time() - t0))
    return done(0)


if __name__ == '__main__':
    sys.exit(main())
