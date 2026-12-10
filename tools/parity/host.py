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

--yes-after REGEX answers a --More-- whose message matches with a space and then y: for a
prompt that takes any key, so that the bot's 'v' would answer it (wizard mode's "You are
currently 0 and require 20." before "adjust?", the quest leader's test of alignment). --bot-after plays the bot for --cmds commands after the --script (a script alone stops
there). --shop makes it a shopper too: it also travels to a door ('_', then '+' a few
times: getpos() moves to the next door each time), opens a closed door next to it, picks up (','), pays ('p') and drops
('d', answering the object prompt with one of the letters offered, not '$'), attacks a
monster next to it only now and then (a town's are mostly peaceful), and answers yes to
"Pay?" and "Sell it?", so that in a town it goes into shops, buys, sells and runs up bills; it does not head for
'>'.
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
    ap.add_argument('--bot-after', action='store_true',
                    help='after the --script, the bot for --cmds commands')
    ap.add_argument('--shop', action='store_true',
                    help="the bot also picks up, pays and drops, and says yes to paying and selling")
    ap.add_argument('--yes-after', metavar='REGEX',
                    help="after a --More-- whose message matches, y (say, 'require \\d+': wizard "
                         "mode's quest alignment, then its any-key 'adjust?')")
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

    dropping = []     # the bot's 'd' waits for its object prompt

    def command(keys, sync=True):
        """keys, then 'v' (with sync False, only after the first prompt: the bot's 'd', whose
        object prompt would take it); answers prompts; logs the screen once the version line
        is up"""
        send(keys + ('v' if sync else ''))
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
            if i == 1 and a.yes_after and re.search(a.yes_after, child.before[-120:]):
                send(' y')
            elif i == 1:
                send(' ')
            elif i == 3 and 'pray' in child.before[-60:]:
                send('y')
            elif i == 3 and a.shop and re.search(r'Pay\?|Sell it\?', child.before[-80:]):
                send('y')
            elif i == 7 and a.shop and dropping:
                dropping.clear()
                offered = re.sub(r'(\w)-(\w)', lambda m: ''.join(
                    chr(c) for c in range(ord(m.group(1)), ord(m.group(2)) + 1)), child.match.group(1))
                offered = offered.replace('-', '').replace('$', '')     # keep the gold to shop with
                send(rnd.choice(offered) if offered else '\x1b')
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
    if a.script is not None and a.bot_after:
        a.script = None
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
        doors = [d for d in DIRS if hx >= 0 and 1 <= hy + d[1] < 22 and 0 <= hx + d[0] < len(rows[hy + d[1]])
                 and rows[hy + d[1]][hx + d[0]] == '+' and 0 in d]
        r = rnd.random()
        dl = re.search(r'Dlvl:(\d+)', st)
        if a.wizard and a.descend and n and n % a.descend == 0 and dl:
            k = '\x16%d\r' % (int(dl.group(1)) + 1)
        elif hp and int(hp.group(1)) * 7 <= int(hp.group(2)) and not prayed:
            k, prayed = '#pray\r', True
        elif adj and (not a.shop or r < 0.3):     # a town's gnomes and watchmen are peaceful
            k = 'F' + DIRS[adj[0]]
        elif '>' in ''.join(rows[1:22]) and r < 0.9 and not a.shop:
            ok = command('_>.')
            n += 1
            k = '>'
        elif a.shop and doors and r < 0.7:
            k = 'o' + DIRS[doors[0]]
        elif a.shop and r < 0.10:
            k = '_' + '+' * rnd.randint(1, 12) + '.'
        elif a.shop and r < 0.16:
            k = ','
        elif a.shop and r < 0.20:
            k = 'p'
        elif a.shop and r < 0.24:
            k = 'd'
            dropping.append(True)
        elif r < 0.40:
            k = rnd.choice('HJKLYUBN')
        elif r < 0.78:
            k = rnd.choice('hjklyubn')
        elif r < 0.94:
            k = 's'
        else:
            k = '9s'
        if ok:
            ok = command(k, not dropping)
            n += 1
    json.dump({'seed': a.seed, 'wizard': a.wizard, 'log': log}, open(a.out, 'w'), indent=0)
    levels = sorted(set(int(x) for e in log for x in re.findall(r'Dlvl:(\d+)', e['screen'])))
    print('%d commands logged, %d keys; Dlvl seen %s%s' % (
        len(log), sum(len(e['keys']) for e in log), levels, '' if ok else '; the game ended'))


if __name__ == '__main__':
    main()
