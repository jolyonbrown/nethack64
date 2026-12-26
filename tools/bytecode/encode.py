#!/usr/bin/env python3
"""Driver: IR -> abstract bytecode -> bytes, verified (docs/BYTECODE-ENCODER.md)."""
import argparse, collections, copy, glob, os, pickle, re, sys, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ir, lower, asm, verify
from isa import BRANCHES as BR_OPS, TERMINATORS as TERM_OPS
from lower import kind_of

FAR_SECTIONS = {"farmons": 1, "farmnames": 1, "farobjs": 2, "faronames": 2, "farlevel": 3,
                "farrnames": 3, "farglob": 4, "farmisc": 5, "farchars": 6, "farheapm": 7,
                "farheapo": 8}


def far_tables(root, mapfile):
    struct_space = {}
    for d in ("port/include", "src"):
        for f in glob.glob(os.path.join(root, d, "**", "*.h"), recursive=True):
            for ln in open(f, errors="replace"):
                m = re.match(r"\s*#pragma farspace\((\d+),\s*([^)]*)\)", ln)
                if m:
                    for n in m.group(2).split(","):
                        struct_space[n.strip()] = int(m.group(1))
    global_space = {}
    if mapfile:
        for ln in open(mapfile):
            m = re.match(r"\s*(?:[0-9a-f]+:)?[0-9a-f]+ - [0-9a-f]+ : ([-\w.$]+), DATA:(\w+)", ln)
            if m and m.group(2) in FAR_SECTIONS:
                global_space[m.group(1)] = FAR_SECTIONS[m.group(2)]
    return struct_space, global_space


