#!/usr/bin/env python3
"""play_trace.py - replay a recorded host game under valgrind's callgrind: which functions
play runs, how often, and at what cost, for sizing a native/bytecode split
(docs/PLAY-TRACE.md).

usage: tools/measure/trace/play_trace.py LOG.json OUT.callgrind [--upto N] [--timeout S]

LOG.json is a tools/parity/host.py game (build/parity/*.json). Its keys are typed, one
logged command at a time, into tools/host-build.sh --clang-cg's build (no inlining, no
sibling calls: each C call is one the C64 makes too), and after each command the
generator's state is checked against the log's: the same state means the same game as the
one recorded, so a log made on --clang's build replays here (a log whose commands have no
sync 'v', BotHack's b1, is kept in step by the generator alone, which does not show that a
command that draws nothing has finished; the screen is not compared). A difference stops the
run (exit 2) with the command's number. The game is then killed: callgrind writes its
counts when the program ends, and SIGTERM ends it cleanly enough for that (valgrind dumps on
a fatal signal).

Needs valgrind, pexpect, and tools/host-build.sh --clang-cg.
"""
import argparse
import json
import os
import signal
import sys
import time

import pexpect

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "parity"))
import common  # noqa: E402
from vt import Screen  # noqa: E402

SYNCED = r"NetHack Version \d[^\r\n]*\."


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("log")
    ap.add_argument("out")
    ap.add_argument("--upto", type=int, help="stop after this many logged commands")
    ap.add_argument("--timeout", type=float, default=300,
                    help="seconds to wait for one command under valgrind (default 300)")
    a = ap.parse_args()
    d = json.load(open(a.log))
    entries = d["log"][:a.upto] if a.upto else d["log"]
    tag = "trace-" + os.path.splitext(os.path.basename(a.log))[0]
    prog, args, env, rnglog = common.host_game(tag, wizard=d.get("wizard", False),
                                               install="host-cg-install")
    os.chmod(prog, 0o755)       # the install is setuid, which valgrind will not run
    vg = ["--tool=callgrind", "--callgrind-out-file=" + os.path.abspath(a.out),
          "--compress-strings=no", "--compress-pos=no", "--dump-instr=yes"]
    c = pexpect.spawn("valgrind", vg + [prog] + args, env=env, encoding="latin-1",
                      dimensions=(25, 80), timeout=a.timeout)
    c.delaybeforesend = None
    scr = Screen()

    def drain(t):
        try:
            while True:
                c.expect(r".+", timeout=t)
                scr.feed(c.before + c.after)
        except (pexpect.TIMEOUT, pexpect.EOF):
            pass

    c.expect("Shall I pick")
    scr.feed(c.before + c.after)
    t0 = time.time()
    sent = checked = 0
    for n, e in enumerate(entries):
        want = e.get("rng")
        c.send(e["keys"])
        sent += 1
        if e.get("eof") or e.get("stuck"):
            drain(2.0)          # the game's end (or a stuck bot): its keys, no state to check
            break
        if "v" in e["keys"] and not d.get("bot"):
            try:
                c.expect(SYNCED, timeout=a.timeout)
                scr.feed(c.before + c.after)
            except pexpect.TIMEOUT:
                print("command %d: no version line in %d s" % (n, a.timeout))
        drain(0.2)
        got = common.last_draw(rnglog)
        for _ in range(100):
            if not want or (got and list(got[:2]) == list(want[:2])):
                break
            drain(0.3)
            got = common.last_draw(rnglog)
        if want and not (got and list(got[:2]) == list(want[:2])):
            print("command %d (keys %r): generator %s, the log has %s" % (n, e["keys"], got, want))
            print(scr.text())
            c.kill(signal.SIGTERM)
            sys.exit(2)
        checked += 1 if want else 0
        if n % 200 == 0:
            print("command %d of %d, %.0f s" % (n, len(entries), time.time() - t0), flush=True)
    print("typed %d of the log's %d commands; the generator's state matched the log's after "
          "each of the %d that have one, %.0f s" % (sent, len(entries), checked, time.time() - t0))
    if c.isalive():
        c.kill(signal.SIGTERM)
        c.expect(pexpect.EOF, timeout=600)
    c.close()
    if not os.path.exists(a.out):
        sys.exit("callgrind wrote no %s" % a.out)


if __name__ == "__main__":
    main()
