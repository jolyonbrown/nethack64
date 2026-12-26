"""Differential test of the encoder: each function's IR (reference) against its bytecode (VM).

See irexec.py for what is compared.  Per function, several seeds; a run the IR side cannot
finish (undefined behaviour, or the step budget on random data) is inconclusive.
"""
import collections, random
import irexec
from irexec import UB, Budget, sx, m


def global_addresses(fn):
    mod = fn.module
    names = []
    for b in fn.blocks:
        for i in b.insts:
            for a in i.args:
                if a.kind == "global" and a.name not in names:
                    names.append(a.name)
    gaddr, p = {}, 0x1000
    for n in names:
        g = mod.globals.get(n.split("@")[0]) or mod.globals.get(n)
        size = 2
        if g is not None:
            try:
                size = max(1, mod.layout.size(g.ty))
            except Exception:
                size = 2
        size = min(size, 0x1800)
        p = (p + 1) & ~1
        gaddr[n] = p
        p += size
        if p > 0xC000:
            p = 0x1000
    return gaddr


def expect_cells(typed):
    """The cells and comparison masks an IR call argument list should appear as."""
    cells, masks = [], []
    for k, v in typed:
        if k == "w":
            cells.append(v & 0xFFFF); masks.append(0xFFFF)
        elif k == "l":
            cells += [v & 0xFFFF, (v >> 16) & 0xFFFF]; masks += [0xFFFF, 0xFFFF]
        elif k == "q":
            cells += [(v >> (16 * j)) & 0xFFFF for j in range(4)]; masks += [0xFFFF] * 4
        elif k == "bS":
            cells.append(sx(v, 8) & 0xFFFF); masks.append(0xFFFF)
        elif k == "bZ":
            cells.append(v & 0xFF); masks.append(0xFFFF)
        else:
            cells.append(v & 0xFF); masks.append(0xFF)
    return cells, masks


def compare(fn, ir_res, vm_res):
    (r1, log1, mem1), (r2, log2, mem2) = ir_res, vm_res
    if fn.ret is not None and fn.ret.kind != "void":
        t = fn.ret
        bits = t.bits if t.kind == "int" else 16
        if bits <= 16:
            c = r2[0]
            if bits == 8 and fn.retext == "S":
                ok = c == sx(r1, 8) & 0xFFFF
            elif bits == 8 and fn.retext == "Z" or bits == 1 and fn.retext == "Z":
                ok = c == r1
            elif bits <= 8:
                ok = c & 0xFF == r1 & 0xFF
            else:
                ok = c == r1
        else:
            n = 2 if bits <= 32 else 4
            v = 0
            for k, c in enumerate(r2):
                v |= c << (16 * k)
            ok = v & m(bits) == r1
        if not ok:
            return "return %r vs %r" % (r1, r2)
    if len(log1) != len(log2):
        return "%d calls vs %d" % (len(log1), len(log2))
    for n, (a, b) in enumerate(zip(log1, log2)):
        if a[0] != b[0]:
            return "call %d: %s vs %s" % (n, a[0], b[0])
        if a[0].startswith("__"):
            if tuple(x & 0xFFFF for x in a[1]) != tuple(b[1]):
                return "call %d %s args %r vs %r" % (n, a[0], a[1], b[1])
        else:
            cells, masks = expect_cells(a[1])
            if len(cells) != len(b[1]) or any((x ^ y) & mk for x, y, mk in zip(cells, b[1], masks)):
                return "call %d %s args %r vs %r" % (n, a[0], a[1], b[1])
        if a[2] != b[2]:
            d = sorted(set(a[2]) ^ set(b[2]))[:6]
            return "memory at call %d (%s) differs: %r" % (n, a[0], d)
    if mem1 != mem2:
        d = sorted(set(mem1) ^ set(mem2))[:6]
        return "final memory differs: %r" % d
    return None


def random_args(fn, rng):
    irv, cells = [], []
    for p, t, ext in fn.params:
        if t.kind == "int" and t.bits <= 8:
            v = rng.randrange(1 << t.bits)
            irv.append(v)
            if ext == "S":
                cells.append(sx(v, t.bits) & 0xFFFF)
            elif ext == "Z" or t.bits == 1:
                cells.append(v)
            else:
                cells.append(v | rng.randrange(256) << 8)
        elif t.kind == "int" and t.bits > 16:
            v = rng.randrange(1 << t.bits)
            irv.append(v)
            n = 2 if t.bits <= 32 else 4
            cells += [(v >> (16 * k)) & 0xFFFF for k in range(n)]
        else:
            # small values often: they reach more of the code than random ones
            v = rng.choice([rng.randrange(65536), rng.randrange(8), rng.randrange(80), 0])
            irv.append(v)
            cells.append(v)
    return irv, cells


def run_one(pristine, lw_allocas, code_bytes, omap, directory, fnnames, addrlist, retinfo,
            name, seeds, first=0):
    fn = pristine
    gaddr = global_addresses(fn)
    for a in addrlist:
        if a[0] not in gaddr and a[0] != "":
            gaddr[a[0]] = 0x0800
    gaddr[""] = 0
    res = collections.Counter()
    first_fail = None
    for s in range(first, first + seeds):
        rng = random.Random(hash((name, s)) & 0xFFFFFFFF)
        irv, cells = random_args(fn, rng)
        var = [rng.randrange(65536) for _ in range(6)] if fn.vararg else []
        try:
            irr = irexec.IRRun(fn, gaddr, lw_allocas, s * 7 + 1)
            a = irr.run(irv, var)
        except (UB, Budget) as e:
            res["inconclusive"] += 1
            res["inconclusive: " + (str(e).split(" of ")[0] if isinstance(e, UB) else "step budget")] += 1
            continue
        try:
            b = irexec.VMRun(code_bytes, omap, directory, fnnames, addrlist, gaddr, retinfo,
                             s * 7 + 1, ir_rets=irr.stubs.rets).run(name, cells, var)
        except (UB, Budget) as e:
            res["fail"] += 1
            first_fail = first_fail or "VM: %s %s (IR finished)" % (type(e).__name__, e)
            continue
        except Exception as e:
            res["fail"] += 1
            first_fail = first_fail or "VM crash: %s %s" % (type(e).__name__, e)
            continue
        why = compare(fn, a, b)
        if why:
            res["fail"] += 1
            first_fail = first_fail or why
        else:
            res["pass"] += 1
    return res, first_fail
