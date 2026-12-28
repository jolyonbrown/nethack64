#!/usr/bin/env python3
"""host_replay.py LOG.json [--install DIR] [--stop N]: a host.py game typed again into a host
build, checked command by command against the log: the generator's state and the screen.

For a change to port/ that must not change the game (tools/levl_groups.py's layout, built
on the host with -DNH_LEVL_GROUPS): every recorded game replays in seconds here, against
hours in VICE, and the first command that differs is named.  --install is the build under
build/ (default host-clang-install, the reference the logs were made with).
"""
import argparse
import json
import os
import re
import sys

import pexpect

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
from host import SYNCED  # noqa: E402
from vt import Screen  # noqa: E402


def rows(text):
    """the screen's rows, the version line's build date left out (each build has its own)"""
    return [re.sub(r"last build .*", "last build", r) for r in text.split("\n")]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("log")
    ap.add_argument("--install", default="host-clang-install")
    ap.add_argument("--stop", type=int, default=0)
    a = ap.parse_args()
    d = json.load(open(a.log))
    tag = "hostreplay-" + os.path.splitext(os.path.basename(a.log))[0]
    prog, args, env, rnglog = common.host_game(tag, wizard=d["wizard"], install=a.install)
    child = pexpect.spawn(prog, args, env=env, encoding="latin-1", dimensions=(25, 80), timeout=60)
    child.delaybeforesend = None
    scr = Screen()
    log = d["log"][:a.stop] if a.stop else d["log"]
    if d.get("bot"):
        sys.exit("%s: a %s game, which needs its options file: not replayed here" % (a.log, d["bot"]))
    for n, e in enumerate(log):
        if "rng" not in e:      # w5's last entry: the host game stuck, nothing to compare
            print("all %d commands to the log's last comparable one: the same generator state "
                  "and screens" % n)
            return 0
        child.send(e["keys"])
        try:
            child.expect(SYNCED, timeout=60)
            scr.feed(child.before + child.after)
            while True:
                child.expect(r".+", timeout=0.3)
                scr.feed(child.before + child.after)
        except pexpect.TIMEOUT:
            pass
        except pexpect.EOF:
            print("command %d: the game ended (%d logged)" % (n, len(log)))
            return 0 if n == len(log) - 1 else 2
        rng = common.last_draw(rnglog)
        if rng != e["rng"]:
            print("command %d: generator %s, logged %s" % (n, rng, e["rng"]))
            return 1
        if rows(scr.text()) != rows(e["screen"]):
            print("command %d: the screen differs" % n)
            for k, (x, y) in enumerate(zip(rows(scr.text()), rows(e["screen"]))):
                if x != y:
                    print("  row %2d now   %r\n         logged %r" % (k, x, y))
            return 1
    print("all %d commands: the same generator state and screens" % len(log))
    child.terminate(force=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
