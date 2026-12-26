#!/usr/bin/env python3
"""replay.py LOG.json BUILD [--stop N --extra K ...]: the keys of a host.py game typed into
BUILD's C64 (nethack.crt) or C128 game in VICE (headless, warp, a copy of its REU image).
After each command the game must wait for a key again (empty keyboard buffer and program
counter in sys_waitkey()). Compare the screen and generator state (nh_rng_x) with the
host's. The first difference stops the replay (exit 1 for a screen, 3 for the state).

--patch ADDR:HEX pokes bytes into the game once it has loaded, for traps.

An entry with 'c128_keys' has those typed instead of its keys: where the two sides' menus
differ but the same choices are made (a bot game's options, tools/parity/README.md).

--symbols FILE (symbols.py's JSON) is for a host game whose options file remapped symbols,
which neither port can (dungeon, monsters, objects and traps are set only in a file): in the
top line and the map a host glyph also matches the port's defaults it stands for, say a
BotHack game's ']' a closed door '+'. The status lines are compared exactly.

--stop N stops before command N instead and types each --extra key (escapes allowed),
printing the screen and state after each: for looking at one command closely, with
tools/parity/host_at.py doing the same on the host.
"""
import argparse
import json
import os
import re
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
from common import vice, vm  # noqa: E402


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


def idle_c64(v, lo, hi, deadline):
    """GETIN drains the buffer before returning the key. Wait for the next
    sys_waitkey entry *and* an empty KERNAL buffer (NDX at $C6)."""
    v.resume()
    while time.monotonic() < deadline:
        v.sock.settimeout(max(0.01, deadline - time.monotonic()))
        typ, _, rid, body = v._read_response()
        if rid != vm.EVENT_ID or typ != 0x62:   # stopped event, as in brk.py
            continue
        if lo <= int.from_bytes(body[:2], 'little') < hi and v.mem_get(0xc6, 1)[0] == 0:
            return True
        v.resume()
    return False


JIFFIES = []      # --clock: the jiffies each keys_c64 call's keys took


def jiffy(v):
    b = v.mem_get(0xa0, 3)
    return b[0] << 16 | b[1] << 8 | b[2]


