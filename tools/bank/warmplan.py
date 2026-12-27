#!/usr/bin/env python3
"""warmplan.py - keep the host game's hot calls off the REU banks (ADR-0008).

usage: tools/bank/warmplan.py --plan P --map M --graph G [--profile PROF] --out P2
                              [--min-calls 60] [--slack 256] [--moves 400] [--cart-call 0.01] [--window 20]

A bank of 64 and above lives in the REU: the bank call routine copies its 16 KB into the
window when a call enters it, and again when a call from it returns there, about 16 ms
each.  From the host game's profile (tools/profile_play.py: caller, callee, calls) this
counts the copies a plan costs, then moves functions one at a time: the one in an REU
bank that causes the most copies goes into the cartridge bank (1-63) it calls or is
called from most, and if that bank has no room, the coldest functions there (those whose
moving to the REU costs the fewest copies, and less than the move saves) go to the
function's old bank, or another REU bank with room (--add-banks opens empty ones).  It stops when no function causes --min-calls copies or more.  Sizes
come from wholesizes.py's graph (G), bank fill from the build's map (M); planfix.py repairs
what the next build overflows.
A function the plan's "cartridge" list names (or its file) is never moved out to the REU,
and the HAL's files (PINNED_FILES) are not moved at all.

The profile comes in the link's names (profarcs.py: inlined functions' calls are their
callers', renamed statics their copies').  --cart-call N also costs a call between two
cartridge banks, at N copies (0.01: about 160 cycles of nh_bankcall and nh_map against a
copy's 16,450), and lets cartridge functions move too: s1's pet searches spent 17% of the
C64's time in bank calls (docs/C64-PROFILE.md).  --window is how many of the costliest
functions each move tries; at 20 the 0.01 run stopped after 10 moves, at 400 it made 108.
"""
import argparse
import collections
import json
import re

from profarcs import load_arcs, summary

BANK = 16384
# never moved, as planfix.py's PINNED_FILES: the HAL's files stay in their bank (their public
# functions switch the I/O in and call static helpers that expect it; a call to another bank
# switches it out). A warmplan run without this (2026-11-27) scattered vdc80.c's s80_putca
# and sys128.c's sys_waitkey into REU banks.
PINNED_FILES = ("vdc80.c", "sys128.c")
LINE = re.compile(r"^([0-9a-f]{2}):([0-9a-f]{4,5}) - ([0-9a-f]{4,5}) : ([^,]+), (\w+):nhbank_(\d+)")


