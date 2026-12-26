#!/usr/bin/env python3
"""split.py - from play_trace.py's profiles, how fast NetHack would play with some of its
functions native and the rest bytecode, against how many bytes of code that keeps native
(docs/PLAY-TRACE.md).

usage: tools/measure/trace/split.py --train A.cg [A.cg ...] [--test B.cg ...] [--json OUT]

The cost model, all in C64 cycles:

- A function's native cost is its own host instructions (the `nethack` object's, so the
  parity tools' preloads do not count), each weighted by its class (insclass.py) with
  calibrate.py's fitted weights.
- As bytecode it costs BC_RATIO times that (the bytecode bench: 16.2 over 32 cases).
- A call costs extra when it crosses between native and bytecode (CROSS, the bench's entry
  and exit beyond the instructions run) or stays in bytecode (BB_CALL, assumed: the
  interpreter's call and return were not timed separately).
- libc's work for the game (the inclusive cost of the game's calls into it) is reported,
  not modelled: on the C64 it is Oscar64's runtime and stays native in any split. The
  random-number calls go to the parity preload (its cost, a backtrace a draw, is left out).
- A function with no C64 size is the host's platform code (termcap.c, whose place the C64's
  video.c takes; unixmain.c): counted as native in every split.

The split is greedy: starting from all bytecode, the function whose move to native saves the
most cycles per byte added (its native size less its bytecode size) moves next, with its
calls' crossing costs recomputed against the functions already native. Chosen on the --train
profiles; the --test profiles are scored with the same choices, to see whether a split
picked on some games holds on others.
"""
import argparse
import collections
import heapq
import json
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools", "measure"))
import cgparse  # noqa: E402
import insclass  # noqa: E402
from bytecode_model import native_sizes  # noqa: E402

EXE = os.path.join(ROOT, "build", "host-cg-install", "nethackdir", "nethack")
CALIB = os.path.join(ROOT, "build", "trace", "calibrate.json")
BC_SIZES = os.path.join(ROOT, "docs", "data", "bytecode-encoder-2026-12-26", "results.json")
NATIVE_MAP = os.path.join(ROOT, "build", "bank-c64-near2", "nethack.error.map")
GAME = "nethack"
PRELOADS = ("rngtrace.so", "clock.so", "wizpw.so")
_CLONE = re.compile(r"\.(specialized|isra|constprop|part|cold)\.\d+$")
BC_RATIO = 16.2
CROSS = 360
BB_CALL = 200
BUDGETS = [0, 4096, 8192, 16384, 24576, 32768, 49152, 65536, 98304, 131072, 196608]


def symbols(exe):
    """{name: address} of the executable's functions"""
    out = subprocess.run(["nm", "--defined-only", exe], check=True, capture_output=True,
                         text=True).stdout
    r = collections.defaultdict(list)
    for line in out.split("\n"):
        p = line.split()
        if len(p) == 3 and p[1] in "tT":
            r[p[2]].append(int(p[0], 16))
    return r


def load_offset(pr, syms):
    """callgrind's instruction addresses less the file's: the commonest difference between
    a function's lowest executed address and its symbol's (a function's entry always runs).
    0 in every profile so far (callgrind writes them relative to the object)"""
    votes = collections.Counter()
    for k, cnt in pr.instr.items():
        if k[0] == GAME and k[2] in syms and len(syms[k[2]]) == 1 and cnt:
            votes[min(cnt) - syms[k[2]][0]] += 1
    off, n = votes.most_common(1)[0]
    assert n > 0.8 * sum(votes.values()), votes.most_common(3)
    return off


class Game:
    """one profile's (or several's) costs: per function native cycles and calls, and edges"""

    def __init__(self, paths, cls, weights, sized):
        self.pr = cgparse.Profile()
        for p in paths:
            self.pr.add(cgparse.parse(p))
        self.paths = paths
        syms = symbols(EXE)
        off = load_offset(self.pr, syms)
        self.native = {}
        self.classes = collections.Counter()
        for k, cnt in self.pr.instr.items():
            if k[0] != GAME:
                continue
            by = insclass.split(cnt, cls, off)
            self.classes.update(by)
            self.native[k] = sum(by[c] * weights[c] for c in insclass.CLASSES)
        self.calls = {k: n for k, n in self.pr.calls.items() if k[0] == GAME}
        self.edges = {(a, b): n for (a, b), (n, _) in self.pr.edges.items()
                      if a and a[0] == GAME and b[0] == GAME}
        self.platform = {k for k in self.native if not sized(k)}
        self.libc = collections.Counter()
        self.libc_calls = collections.Counter()
        self.preload_calls = collections.Counter()
        for (a, b), (n, ir) in self.pr.edges.items():
            if not (a and a[0] == GAME) or b[0] == GAME or b[0].startswith("ld-linux"):
                continue
            if b[2].startswith("__libc_start"):      # _start calling the whole game
                continue
            if b[0] in PRELOADS:
                self.preload_calls[b[2]] += n
            else:
                self.libc[b[2]] += ir
                self.libc_calls[b[2]] += n
        self.ir_game = sum(sum(c.values()) for k, c in self.pr.instr.items() if k[0] == GAME)

    def cost(self, native_set):
        """C64 cycles of the game's own code with native_set native and the rest bytecode"""
        t = 0.0
        for k, c in self.native.items():
            t += c if k in native_set or k in self.platform else BC_RATIO * c
        for (a, b), n in self.edges.items():
            na = a in native_set or a in self.platform
            nb = b in native_set or b in self.platform
            if na != nb:
                t += n * CROSS
            elif not na:
                t += n * BB_CALL
        return t