def load_modules(irdir, cache=None):
    if cache and os.path.exists(cache) and os.path.getmtime(cache) > max(
            os.path.getmtime(f) for f in glob.glob(os.path.join(irdir, "*.ll"))):
        return pickle.load(open(cache, "rb"))
    mods = [ir.parse_module(f) for f in sorted(glob.glob(os.path.join(irdir, "*.ll")))]
    if cache:
        pickle.dump(mods, open(cache, "wb"))
    return mods


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("irdir")
    ap.add_argument("--map", default="build/bank-c64-sq7h/nethack.map")
    ap.add_argument("--only")
    ap.add_argument("--cache", help="parsed-IR cache (default: build/<irdir name>.pkl)")
    ap.add_argument("--list")
    ap.add_argument("--dis")
    ap.add_argument("--forms", action="store_true")
    ap.add_argument("--profile", action="store_true")
    ap.add_argument("--pairs", action="store_true")
    ap.add_argument("--out", help="write results.json and opmap.json to this directory")
    ap.add_argument("--supers", type=int, default=80, help="two-instruction one-byte forms")
    ap.add_argument("--difftest", type=int, default=0, help="seeds per function")
    ap.add_argument("--sample", type=int, default=0, help="test every Nth function only")
    ap.add_argument("--retry", type=int, default=0, help="more seeds for functions with no pass")
    ap.add_argument("--test", help="difftest only these functions (comma-separated)")
    ap.add_argument("--shard", default="0/1", help="K/N: test functions K, K+N, ...")
    args = ap.parse_args()
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    ss, gs = far_tables(root, args.map)
    cache = args.cache or os.path.join("build", os.path.basename(os.path.normpath(args.irdir)) + ".pkl")
    mods = load_modules(args.irdir, cache)
    # file-static functions get the file's name, and the file's calls to them follow
    for m in mods:
        stem = os.path.basename(m.path)[:-3]
        local = {fn.name for fn in m.functions if fn.internal}
        local |= {g.name for g in m.globals.values() if getattr(g, "local", False)}
        for g in list(m.globals.values()):
            if g.name in local:
                m.globals["%s@%s" % (g.name, stem)] = g
        for fn in m.functions:
            if fn.name in local:
                fn.name = "%s@%s" % (fn.name, stem)
            for b in fn.blocks:
                for i in b.insts:
                    if i.op == "call" and i.attrs["callee"] in local:
                        i.attrs["callee"] = "%s@%s" % (i.attrs["callee"], stem)
                    for a in i.args:
                        if a.kind == "global" and a.name in local:
                            a.name = "%s@%s" % (a.name, stem)
    funcs = {fn.name: fn for m in mods for fn in m.functions}
    prog = lower.Program(ss, gs, funcs, {})
    codes, errs = [], collections.Counter()
    pristine, allocas, retinfo = {}, {}, {}
    sk, sn = map(int, args.shard.split("/"))
    fnum = -1
    for m in mods:
        for fn in m.functions:
            if args.only and fn.name != args.only:
                continue
            fnum += 1
            mine = fnum % sn == sk and not (args.sample and fnum % args.sample)
            if args.test:
                mine = fn.name in args.test.split(",")
            if args.difftest and mine:
                pristine[fn.name] = copy.deepcopy(fn, {id(fn.module): fn.module})
                for b in fn.blocks:
                    for i in b.insts:
                        if i.op == "call" and i.ty.kind == "int" and i.ty.bits <= 8:
                            retinfo[i.attrs["callee"]] = (i.ty.bits, i.attrs.get("retext"))
            try:
                lw = lower.FnLower(fn, prog)
                code = lw.run()
                allocas[fn.name] = lw.allocas
                codes.append(code)
            except Exception as e:
                errs[type(e).__name__ + ": " + str(e)[:80]] += 1
                if sum(errs.values()) <= 3:
                    print(fn.name); traceback.print_exc(limit=4)
    print(len(codes), "functions lowered;", sum(errs.values()), "failed")
    for k, v in errs.most_common(20):
        print("  %5d %s" % (v, k))
    for k, v in sorted(prog.stats.items()):
        print("  %-30s %d" % (k, v))
    # the directory
    directory, conflicts = {}, []
    for c in codes:
        fn = funcs[c.name]
        rk = "" if fn.ret is None or fn.ret.kind == "void" else kind_of(fn.ret)
        directory[c.name] = (c.nparam, fn.vararg, rk)
    calls = collections.defaultdict(set)
    for c in codes:
        for callee, sigs in c.calls.items():
            calls[callee] |= sigs
    for callee, sigs in sorted(calls.items()):
        if callee in directory:
            n, v, rk = directory[callee]
            for fix, var, crk in sigs:
                if (fix, bool(var), crk) != (n, v, rk):
                    conflicts.append((callee, "defined", (n, v, rk), (fix, var, crk)))
            continue
        s0 = sorted(sigs)
        fix, var, crk = s0[0]
        directory[callee] = (fix, bool(var), crk)
        for x in s0[1:]:
            conflicts.append((callee, "native", s0[0], x))
    natives = sorted(set(directory) - {c.name for c in codes})
    print(len(natives), "native functions called;", len(conflicts), "signature conflicts")
    for x in conflicts[:20]:
        print("   ", x)
    ctx = asm.Ctx(codes, natives)
    # the map from estimated branch lengths, then again from the lengths that assembly gave
    omap = asm.build_map(codes, ctx, nsuper=args.supers)
    disps = {}
    for c in codes:
        disps[c.name] = {}
        asm.assemble(c, ctx, omap, disps[c.name])
    omap = asm.build_map(codes, ctx, disps=disps, nsuper=args.supers)
    total, nins, vfail = 0, 0, collections.Counter()
    sizes, blobs = {}, {}
    for c in codes:
        b = asm.assemble(c, ctx, omap)
        blobs[c.name] = b
        if args.dis == c.name:
            lo, fr, h = verify.parse_header(b)
            print("header: %d local cells, %d frame bytes" % (lo, fr))
            for at, end, f, vals, extra in asm.decode(b, omap, h):
                print("  %4d  %-18s %-8s %r %s" % (at, b[at:end].hex() if end - at <= 8 else b[at:at+8].hex() + "..", f.op, vals, extra or ""))
        sizes[c.name] = len(b)
        total += len(b)
        try:
            nins += verify.verify(c.name, b, omap, directory, ctx.fnnames)
        except verify.VerifyError as e:
            vfail[str(e).split(":", 1)[1].split(" at ")[0][:60]] += 1
            if sum(vfail.values()) <= 5:
                print("VERIFY", e)
    if args.difftest:
        import difftest
        tot = collections.Counter()
        fails, nopass = [], []
        for n, c in enumerate(codes):
            if c.name not in pristine:
                continue
            res, why = difftest.run_one(pristine[c.name], allocas[c.name], blobs[c.name], omap,
                                        directory, ctx.fnnames, ctx.addrlist, retinfo, c.name,
                                        args.difftest)
            if not res["pass"] and args.retry:
                res2, why2 = difftest.run_one(pristine[c.name], allocas[c.name], blobs[c.name], omap,
                                              directory, ctx.fnnames, ctx.addrlist, retinfo, c.name,
                                              args.retry, first=args.difftest)
                res2["retried"] = 1
                res.update(res2)
                why = why or why2
            if not res["pass"]:
                nopass.append(c.name)
            tot.update(res)
            tot["functions"] += 1
            if res["pass"]:
                tot["functions with a pass"] += 1
            if why:
                fails.append((c.name, why))
        print("difftest:", dict(tot))
        for name, why in fails:
            print("  FAIL %s: %s" % (name, why[:300]))
        print("  %d functions failed" % len(fails))
        print("  no conclusive run: %d: %s" % (len(nopass), " ".join(nopass)))
    print("bytes %d in %d functions, %d instructions; %d failed verification"
          % (total, len(codes), nins, sum(vfail.values())))
    for k, v in vfail.most_common(15):
        print("  %5d %s" % (v, k))
    if args.out:
        import json
        os.makedirs(args.out, exist_ok=True)
        prof = collections.Counter()
        hdr = 0
        for c in codes:
            b = blobs[c.name]
            lo, fr, h = verify.parse_header(b)
            hdr += h
            for at, end, f, vals, extra in asm.decode(b, omap, h):
                if at >= 0:
                    prof[f.op] += end - at
        res = {
            "functions": len(codes), "bytes": total, "verified": len(codes) - sum(vfail.values()),
            "headers": hdr, "natives": len(natives), "directory_entries": len(ctx.fnnames),
            "addresses": len(ctx.addrlist), "address_table": min(asm.GTABLE, len(ctx.addrlist)),
            "one_byte_forms": sum(1 for f in omap.forms if len(f.code) == 1),
            "two_instruction_forms": sum(1 for f in omap.forms if isinstance(f, asm.Super)),
            "escape_forms": sum(1 for f in omap.forms if len(f.code) == 2),
            "stats": dict(sorted(prog.stats.items())),
            "bytes_by_first_op": dict(prof.most_common()),
            "sizes": {c.name: sizes[c.name] for c in codes},
        }
        json.dump(res, open(os.path.join(args.out, "results.json"), "w"), indent=1)
        json.dump(omap.to_json(), open(os.path.join(args.out, "opmap.json"), "w"))
    if args.profile:
        prof = collections.Counter()
        cnt = collections.Counter()
        hdr = 0
        for c in codes:
            b = blobs[c.name]
            lo, fr, h = verify.parse_header(b)
            hdr += h
            for at, end, f, vals, extra in asm.decode(b, omap, h):
                # a two-instruction form's bytes go to its first part
                if at >= 0:
                    prof[f.op] += end - at
                cnt[f.op] += 1
        print("headers", hdr)
        for op, n in prof.most_common(60):
            print("  %-8s %7d bytes %6d instructions" % (op, n, cnt[op]))
    if args.pairs:
        pc = collections.Counter()
        for c in codes:
            b = blobs[c.name]
            lo, fr, h = verify.parse_header(b)
            dec = asm.decode(b, omap, h)
            targets = set()
            for at, end, f, vals, extra in dec:
                if f.op in BR_OPS:
                    targets.add(end + vals[-1])
                if extra:
                    targets.add(end + extra[1])
                    for k, t in extra[0]:
                        targets.add(end + t)
            for x, y in zip(dec, dec[1:]):
                if y[0] in targets or x[2].op in TERM_OPS:
                    continue
                pc[(x[2].op, x[2].fixed, y[2].op, y[2].fixed)] += 1
        tot = 0
        for k, v in pc.most_common(300):
            tot += v
        print("top 300 pairs cover %d occurrences" % tot)
        for k, v in pc.most_common(40):
            print("  %6d %r" % (v, k))
    if args.forms:
        for f in omap.forms:
            if isinstance(f, asm.Super):
                print("  %-10s %-6s %r + %r" % (f.op, bytes(f.code).hex(), f.parts[0].key()[1:], f.parts[1].key()[1:]))
            else:
                print("  %-10s %-6s fixed=%r encs=%r" % (f.op, bytes(f.code).hex(), f.fixed, f.encs))
    if args.list:
        for c in codes:
            if c.name == args.list:
                for lab, ops in c.blocks:
                    print(lab + ":")
                    for o in ops:
                        print("    ", o)


if __name__ == "__main__":
    main()