def on_cartridge(plan, key):
    """Whether the plan's "cartridge" list names this function ("file.c:fn") or its file:
    code the host game's profile never sees run (the port's RAM disk, heap and tty; the
    save path) and that the C128 calls often, which must not go to an REU bank, where
    each call can cost a 16 KB copy (docs/data/loads-c128fc51d-2026-11-27.txt)"""
    names = plan.get("cartridge", {}).get("names", ())
    return key in names or key.split(":", 1)[0] in names


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--plan", required=True)
    ap.add_argument("--map", required=True)
    ap.add_argument("--graph", required=True)
    ap.add_argument("--profile", default="build/profile-arcs.json")
    ap.add_argument("--out", required=True)
    ap.add_argument("--min-calls", type=int, default=60)
    ap.add_argument("--slack", type=int, default=256)
    ap.add_argument("--moves", type=int, default=400)
    ap.add_argument("--cart-call", type=float, default=0.0,
                    help="a call between two cartridge banks, in REU copies (about 0.01: 160 "
                         "cycles of nh_bankcall and nh_map, against 16,450 for a copy); 0 "
                         "leaves cartridge functions where they are")
    ap.add_argument("--window", type=int, default=20,
                    help="how many of the costliest functions to try each move")
    ap.add_argument("--add-banks", default="",
                    help="comma-separated empty REU banks the evicted functions may go to")
    a = ap.parse_args()

    plan = json.load(open(a.plan))
    funcs = json.load(open(a.graph))["functions"]
    size = {k: v["size"] for k, v in funcs.items()}
    key = {k.split(":")[1]: k for k in plan["banks"]}
    bank = {k.split(":")[1]: b for k, b in plan["banks"].items()}
    fixed = set(plan.get("resident_glue", []))
    used = collections.Counter()
    for line in open(a.map, errors="replace"):
        m = LINE.match(line)
        if m:
            used[int(m.group(6))] += int(m.group(3), 16) - int(m.group(2), 16)
    prof = json.load(open(a.profile))
    keys = prof.get("keys") or 1
    calls = collections.defaultdict(collections.Counter)   # f -> partner -> calls either way
    arcs = []
    rep = {}
    for caller, d in load_arcs(a.profile, funcs, rep).items():   # inlined and renamed: profarcs.py
        for callee, n in d.items():
            if caller != callee:
                arcs.append((caller, callee, n))
                calls[caller][callee] += n
                calls[callee][caller] += n

    print(summary(rep))

    def copies(c, f, bc, bf):
        """REU copies of n calls from c (in bank bc) to f (in bf); None is resident."""
        if bc is None or bf is None or bc == bf:
            return 0
        return (bf >= 64) + (bc >= 64) or a.cart_call

    def reu_copies():
        return sum(n * ((bank[c] >= 64) + (bank[f] >= 64)) for c, f, n in arcs
                   if bank.get(c) is not None and bank.get(f) is not None and bank[c] != bank[f])

    def cart_calls():
        return sum(n for c, f, n in arcs if bank.get(c) is not None and bank.get(f) is not None
                   and bank[c] != bank[f] and bank[c] < 64 and bank[f] < 64)

    def total():
        return sum(n * copies(c, f, bank.get(c), bank.get(f)) for c, f, n in arcs
                   if bank.get(c) is not None or bank.get(f) is not None)

    def cost_of(g, b):
        """Copies g's calls cost with g in bank b."""
        return sum(n * copies(g, p, b, bank.get(p)) for p, n in calls[g].items())

    reu = sorted(set(b for b in bank.values() if b >= 64 and b not in fixed) |
                 set(int(x) for x in a.add_banks.split(",") if x))
    before, before_r, before_c = total(), reu_copies(), cart_calls()
    moved = []
    for _ in range(a.moves):
        # the function in an REU bank (or with --cart-call any bank) whose calls cost most
        low = 1 if a.cart_call else 64
        cand = [(cost_of(g, bank[g]), g) for g in calls if bank.get(g, 0) >= low and g in size
                and bank[g] not in fixed and key[g].split(":", 1)[0] not in PINNED_FILES]
        if not cand:
            break
        cand.sort(reverse=True)
        done = False
        for w, f in cand[:a.window]:
            if w < a.min_calls:
                break
            old = bank[f]
            # the cartridge bank it calls or is called from most
            partner = collections.Counter()
            for p, n in calls[f].items():
                pb = bank.get(p)
                if pb is not None and pb < 64 and pb not in fixed and pb != bank[f]:
                    partner[pb] += n
            for t, _ in partner.most_common(3):
                gain = w - cost_of(f, t)
                if gain <= 0:
                    continue
                need = used[t] + size[f] + a.slack - BANK
                evict, got = [], 0
                room = collections.Counter({b: BANK - a.slack - used[b] for b in reu})
                room[old] += size[f]
                if need > 0:
                    # the coldest functions of t, by what moving them to the REU costs, each
                    # to `old` if it has room, else to the REU bank with the most. Their costs
                    # are counted with f already in t: costed with f still in the REU, a
                    # partner of f looked cheap to evict, and the two then took turns
                    # evicting each other move after move (rndmonst and uncommon, 2026-12-26)
                    bank[f] = t
                    others = sorted(((cost_of(g, old) - cost_of(g, t), g) for g, b in bank.items()
                                     if b == t and g in size and g != f and size[g] > 0
                                     and not on_cartridge(plan, key[g])
                                     and key[g].split(":", 1)[0] not in PINNED_FILES), key=lambda x: x[0])
                    loss = 0
                    for dl, g in others:
                        if got >= need:
                            break
                        d = old if room[old] >= size[g] else max(reu, key=lambda b: room[b])
                        if room[d] < size[g]:
                            continue
                        room[d] -= size[g]
                        evict.append((g, d))
                        got += size[g]
                        loss += cost_of(g, d) - cost_of(g, t)
                    bank[f] = old
                    if got < need or loss >= gain:
                        continue
                for g, d in evict:
                    bank[g] = d
                    used[t] -= size[g]
                    used[d] += size[g]
                bank[f] = t
                used[old] -= size[f]
                used[t] += size[f]
                moved.append((f, old, t, w, gain, evict))
                done = True
                break
            if done:
                break
        if not done:
            break
    for name, b in bank.items():
        plan["banks"][key[name]] = b
    plan["profile"] = a.profile   # planfix.py's default, so its repairs weigh the same calls
    json.dump(plan, open(a.out, "w"), indent=1, sort_keys=True)
    after = total()
    for f, old, t, w, gain, ev in moved[:40]:
        print("  %-24s %3d -> %2d  saves %7d copies%s" % (f, old, t, gain,
              ("; out: " + ", ".join(g for g, _ in ev[:4]) + (" ..." if len(ev) > 4 else "")) if ev else ""))
    after_r, after_c = reu_copies(), cart_calls()
    print("warmplan: %d moves; REU copies in the profile %d -> %d (%.0f -> %.0f a key, "
          "about %.2f -> %.2f s a key at 16 ms); calls between cartridge banks %d -> %d "
          "(%.0f -> %.0f a key); cost %d -> %d" % (
              len(moved), before_r, after_r, before_r / keys, after_r / keys,
              before_r / keys * 0.0164, after_r / keys * 0.0164,
              before_c, after_c, before_c / keys, after_c / keys, before, after))


if __name__ == "__main__":
    main()