def keys_c64(keys, lo, hi, limit=600, clock=False):
    v = vm.Vice(int(os.environ.get('VICE_PORT', vm.DEFAULT_PORT)))
    # Sampling the PC usually finds the KERNAL, outside this seven-byte loop.
    _, cp = v.cmd(vm.CMD_CHECKPOINT_SET, struct.pack('<HHBBBB', lo, lo, 1, 1, 4, 0))
    try:
        # the emulator is stopped from the checkpoint command until idle_c64 resumes it, and
        # again from each stop at the key wait, so the clock sees only the game's work
        t0 = jiffy(v) if clock else 0
        data = vm.ascii_to_petscii(keys)
        deadline = time.monotonic() + limit
        for i in range(0, len(data), 10):
            # Same buffer as AUTOTEST 9. A level change can take much longer
            # than vice.py keys' fixed delay between chunks.
            chunk = data[i:i + 10]
            v.mem_set(0x0277, chunk)
            v.mem_set(0xc6, [len(chunk)])
            if not idle_c64(v, lo, hi, deadline):
                return False
        if clock:
            JIFFIES.append((jiffy(v) - t0) % 0x4F1A01)  # the KERNAL clears it at 24 hours
        return True
    except TimeoutError:
        return False
    finally:
        v.sock.settimeout(10)
        v.cmd(0x13, cp[:4])   # remove our checkpoint before handing back to vice.py
        v.resume()
        v.close()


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
                    help='bytes poked into the game after loading (a trap: code that '
                         'spins at a known address stops the replay at the command that ran it)')
    ap.add_argument('--heap', action='store_true',
                    help="a -dNH_HEAPWATCH build: print the near heap's low-water marks (the "
                         "least free, the least largest free block) every 250 commands and at the end")
    ap.add_argument('--clock', metavar='OUT.json',  # the C64 only
                    help="the C64's jiffy clock ($A0-$A2, the KERNAL's 60 Hz IRQ) read after each "
                         "command, written as jiffies per command: the emulator is stopped at each "
                         "key wait, so the clock counts only the game's own work "
                         "(docs/PLAY-TRACE.md)")
    a = ap.parse_args()
    d = json.load(open(a.log))
    table = json.load(open(a.symbols)) if a.symbols else None
    log = d['log']
    c64 = common.is_c64(a.build)
    machine = 'C64' if c64 else 'C128'
    sym = common.symbols(a.build)
    lo, hi = sym['waitkey']

    def screen():
        if not c64:
            return vice('screen', '--vdc')
        raw = vice('screen')
        if len(raw.splitlines()) != 25:
            sys.exit('could not read the C64 text shadow')
        return raw

    def show_screens(entry, raw):
        print('--- host ---\n%s\n--- C64 ---\n%s' % (entry['screen'], raw))

    def type_keys(keys, limit=600, clock=False):
        if c64:
            return keys_c64(keys, lo, hi, limit, clock)
        vice('keys', keys)
        return idle(lo, hi, limit)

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
    reu = os.path.join(common.WORK, 'replay-%s.reu' % port if port else 'replay.reu')
    if c64:
        common.boot_c64(a.build, reu)
    else:
        common.boot_c128(a.build, reu)
        vice('wait-text', '--vdc', '--timeout', '280', 'Who are you')
    for pa in a.patch:
        addr, hx = pa.split(':')
        vice('poke', addr, *['0x' + hx[k:k + 2] for k in range(0, len(hx), 2)])
    if d.get('wizard'):
        vice('poke', hex(sym['flags'] + 7), '1')        # flags.debug
    name = ('wizard' if d.get('wizard') else 'Agent') + '\n'
    if c64:
        if not type_keys(name):
            sys.exit('the C64 did not reach character selection')
    else:
        vice('keys', name)
    t0 = time.time()
    jiffies = JIFFIES

    def done(rc):
        if a.heap:
            print(heap(), flush=True)
        if a.clock:
            json.dump({'log': a.log, 'build': a.build, 'hz': 60, 'jiffies': jiffies},
                      open(a.clock, 'w'))
            print('%d commands, %d jiffies (%.1f s at 60 Hz)' % (len(jiffies), sum(jiffies),
                                                                 sum(jiffies) / 60.0))
        return rc

    for i, e in enumerate(log):
        if a.stop is not None and i == a.stop:
            for x in a.extra:
                if not type_keys(x.encode().decode('unicode_escape'), 120) and c64:
                    print('the C64 did not come back to a key wait after %r' % x)
                    return done(2)
                print('--- after %r: generator state %s' % (x, state()))
                print('\n'.join(norm(screen())))
            return done(0)
        if not type_keys(e.get('c128_keys', e['keys']), clock=bool(a.clock)):
            print('command %d (keys %r): the %s did not come back to a key wait%s' % (
                i, e['keys'], machine, ' (the host game ended here)' if e.get('eof') else ''))
            if c64:
                show_screens(e, screen())
            return done(0 if e.get('eof') else 2)
        cx = state()
        if e.get('rng') and cx != e['rng'][1]:
            prev = log[i - 1].get('rng') if i else None
            print('command %d (keys %r): generator state differs: host %s (draw %d, the command '
                  'before ended at draw %s), %s %s' % (i, e['keys'], e['rng'][1], e['rng'][0],
                                                       prev[0] if prev else '?', machine, cx))
            if c64:
                show_screens(e, screen())
            return done(3)
        raw = screen()
        c, h = norm(raw), norm(e['screen'])
        diff = same_rows(h, c, table)
        if e.get('eof'):
            # c64sys.c's reset prompt at the game's end, which names the machine.
            diff = [r for r in diff if not (h[r] == '' and c[r] in
                    ('Press a key to reset the C128.', 'Press a key to reset the C64.'))]
            if not diff:
                print('all %d commands: the same screens and generator state to the end of the game '
                      '(%.0f s)' % (len(log), time.time() - t0))
                return done(0)
        if diff:
            print('command %d (keys %r): screens differ in rows %s' % (i, e['keys'], diff))
            if c64:
                show_screens(e, raw)
                return done(1)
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
