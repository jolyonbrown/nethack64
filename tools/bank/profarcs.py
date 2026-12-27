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
"""
import collections
import json


def load_arcs(path, linked):
    """{caller: Counter{callee: calls}} from a profile, folded onto the link's names."""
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

    arcs = collections.defaultdict(collections.Counter)
    for u, d in json.load(open(path))["arcs"].items():
        for v, n in d.items():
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
            for u, n in callers.items():
                del arcs[u][x]
                for v, m in out.items():
                    if v != x and v != u:
                        arcs[u][v] += m * n / total
        if not changed:
            break
    return arcs
