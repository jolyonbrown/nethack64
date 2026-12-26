"""cgparse.py - read a callgrind output file (written with --compress-strings=no and
--compress-pos=no, as play_trace.py asks) into per-function costs and call edges.

A function is keyed (object, source file, name): NetHack has static functions of the same
name in different files. `self` is the function's own instructions (Ir), `calls` how many
times it was called, and `edges[(caller, callee)]` is
[calls, inclusive Ir of those calls]. With --dump-instr=yes, `instr[fn][address]` is the
function's own Ir at each instruction (the address as valgrind loaded the program).
"""
import collections
import os
import re

_REC = re.compile(r"'\d+$")      # callgrind's recursion levels (f'2): one function


class Profile:
    def __init__(self):
        self.self = collections.Counter()
        self.calls = collections.Counter()
        self.edges = collections.defaultdict(lambda: [0, 0])
        self.instr = collections.defaultdict(collections.Counter)
        self.total = 0

    def add(self, other):
        self.self.update(other.self)
        self.calls.update(other.calls)
        for k, (n, c) in other.edges.items():
            e = self.edges[k]
            e[0] += n
            e[1] += c
        self.total += other.total
        for k, c in other.instr.items():
            self.instr[k].update(c)


def _base(p):
    return os.path.basename(p) if p else "?"


def parse(path):
    pr = Profile()
    ob = fl = fi = None
    fn = None
    cob = cfl = cfn = None
    pending_calls = None
    npos = 1
    with open(path, encoding="latin-1") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if not line:
                continue
            c0 = line[0]
            if c0.isdigit() or c0 in "+-*":
                parts = line.split()
                cost = int(parts[npos]) if len(parts) > npos else 0
                if pending_calls is not None:
                    callee = (cob or ob, cfl or fl, cfn)
                    e = pr.edges[(fn, callee)]
                    e[0] += pending_calls
                    e[1] += cost
                    pr.calls[callee] += pending_calls
                    pending_calls = None
                    cob = cfl = cfn = None
                else:
                    pr.self[fn] += cost
                    pr.total += cost
                    if npos == 2:
                        pr.instr[fn][int(parts[0], 16)] += cost
                continue
            if line.startswith("positions:"):
                npos = len(line.split()) - 1
                continue
            key, _, val = line.partition("=")
            if key == "ob":
                ob = _base(val)
            elif key == "fl":
                fl = _base(val)
                fi = None
            elif key in ("fi", "fe"):
                fi = _base(val)
            elif key == "fn":
                fn = (ob, fl, _REC.sub("", val))
                cob = cfl = cfn = None
            elif key == "cob":
                cob = _base(val)
            elif key in ("cfi", "cfl"):
                cfl = _base(val)
            elif key == "cfn":
                cfn = _REC.sub("", val)
            elif key == "calls":
                pending_calls = int(val.split()[0])
    _resolve(pr)
    return pr


def _resolve(pr):
    """a callee named under a file it is not defined in (callgrind leaves cfl= out when it is
    the caller's) is moved to the one function of that name and object, if there is one"""
    defined = set(pr.self)
    byname = collections.defaultdict(list)
    for k in defined:
        byname[(k[0], k[2])].append(k)
    remap = {}
    for (_, callee) in list(pr.edges):
        if callee in defined or callee in remap:
            continue
        cand = byname.get((callee[0], callee[2]), [])
        if len(cand) == 1:
            remap[callee] = cand[0]
    if not remap:
        return
    edges = collections.defaultdict(lambda: [0, 0])
    for (a, b), (n, c) in pr.edges.items():
        e = edges[(remap.get(a, a), remap.get(b, b))]
        e[0] += n
        e[1] += c
    pr.edges = edges
    calls = collections.Counter()
    for k, n in pr.calls.items():
        calls[remap.get(k, k)] += n
    pr.calls = calls
    for k in list(pr.instr):
        if k in remap:
            pr.instr[remap[k]].update(pr.instr.pop(k))
