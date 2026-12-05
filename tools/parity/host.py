#!/usr/bin/env python3
"""host.py OUT.json [--cmds N] [--seed S] [--wizard] [--script 'K1|K2|...']: a game on the
reference host build (common.py) played by a bot, or by a script of commands; for every
command it logs the keys sent and, once the game waits again, the screen and the
generator's state. tools/parity/replay.py types the same keys into the C128.

Each command is followed by 'v' (the version command, which takes no game time) to know
when the game waits; prompts on the way are answered as they come (--More-- with space,
a prayer's confirmation with y, anything else with ESC) and those keys are logged too.
The bot attacks a monster next to it (F + direction), prays once when its hit points are
low, goes down any '>' it sees (travel, then '>'), and otherwise runs, steps and searches
at random. In wizard mode a death asks "Die?" and ESC says no, so games can be long, and
--descend N level-teleports one level down every N commands.
"""
import argparse
import json
import os
import random
import re
import sys

import pexpect

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
from vt import Screen  # noqa: E402

SYNCED = r"NetHack Version \d[^\r\n]*\."
MORE = r"--More--"
MENU_END = r"\((end|\d+ of \d+)\) "
YN = r"\[[a-zA-Z$#*-]+\] \([a-zA-Z$#*-]\) "
NAMING = r"Call [^\r\n]*?: |who are you\?\" - |What do you want to name"
DIE = r"Do you want your possessions identified\?"
GETOBJ = r"\[([a-zA-Z$-]+) or \?\*\] "
DIRS = {(-1, 0): 'h', (1, 0): 'l', (0, -1): 'k', (0, 1): 'j',
        (-1, -1): 'y', (1, -1): 'u', (-1, 1): 'b', (1, 1): 'n'}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('out')
    ap.add_argument('--cmds', type=int, default=300)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--wizard', action='store_true')
    ap.add_argument('--descend', type=int, default=0,
                    help='in wizard mode, every N commands level-teleport one level down (^V)')
    ap.add_argument('--script', help="commands separated by '|' (escapes allowed), instead of the bot")
    ap.add_argument('--role', default='vhn',
                    help="the menu letters for role, race, gender and alignment, as far as asked "
                         "(default vhn: a human neutral Valkyrie); '*' picks at random")
    a = ap.parse_args()
    prog, args, env, rnglog = common.host_game('host', wizard=a.wizard)
    child = pexpect.spawn(prog, args, env=env, encoding='latin-1', dimensions=(25, 80), timeout=60)
    child.delaybeforesend = None
    scr = Screen()
    log, sent = [], []

    def send(k):
        sent.append(k)
        child.send(k)

    def expect(pats, timeout=60):
        i = child.expect(pats, timeout=timeout)
        scr.feed(child.before + (child.after if isinstance(child.after, str) else ''))
        return i

    def command(keys):
        """keys, then 'v'; answers prompts; logs the screen once the version line is up"""
        send(keys + 'v')
        for _ in range(300):
            i = expect([SYNCED, MORE, MENU_END, YN, NAMING, DIE, pexpect.EOF, GETOBJ, pexpect.TIMEOUT], 5)
            if i == 0:
                try:
                    while True:
                        expect([r'.+'], 0.3)
                except pexpect.TIMEOUT:
                    pass
                log.append({'keys': ''.join(sent), 'screen': scr.text(), 'rng': common.last_draw(rnglog)})
                sent.clear()
                return True
            if i == 6:
                log.append({'keys': ''.join(sent), 'screen': scr.text(), 'eof': True})
                return False
            if i == 1:
                send(' ')
            elif i == 3 and 'pray' in child.before[-60:]:
                send('y')
            else:
                send('\x1b')
            send('v')       # a prompt may have taken the 'v'
        log.append({'keys': ''.join(sent), 'screen': scr.text(), 'stuck': True})
        return False

    # the start, as the C128 gets it after "Who are you?"
    # Race, gender and alignment are asked only when the role leaves a choice, so the
    # answers are taken in order as the prompts come; the keys go into the log's first entry.
    expect([r"Shall I pick"])
    send('n')
    expect([r"Pick a role"])
    picks = list(a.role)
    send(picks.pop(0))
    while expect([r"Pick the race", r"Pick the gender", r"Pick the alignment", MORE]) != 3:
        send(picks.pop(0) if picks else '*')
    send(' ')
    ok = command('')
    if a.script is not None:
        for c in a.script.split('|'):
            if not ok:
                break
            ok = command(c.encode().decode('unicode_escape'))
    rnd = random.Random(a.seed)
    prayed = False
    n = 0
    while ok and n < a.cmds and a.script is None:
        rows = scr.text().split('\n')
        hx = hy = -1
        for y in range(1, 22):
            if '@' in rows[y]:
                hx, hy = rows[y].index('@'), y
                break
        st = ' '.join(rows[22:])
        hp = re.search(r'HP:(\d+)\((\d+)\)', st)
        adj = [d for d in DIRS if hx >= 0 and 1 <= hy + d[1] < 22 and 0 <= hx + d[0] < len(rows[hy + d[1]])
               and rows[hy + d[1]][hx + d[0]].isalpha()]
        r = rnd.random()
        dl = re.search(r'Dlvl:(\d+)', st)
        if a.wizard and a.descend and n and n % a.descend == 0 and dl:
            k = '\x16%d\r' % (int(dl.group(1)) + 1)
        elif hp and int(hp.group(1)) * 7 <= int(hp.group(2)) and not prayed:
            k, prayed = '#pray\r', True
        elif adj:
            k = 'F' + DIRS[adj[0]]
        elif '>' in ''.join(rows[1:22]) and r < 0.9:
            ok = command('_>.')
            n += 1
            k = '>'
        elif r < 0.40:
            k = rnd.choice('HJKLYUBN')
        elif r < 0.78:
            k = rnd.choice('hjklyubn')
        elif r < 0.94:
            k = 's'
        else:
            k = '9s'
        if ok:
            ok = command(k)
            n += 1
    json.dump({'seed': a.seed, 'wizard': a.wizard, 'log': log}, open(a.out, 'w'), indent=0)
    levels = sorted(set(int(x) for e in log for x in re.findall(r'Dlvl:(\d+)', e['screen'])))
    print('%d commands logged, %d keys; Dlvl seen %s%s' % (
        len(log), sum(len(e['keys']) for e in log), levels, '' if ok else '; the game ended'))


if __name__ == '__main__':
    main()