class Merged:
    """several games' costs, each scaled by one over its own all-native cost, so that every
    game counts the same however long it ran"""

    def __init__(self, games):
        self.native = collections.Counter()
        self.edges = collections.Counter()
        self.calls = collections.Counter()
        self.platform = set()
        for g in games:
            w = 1.0 / g.cost(set(g.native))
            for k, c in g.native.items():
                self.native[k] += w * c
            for e, n in g.edges.items():
                self.edges[e] += w * n
            for k, n in g.calls.items():
                self.calls[k] += n
            self.platform |= g.platform

    cost = Game.cost


def sizes():
    bc = json.load(open(BC_SIZES))["sizes"]
    nat = native_sizes(NATIVE_MAP)
    return bc, nat


def size_of(k, bc, nat):
    """(native bytes, bytecode bytes) of a profile's function; one Oscar64 inlined everywhere
    has no native size of its own and is given its bytecode size over 0.357 (the game's
    ratio)"""
    name, src = _CLONE.sub("", k[2]), os.path.splitext(k[1])[0]
    b = bc.get("%s@%s" % (name, src), bc.get(name))
    if b is None:
        return None
    n = nat.get(name)
    return (n if n else round(b / 0.357)), b


def greedy(g, bc, nat):
    """the functions in the order the greedy split makes them native, with the cost after each"""
    fns = [k for k in g.native if size_of(k, bc, nat)]
    sz = {k: size_of(k, bc, nat) for k in fns}
    out_e = collections.defaultdict(list)
    for (a, b), n in g.edges.items():
        out_e[a].append((b, n))
        out_e[b].append((a, n))
    native = set(g.platform)

    def gain(k):
        """cycles saved by making k native, given the current native set"""
        s = (BC_RATIO - 1) * g.native[k]
        for other, n in out_e[k]:
            if other == k:           # a recursive call, listed twice: BB_CALL saved once
                s += n * BB_CALL / 2
                continue
            if other in native:      # a crossing becomes a native call
                s += n * CROSS
            else:                    # a bytecode call becomes a crossing
                s += n * (BB_CALL - CROSS)
        return s

    def score(k):
        extra = max(sz[k][0] - sz[k][1], 1)
        return gain(k) / extra

    heap = [(-score(k), k) for k in fns]
    heapq.heapify(heap)
    stamp = dict.fromkeys(fns, 0)
    order = []
    while heap:
        s, k = heapq.heappop(heap)
        if k in native:
            continue
        cur = score(k)
        if abs(-s - cur) > 1e-9 * max(1.0, abs(cur)):
            heapq.heappush(heap, (-cur, k))
            continue
        if gain(k) <= 0:
            break
        native.add(k)
        order.append(k)
        for other, _ in out_e[k]:
            if other not in native and other in sz:
                heapq.heappush(heap, (-score(other), other))
    return order, sz


def curve(g, order, sz, label):
    all_native = g.cost(set(g.native))
    rows = []
    native, added = set(), 0
    plat = sum(g.native[k] for k in g.platform)
    i = 0
    for budget in BUDGETS:
        while i < len(order) and added + sz[order[i]][0] - sz[order[i]][1] <= budget:
            native.add(order[i])
            added += sz[order[i]][0] - sz[order[i]][1]
            i += 1
        nat_bytes = sum(sz[k][0] for k in native)
        rows.append({"budget": budget, "functions": len(native), "native_bytes": nat_bytes,
                     "cycles": g.cost(native), "slowdown": g.cost(native) / all_native})
    return {"label": label, "all_native": all_native, "all_bytecode": g.cost(set()),
            "platform": plat, "rows": rows}


