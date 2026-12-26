#!/usr/bin/env python3
"""arcs.py - the call profile the bank planners read (tools/bank/warmplan.py --profile, as
tools/profile_play.py writes it: {"arcs": {caller: {callee: calls}}, "keys": K}) from the
play trace's callgrind files (tools/measure/trace/play_trace.py, docs/PLAY-TRACE.md), and a
size graph (--graph) from a build's map.

usage: tools/measure/trace/arcs.py OUT.json TRACE.cg... [--per 600] [--logs build/parity]
       tools/measure/trace/arcs.py --graph MAP OUT.json

Each game counts as --per commands (its calls scaled by per / its commands, the commands
counted from its parity log, build/parity/NAME.json): games weigh alike, so a long game
does not outvote the others, and "keys" is per times the games. Only the game's own
functions (the nethack object) and the calls between them count, by name: a static
function's name is shared by the files that have one, as the planners key them.

--graph writes {"functions": {name: {"size": bytes}}} from MAP's code ranges (a banked
function's NATIVE_CODE lines), the sizes the planners check bank room with.
"""
import argparse
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cgparse  # noqa: E402


def commands(log):
    d = json.load(open(log))
    return sum(1 for e in d["log"] if not (e.get("eof") or e.get("stuck")))


def graph(mapfile, out):
    size = {}
    for m in re.finditer(r"^[0-9a-f-]{2}:([0-9a-f]{4}) - ([0-9a-f]{4}) : ([^,]+), NATIVE_CODE",
                         open(mapfile, errors="replace").read(), re.M):
        size[m.group(3)] = max(size.get(m.group(3), 0), int(m.group(2), 16) - int(m.group(1), 16))
    json.dump({"functions": {k: {"size": v} for k, v in sorted(size.items())}}, open(out, "w"))
    print("%d functions' sizes from %s" % (len(size), mapfile))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out")
    ap.add_argument("traces", nargs="*")
    ap.add_argument("--per", type=int, default=600)
    ap.add_argument("--logs", default="build/parity")
    ap.add_argument("--graph", metavar="MAP")
    a = ap.parse_args()
    if a.graph:
        return graph(a.graph, a.out)
    arcs = collections.defaultdict(collections.Counter)
    for path in a.traces:
        name = os.path.splitext(os.path.basename(path))[0]
        n = commands(os.path.join(a.logs, name + ".json"))
        pr = cgparse.parse(path)
        scale = a.per / n
        k = 0
        for (caller, callee), (calls, _) in pr.edges.items():
            if caller[0] != "nethack" or callee[0] != "nethack" or caller[2] == callee[2]:
                continue
            arcs[caller[2]][callee[2]] += calls * scale
            k += calls
        print("%s: %d commands, %d calls between game functions" % (name, n, k))
    out = {"arcs": {c: {f: round(v, 1) for f, v in d.items() if v >= 0.05}
                    for c, d in arcs.items()},
           "keys": a.per * len(a.traces), "source": [os.path.basename(p) for p in a.traces]}
    json.dump(out, open(a.out, "w"))
    print("%d callers; keys %d" % (len(out["arcs"]), out["keys"]))


if __name__ == "__main__":
    main()
