"""The tables of docs/BYTECODE-VM6502.md from vmbench's three result files
(results.json, results-oscarbc.json, results-count.json in the given directory)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vmbench  # noqa: E402


def fa(x):
    k, v = x
    if k == "s":
        v = json.dumps(v)[1:-1]
        return '"%s"' % (v if len(v) <= 24 else v[:22] + "…")
    if k == "c":
        ch = chr(v) if isinstance(v, int) else v
        return "'%s'" % ch if ch.isprintable() else str(ord(ch))
    if k == "l":
        return "%dL" % v
    return str(v)


def main(d):
    t, o, c = (json.load(open(os.path.join(d, f))) for f in
               ("results.json", "results-oscarbc.json", "results-count.json"))
    tr, orr, cr = t["results"], o["results"], c["results"]
    assert len(tr) == len(orr) == len(cr), "the three runs have different case lists"
    for a, b, k in zip(tr, orr, cr):
        assert a["case"] == b["case"] == k["case"] and a["args"] == b["args"] == k["args"], a["case"]
        for x in (a, b, k):
            assert x["ok"] and not x["err"], "case %s failed" % x["case"]
    e, ne, oe = tr[-1]["bytecode"], tr[-1]["native"], orr[-1]["native"]
    print("Empty call from C: native %d, Oscar64 -bc %d, ours %d cycles\n" % (ne, oe, e))
    print("| Case | Instructions | Native | Ours | × native | Oscar64 `-bc` | × native |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    T = [0, 0, 0, 0]
    for a, b, k in zip(tr[:-1], orr[:-1], cr[:-1]):
        n, ours, ob = a["native"] - ne, a["bytecode"] - e, b["native"] - oe
        T = [T[0] + k["bytecode"], T[1] + n, T[2] + ours, T[3] + ob]
        print("| `%s(%s)` | %d | %d | %d | %.1f | %d | %.1f |" % (
            a["case"], ", ".join(fa(x) for x in a["args"]), k["bytecode"], n, ours, ours / n,
            ob, ob / n))
    n = len(tr) - 1
    print("| **All %d** | %d | %d | %d | **%.1f** | %d | **%.1f** |" % (
        n, T[0], T[1], T[2], T[2] / T[1], T[3], T[3] / T[1]))
    R = [sum(a["native"] for a in tr[:-1]), sum(a["bytecode"] for a in tr[:-1]),
         sum(b["native"] for b in orr[:-1])]
    print("| All %d, calls included | | %d | %d | %.1f | %d | %.1f |" % (
        n, R[0], R[1], R[1] / R[0], R[2], R[2] / R[0]))
    # the empty call runs 2 instructions (K, RETW): take them off each case's count too
    ins = T[0] - 2 * n
    print("\ncycles per instruction: ours %.1f, native %.1f (%d instructions)\n" % (
        T[2] / ins, T[1] / ins, ins))
    a, b = t["oscar_sizes"], o["oscar_sizes"]
    codes, blobs, omap, ctx, directory, m = vmbench.build_code()
    print("| Function | Native | Oscar64 `-bc` | Ours |")
    print("|---|---:|---:|---:|")
    for k in sorted(a):
        print("| `%s` | %d | %d | %d |" % (k, a[k], b[k], len(blobs[k])))
    sa, sb, so = sum(a.values()), sum(b.values()), sum(len(blobs[k]) for k in a)
    print("| **All %d** | %d | %d (%.2f) | %d (%.2f) |" % (len(a), sa, sb, sb / sa, so, so / sa))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else vmbench.OUT)