def plat_share(c):
    return c["platform"] / c["all_native"]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--train", nargs="+", required=True)
    ap.add_argument("--test", nargs="*", default=[])
    ap.add_argument("--pool", action="store_true",
                    help="train on the --train profiles' raw sum (a long game counts more) instead "
                         "of each game weighted alike")
    ap.add_argument("--loo", action="store_true",
                    help="also, for each --train profile, the split chosen on the others, scored on it")
    ap.add_argument("--commands", nargs="*", type=int, default=[],
                    help="logged commands of each --train then --test profile, for per-command figures")
    ap.add_argument("--json")
    ap.add_argument("--bc-ratio", type=float, default=BC_RATIO,
                    help="bytecode's cycles over native's (default %(default)s: the bench)")
    ap.add_argument("--cross", type=float, default=CROSS,
                    help="extra cycles for a call between native and bytecode (default %(default)s)")
    ap.add_argument("--bb-call", type=float, default=BB_CALL,
                    help="extra cycles for a call from bytecode to bytecode (default %(default)s)")
    ap.add_argument("--quiet", action="store_true", help="no list of the hottest functions")
    a = ap.parse_args()
    globals().update(BC_RATIO=a.bc_ratio, CROSS=a.cross, BB_CALL=a.bb_call)
    cal = json.load(open(CALIB))["summary"]["weights"]
    cls = insclass.classify(EXE)
    bc, nat = sizes()

    def sized(k):
        return size_of(k, bc, nat) is not None
    each = {p: Game([p], cls, cal, sized) for p in a.train + a.test}
    train = Game(a.train, cls, cal, sized) if a.pool else Merged([each[p] for p in a.train])
    order, sz = greedy(train, bc, nat)
    games = [("train", train)] + [(os.path.basename(p), each[p]) for p in a.train + a.test]
    res = {"weights": cal, "bc_ratio": a.bc_ratio, "cross": a.cross, "bb_call": a.bb_call,
           "train": a.train, "order": [list(k) for k in order], "games": []}
    loo = {}
    if a.loo:
        for p in a.train:
            rest = [each[q] for q in a.train if q != p]
            o2, _ = greedy(Merged(rest), bc, nat)
            loo[p] = curve(each[p], o2, sz, os.path.basename(p) + " (chosen on the others)")
    res["loo"] = list(loo.values())
    for label, g in games:
        c = curve(g, order, sz, label)
        if isinstance(g, Merged):
            print("train (%s, each game alike): all bytecode %.2f times all-native"
                  % (", ".join(os.path.basename(p) for p in a.train), c["all_bytecode"] / c["all_native"]))
            for r in c["rows"]:
                print("  native budget %6d: %4d functions, %7d native bytes, %.2f times all-native"
                      % (r["budget"], r["functions"], r["native_bytes"], r["slowdown"]))
            res["games"].append(c)
            continue
        c["host_ir_game"] = g.ir_game
        c["classes"] = dict(g.classes)
        c["libc_ir"] = sum(g.libc.values())
        c["libc_top"] = [(n, ir, g.libc_calls[n]) for n, ir in g.libc.most_common(15)]
        c["calls"] = sum(g.calls.values())
        c["preload_calls"] = dict(g.preload_calls)
        res["games"].append(c)
        print("%s: game code %.1f M host instructions; all native %.1f M C64 cycles, all bytecode "
              "%.1f M (%.1f times; platform %.1f%%); libc for the game %.1f M host instructions"
              % (label, g.ir_game / 1e6, c["all_native"] / 1e6, c["all_bytecode"] / 1e6,
                 c["all_bytecode"] / c["all_native"], 100 * plat_share(c), c["libc_ir"] / 1e6))
        print("  libc: " + ", ".join("%s %.1fM/%d" % (n, ir / 1e6, k) for n, ir, k in c["libc_top"][:8]))
        for r in c["rows"]:
            print("  native budget %6d: %4d functions, %7d native bytes, %.2f times all-native"
                  % (r["budget"], r["functions"], r["native_bytes"], r["slowdown"]))
    for c in loo.values():
        print(c["label"] + ": " + ", ".join("%dK %.2f" % (r["native_bytes"] // 1024, r["slowdown"])
                                           for r in c["rows"]))
    if a.quiet:
        if a.json:
            json.dump(res, open(a.json, "w"), indent=1)
        return
    top = train.native
    tot = sum(top.values())
    calls = train.calls
    print("hottest functions (train), share of all-native cycles:")
    acc = 0
    for k, v in sorted(top.items(), key=lambda kv: -kv[1])[:40]:
        acc += v
        s = sz.get(k)
        print("  %-28s %-12s %5.1f%% (cum %5.1f%%) calls %8d  native %5s bc %5s"
              % (k[2], k[1], 100 * v / tot, 100 * acc / tot, calls.get(k, 0),
                 s[0] if s else "-", s[1] if s else "-"))
    if a.json:
        json.dump(res, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
