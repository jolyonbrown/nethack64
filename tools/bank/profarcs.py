"""profarcs.py - the play profile's calls, named as the link names them (for warmplan, planfix).

The profile (tools/profile_play.py, or tools/measure/trace/arcs.py) comes from the host
game, compiled by gcc or clang: its functions are the source's.  The C64 link differs in two
ways, and a planner that misses them costs a hot call at nothing:

- Oscar64 inlines static functions, so some never reach the link: mkmap.c's pass_one,
  pass_two and pass_three are inside mkmap(), and their 108,000 calls to get_map (2026-12-26,
  per key in the profile) were mkmap's.  A plan that read them as calls from resident code
  put mkmap and get_map in two REU banks: q1's first Mines level then took 106,094 jiffies on
  the C64, not 11,139, every get_map call copying two 16 KB banks.  Here the calls such a
  function makes become its callers', shared out as its callers call it; the calls into it
  go (they run inside the caller).
- Whole-program builds rename a static function that shares a name with another file's
  (rank_of becomes rank_of__x118): a profile name that the link lacks, and one renamed copy of
  it has, becomes that copy's name.  A name with several renamed copies stays as it is.

A name the link lacks with no known caller keeps its calls (read as resident, as before).

    tools/bank/profarcs.py PROFILE GRAPH [--top N]

prints what the folding did (the planners print its one-line summary): each renamed name,
each folded one with the calls into it and out of it, and the absent names kept, so that a
blind spot like mkmap's shows before a link is spent on it.
"""
import argparse
import collections
import json


def load_arcs(path, linked, report=None):
    """{caller: Counter{callee: calls}} from a profile, folded onto the link's names.
    report, a dict if given, gets "total" (the profile's call weight), "renamed" {profile
    name: link name}, "folded" {name: [calls into it, calls out of it, callers]} and
    "kept" {absent name: call weight touching it}."""
    linked = set(linked)
    renamed = collections.defaultdict(list)
    for n in linked:
        if "__x" in n:
            renamed[n.split("__x", 1)[0]].append(n)

    def canon(n):
        if n in linked:
            return n
        c = renamed.get(n)
        return c[0] if c and len(c) == 1 else n

    rep = report if report is not None else {}
    rep.update(total=0, renamed={}, folded={}, kept={})
    arcs = collections.defaultdict(collections.Counter)
    for u, d in json.load(open(path))["arcs"].items():
        for v, n in d.items():
            rep["total"] += n
            for x in (u, v):
                if canon(x) != x:
                    rep["renamed"][x] = canon(x)
            arcs[canon(u)][canon(v)] += n
    for _ in range(64):     # each pass folds every absent name that still has callers
        absent = [x for x in set(arcs) | {v for d in arcs.values() for v in d}
                  if x not in linked]
        changed = False
        for x in sorted(absent):
            callers = {u: d[x] for u, d in arcs.items() if u != x and d.get(x)}
            if not callers:
                continue
            changed = True
            out = arcs.pop(x, collections.Counter())
            total = float(sum(callers.values()))
            rep["folded"][x] = [total, float(sum(out.values())), len(callers)]
            for u, n in callers.items():
                del arcs[u][x]
                for v, m in out.items():
                    if v != x and v != u:
                        arcs[u][v] += m * n / total
        if not changed:
            break
    for u, d in arcs.items():
        for v, n in d.items():
            for x in {u, v} - linked:
                rep["kept"][x] = rep["kept"].get(x, 0) + n
    return arcs


def summary(rep):
    """One line for a planner's output."""
    t = float(rep["total"] or 1)
    f = sum(c[0] + c[1] for c in rep["folded"].values())
    return ("profile in the link's names: %d renamed, %d inlined functions folded into their "
            "callers (%.1f%% of the call weight), %d absent names kept (%.1f%%)"
            % (len(rep["renamed"]), len(rep["folded"]), 100 * f / t,
               len(rep["kept"]), 100 * sum(rep["kept"].values()) / t))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("profile")
    ap.add_argument("graph", help="wholesizes.py's graph: the link's function names")
    ap.add_argument("--top", type=int, default=20)
    a = ap.parse_args()
    prof = json.load(open(a.profile))
    keys = float(prof.get("keys") or 1)
    rep = {}
    load_arcs(a.profile, json.load(open(a.graph))["functions"], rep)
    print(summary(rep))
    print("\nfolded (calls a key: into it, out of it; callers), heaviest first:")
    for x, (i, o, c) in sorted(rep["folded"].items(), key=lambda kv: -(kv[1][0] + kv[1][1]))[:a.top]:
        print("  %-32s %10.1f %10.1f  %d" % (x, i / keys, o / keys, c))
    print("\nrenamed:")
    for x, y in sorted(rep["renamed"].items())[:a.top]:
        print("  %-32s -> %s" % (x, y))
    print("\nabsent, kept as resident (calls a key):")
    for x, n in sorted(rep["kept"].items(), key=lambda kv: -kv[1])[:a.top]:
        print("  %-32s %10.1f" % (x, n / keys))


if __name__ == "__main__":
    main()
