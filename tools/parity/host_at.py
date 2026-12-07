#!/usr/bin/env python3
"""host_at.py LOG.json N [KEY ...] [--gdb SCRIPT]: the host game of a host.py log, replayed
to just before command N, then each KEY (escapes allowed) with the screen and the last
draw printed after it: the host's side of replay.py --stop N --extra KEY ....

--gdb runs the game under gdb with SCRIPT (breakpoints whose commands print and continue,
into a log file the script names; gdb must start the game, since ptrace_scope may forbid
attaching to it).
"""
import argparse
import json
import os
import sys

import pexpect

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
from vt import Screen  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('log')
    ap.add_argument('n', type=int)
    ap.add_argument('keys', nargs='*')
    ap.add_argument('--gdb')
    ap.add_argument('--fast', action='store_true',
                    help="send each logged command's keys at once, as replay.py does (a pause per "
                         "key makes a 200,000-key game take hours)")
    a = ap.parse_args()
    d = json.load(open(a.log))
    prog, args, env, rnglog = common.host_game('host_at', wizard=d.get('wizard', False), gdb_script=a.gdb)
    c = pexpect.spawn(prog, args, env=env, encoding='latin-1', dimensions=(25, 80), timeout=60)
    scr = Screen()

    def drain(t):
        try:
            while True:
                c.expect(r'.+', timeout=t)
                scr.feed(c.before + c.after)
        except pexpect.TIMEOUT:
            pass

    c.expect('Shall I pick')
    scr.feed(c.before + c.after)
    for e in d['log'][:a.n]:
        if a.fast:
            c.send(e['keys'])
            drain(0.05)
            continue
        for k in e['keys']:
            c.send(k)
            drain(0.05)
    drain(1.0)
    for x in a.keys:
        c.send(x.encode().decode('unicode_escape'))
        drain(1.0)
        last = common.last_draw(rnglog)
        print('--- after %r: generator state %s (draw %s)' % (x, last and last[1], last and last[0]))
        print(scr.text())
    c.terminate(True)


if __name__ == '__main__':
    main()
