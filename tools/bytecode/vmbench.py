#!/usr/bin/env python3
"""The bytecode interpreter prototype's bench: NetHack functions as native code and as bytecode,
timed side by side on a C64 in VICE.

The bytecode comes from the real encoder (tools/bytecode/) with the whole game's opcode map
(docs/data/bytecode-encoder-2026-12-26/opmap.json), so the bytes are the ones the 542 KB
measurement counted.  The native code is Oscar64's, from the same source file with the game's
flags and headers.  vm6502.py generates the interpreter from the same map.

  python3 tools/bytecode/vmbench.py [--forms] [--build] [--run]

Writes build/vmbench/: bench.s (interpreter, bytecode, data), bench.bin (at $A000),
bench_main.c (the harness), bench.prg, and results.json after --run.
"""
import argparse, collections, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import ir, lower, asm, verify, encode           # noqa: E402
from lower import kind_of                        # noqa: E402

OUT = os.path.join(ROOT, "build", "vmbench")
IRFILE = os.path.join(ROOT, "build", "bytecode-ir", "hacklib.ll")
OPMAP = os.path.join(ROOT, "docs", "data", "bytecode-encoder-2026-12-26", "opmap.json")

# the functions timed, and the natives the interpreter provides for them
BENCH = ["digit", "letter", "highc", "lowc", "lcase", "upstart", "mungspaces", "eos",
         "strkitten", "xcrypt", "onlyspace", "tabexpand", "visctrl", "ordin", "sgn",
         "rounddiv", "distmin", "dist2", "online2", "pmatch", "strncmpi", "strstri",
         "fuzzymatch"]
NATIVES = {"strcpy", "strchr", "panic"}


def build_code():
    """Lower and assemble the bench functions (and their bytecode callees) with the game's
    map.  Returns (codes, blobs, omap, ctx, directory, module)."""
    ss, gs = encode.far_tables(ROOT, os.path.join(ROOT, "build/bank-c64-sq7h/nethack.map"))
    m = ir.parse_module(IRFILE)
    stem = "hacklib"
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
    funcs = {fn.name: fn for fn in m.functions}
    prog = lower.Program(ss, gs, funcs, {})
    # the bench functions and every bytecode function they reach
    want, work = set(), list(BENCH)
    while work:
        n = work.pop()
        if n in want or n not in funcs:
            continue
        want.add(n)
        for b in funcs[n].blocks:
            for i in b.insts:
                if i.op == "call":
                    work.append(i.attrs["callee"])
    codes = [lower.FnLower(funcs[n], prog).run() for n in BENCH + sorted(want - set(BENCH))]
    directory = {}
    for c in codes:
        fn = funcs[c.name]
        rk = "" if fn.ret is None or fn.ret.kind == "void" else kind_of(fn.ret)
        directory[c.name] = (c.nparam, fn.vararg, rk)
    for c in codes:
        for callee, sigs in c.calls.items():
            if callee not in directory:
                fix, var, crk = sorted(sigs)[0]
                directory[callee] = (fix, bool(var), crk)
    natives = sorted(set(directory) - {c.name for c in codes})
    unknown = set(natives) - NATIVES
    if unknown:
        raise SystemExit("natives the interpreter does not provide: %s" % sorted(unknown))
    ctx = asm.Ctx(codes, natives)
    omap = asm.OpMap.from_json(json.load(open(OPMAP)))
    blobs = {}
    for c in codes:
        b = asm.assemble(c, ctx, omap)
        verify.verify(c.name, b, omap, directory, ctx.fnnames)
        blobs[c.name] = b
    return codes, blobs, omap, ctx, directory, m


# ---- the cases: (function, arguments, how to compare the result) ----
# arguments: ("c", char) ("i", int) ("l", long) ("s", text: a writable buffer, one per side)
# results: "c" char/boolean, "i" int, "p0" a pointer into the first buffer (or NULL),
#          "str" a pointer to a string compared by contents
CASES = [
    ("digit", [("c", "5")], "c"),
    ("letter", [("c", "#")], "c"),
    ("highc", [("c", "m")], "c"),
    ("lowc", [("c", "M")], "c"),
    ("lcase", [("s", "Hello World, THE QUICK Brown FOX")], "p0"),
    ("upstart", [("s", "valkyrie")], "p0"),
    ("mungspaces", [("s", "  a  long\tstring   with   spaces  ")], "p0"),
    ("eos", [("s", "the quick brown fox jumps over the lazy dog")], "p0"),
    ("strkitten", [("s", "abc"), ("c", "d")], "p0"),
    ("xcrypt", [("s", "Hello, adventurer! Welcome to NetHack."), ("s", "x" * 48)], "p1"),
    ("onlyspace", [("s", " \t   \t  x")], "c"),
    ("tabexpand", [("s", "a\tbc\tdef\tghij\tk")], "p0"),
    ("visctrl", [("c", "\x03")], "str"),
    ("ordin", [("i", 23)], "str"),
    ("sgn", [("i", -5)], "i"),
    ("rounddiv", [("l", 100000), ("i", 7)], "i"),
    ("rounddiv", [("l", -100000), ("i", 7)], "i"),
    ("rounddiv", [("l", 21), ("i", -6)], "i"),      # 2m == y: rounds up, then negates
    ("rounddiv", [("l", 20), ("i", 6)], "i"),
    ("distmin", [("i", 3), ("i", 4), ("i", 10), ("i", 20)], "i"),
    ("dist2", [("i", 3), ("i", 4), ("i", 10), ("i", 20)], "i"),
    ("dist2", [("i", 0), ("i", 0), ("i", 150), ("i", 5)], "i"),    # 22,525: no overflow
    ("online2", [("i", 1), ("i", 1), ("i", 5), ("i", 5)], "c"),
    ("pmatch", [("s", "*.c"), ("s", "hacklib.c")], "c"),
    ("pmatch", [("s", "a*b*c?"), ("s", "aXXbYYcZ")], "c"),
    ("pmatch", [("s", "*.c"), ("s", "hacklib.h")], "c"),
    ("strncmpi", [("s", "Hello"), ("s", "hELLo world"), ("i", 5)], "i"),
    ("strncmpi", [("s", "Hello"), ("s", "help"), ("i", 4)], "i"),
    ("strstri", [("s", "The Gnomish Mines"), ("s", "mines")], "p0"),
    ("strstri", [("s", "The Gnomish Mines"), ("s", "sokoban")], "p0"),
    ("fuzzymatch", [("s", "long sword"), ("s", "LongSword"), ("s", " -"), ("c", "\x01")], "c"),
    ("fuzzymatch", [("s", "long sword"), ("s", "LongSword"), ("s", " -"), ("c", "\x00")], "c"),
]
BUFSZ = 80


def sanitize(name):
    return re.sub(r"[^A-Za-z0-9_]", "_", name)


def glabel(name):
    return "g_" + sanitize(name)


def init_bytes(g, layout):
    """A global's initialiser as bytes (strings, zeros, integer arrays)."""
    t = g.init_text or ""
    size = layout.size(g.ty)
    if "zeroinitializer" in t:
        return bytes(size)
    m = re.search(r'c"((?:[^"\\]|\\[0-9A-Fa-f]{2}|\\\\)*)"', t)
    if m:
        out = bytearray()
        x = m.group(1)
        k = 0
        while k < len(x):
            if x[k] == "\\" and x[k + 1:k + 3] != "\\\\":
                out.append(int(x[k + 1:k + 3], 16))
                k += 3
            else:
                out.append(ord(x[k]))
                k += 1
        return bytes(out)
    m = re.match(r"\[(\d+) x i(8|16)\] \[(.*)\]", t)
    if m:
        w = int(m.group(2)) // 8
        out = bytearray()
        for v in re.findall(r"i(?:8|16) (-?\d+)", m.group(3)):
            out += (int(v) & ((1 << (8 * w)) - 1)).to_bytes(w, "little")
        return bytes(out)
    raise SystemExit("initialiser not handled: %s %r" % (g.name, t[:80]))


def operand_sites(b, omap, h):
    """(position, encoding, kind) of every encoded operand, and the end of the code."""
    from isa import OPS
    p = h
    out = []
    while p < len(b):
        key = (asm.ESC, b[p + 1]) if b[p] == asm.ESC else (b[p],)
        f = omap.bycode[key]
        q = p + len(key)
        for part in (f.parts if isinstance(f, asm.Super) else (f,)):
            for kind, fx, e in zip(OPS[part.op][0], part.fixed, part.encs):
                if fx is None and e:
                    out.append((q, e, kind))
                    q += asm.ENC_LEN[e]
        if f.op in ("SWITCH", "SWITCH2"):
            cases, d, q = asm.dec_switch(f.op, b, q)
        p = q
    return out


def null_function(omap):
    """A calibration function (not NetHack's): return 0, to price the C-to-bytecode entry."""
    k = omap.pick("K", [0])
    r = omap.pick("RETW", [])
    return bytes([0, 0]) + bytes(k.code) + (b"" if k.fixed[0] is not None else bytes([0])) + bytes(r.code)


def link(codes, blobs, omap, ctx, directory, m):
    """ca65 source for everything at BASE: runtime, handlers, tables, bytecode, data, inputs."""
    import vm6502
    lines = ['.setcpu "6502"', '.segment "CODE"', '.include "vm6502_rt.s"']
    hl, tables, done, nforms = vm6502.generate(omap)
    lines += ["; ---- handlers: %d of the map's %d forms ----" % (done, nforms)] + hl
    lines += ["; ---- dispatch ----"] + tables
    lines += ["INTERP_END:"]
    names = list(ctx.fnnames) + ["__null"]
    blobs = dict(blobs)
    blobs["__null"] = null_function(omap)
    directory = dict(directory)
    directory["__null"] = (0, False, "w")
    cells = {"": 0, "w": 1, "l": 2, "q": 4}
    dlo = []
    for n in names:
        dlo.append(("fn_" if n in blobs else "nat_") + sanitize(n))
    lines += ["; ---- directory ----",
              "DLO: .lobytes " + ", ".join(dlo), "DHI: .hibytes " + ", ".join(dlo),
              "DNP: .byte " + ", ".join(str(directory[n][0]) for n in names),
              "DKIND: .byte " + ", ".join("0" if n in blobs else "1" for n in names),
              "DRC: .byte " + ", ".join(str(cells[directory[n][2]]) for n in names)]
    at = ["%s+%d" % (glabel(nm), off) for nm, off in ctx.addrlist[:asm.GTABLE]] or ["0"]
    lines += ["; ---- address table ----", "ATLO: .lobytes " + ", ".join(at),
              "ATHI: .hibytes " + ", ".join(at)]
    lines += ["; ---- bytecode ----", "BYTECODE_START:"]
    for n in names:
        if n not in blobs:
            continue
        b = blobs[n]
        lo, fr, h = verify.parse_header(b)
        reloc = {p: e for p, e, k in operand_sites(b, omap, h) if e == "a16"} if n != "__null" else {}
        lines.append("fn_%s:" % sanitize(n))
        p = 0
        row = []
        while p < len(b):
            if p in reloc:
                nm, off = ctx.addrlist[b[p] | b[p + 1] << 8]
                if row:
                    lines.append("  .byte " + ", ".join(row))
                    row = []
                lines.append("  .word %s+%d" % (glabel(nm), off))
                p += 2
                continue
            row.append("$%02x" % b[p])
            p += 1
            if len(row) == 16:
                lines.append("  .byte " + ", ".join(row))
                row = []
        if row:
            lines.append("  .byte " + ", ".join(row))
    lines += ["BYTECODE_END:", "; ---- data ----", "DATA_START:"]
    used = {nm for nm, off in ctx.addrlist}
    for nm in sorted(used):
        g = m.globals.get(nm)
        if g is None:
            raise SystemExit("no global %s" % nm)
        bs = init_bytes(g, m.layout)
        lines.append("%s:" % glabel(nm))
        for k in range(0, len(bs), 16):
            lines.append("  .byte " + ", ".join("$%02x" % x for x in bs[k:k + 16]))
        if not bs:
            lines.append("  .res 1")
    lines += ["DATA_END:"]
    return lines, names, done, nforms


def case_layout(names, m):
    """Each case's inputs (laid out in INPUTS) and its native return type."""
    funcs = {fn.name: fn for fn in m.functions}
    data = bytearray()
    out = []
    for k, (fn, args, res) in enumerate(CASES):
        ins = []
        for t, v in args:
            ins.append(len(data))
            if t == "s":
                data += v.encode("latin-1") + b"\0"
            elif t == "c":
                data += bytes([ord(v) & 255])
            elif t == "i":
                data += (v & 0xFFFF).to_bytes(2, "little")
            elif t == "l":
                data += (v & 0xFFFFFFFF).to_bytes(4, "little")
        f = funcs[fn]
        rt = ("const char *" if res == "str" else "char *") if f.ret.kind == "ptr" else {8: "char", 16: "int", 32: "long"}[f.ret.bits]
        out.append(dict(k=k, fn=fn, args=args, res=res, idx=names.index(fn), rtype=rt, **{"in": ins}))
    return out, bytes(data)


C_TYPES = {"c": "char", "i": "int", "l": "long", "s": "char *"}


def protos(m):
    """The bench functions' prototypes as extern.h gives them, made __noinline so that Oscar64
    keeps them as functions (as in the game) rather than folding them into the harness."""
    want = set(c[0] for c in CASES)
    out = ['#include "hack.h"']
    for ln in open(os.path.join(ROOT, "build/bank-c64-sq7h/inc/extern.h")):
        mm = re.match(r"E (.*FDECL\((\w+),.*)$", ln.strip())
        if mm and mm.group(2) in want:
            out.append("__noinline " + mm.group(1))
            want.discard(mm.group(2))
    if want:
        raise SystemExit("no prototype for %s" % sorted(want))
    # rounddiv's only call out of hacklib; the bench never divides by zero
    out.append("void panic(const char *s, ...) { for (;;) ; }")
    return out


def harness(cases, base, mb, protos_lines, null_idx, blob_size, count=False):
    """The C bench: native and bytecode runs of every case, timed by CIA 1's timers."""
    L = []
    L.append('/* Generated by tools/bytecode/vmbench.py: NetHack functions as native code and as')
    L.append('   bytecode, timed by CIA 1 with the screen blanked and interrupts off. */')
    L.append('#include <string.h>')
    L += protos_lines
    L.append('#define BASE 0x%04x' % base)
    for k, v in mb.items():
        L.append('#define %s 0x%04x' % (k, v))
    L.append('#define CIA ((volatile unsigned char *)0xdc00)')
    # 0x0a00: -bc keeps its interpreter's dispatch page at 0x0900
    L.append('#pragma region( main, 0x0a00, 0x%04x, , , { code, data, bss, heap, stack } )' % base)
    L.append('/* the interpreter, bytecode and data: loaded where they run */')
    L.append('#pragma section( vmblob, 0 )')
    L.append('#pragma region( vmblob, 0x%04x, 0xce00, , , { vmblob } )' % base)
    L.append('#pragma data( vmblob )')
    L.append('char blob[%d] = {' % blob_size)
    L.append('#embed "bench.bin"')
    L.append('};')
    L.append('#pragma data( data )')
    L.append('static unsigned long tn, tb;')
    L.append('static unsigned long t_empty;')
    L.append('#define TSTART() do { CIA[0x0e] = 0; CIA[0x0f] = 0; CIA[4] = 0xff; CIA[5] = 0xff; CIA[6] = 0xff; CIA[7] = 0xff; CIA[0x0f] = 0x51; CIA[0x0e] = 0x11; } while (0)')
    L.append('#define TSTOP(t) do { CIA[0x0e] = 0; t = ((unsigned long)(0xffff - (CIA[6] | CIA[7] << 8)) << 16) | (0xffff - (CIA[4] | CIA[5] << 8)); } while (0)')
    # from __asm: with -bc a call through a constant address crashes Oscar64 (compat #133)
    L.append('#define BC() do { __asm { jsr $%04x } } while (0)' % base)
    L.append('static char nb[4][%d], bb[4][%d];' % (BUFSZ, BUFSZ))
    L.append('static void put(volatile char *d, const char *s) { while ((*d++ = *s++) != 0) ; }')
    L.append('static void cell(int k, unsigned v) { ((volatile unsigned *)BCARGS)[k] = v; }')
    L.append('static unsigned res(int k) { return ((volatile unsigned *)BCRES)[k]; }')
    # the comparison side's empty call: native, or Oscar64 byte code under -bc
    L.append('volatile int sink;')
    L.append('__noinline int bench_null(void) { return 0; }')
    L.append('static __native void record(int k, unsigned char ok) {')
    L.append('    volatile unsigned char *r = (volatile unsigned char *)(RESULTS + 10 * k);')
    L.append('    unsigned long a = tn - t_empty, b = tb - t_empty;')
    L.append('    r[0] = a; r[1] = a >> 8; r[2] = a >> 16; r[3] = a >> 24;')
    L.append('    r[4] = b; r[5] = b >> 8; r[6] = b >> 16; r[7] = b >> 24;')
    L.append('    r[8] = ok; r[9] = *(volatile unsigned char *)BCERR;')
    L.append('}')
    for c in cases:
        k = c["k"]
        # native, so that under -bc only the function measured is byte code
        L.append('static __native void case%d(void) {' % k)
        nargs, bargs, cellk = [], [], 0
        bufs = 0
        sets = []
        for t, v in c["args"]:
            if t == "s":
                sets.append('    put(nb[%d], (const char *)(INPUTS + %d)); put(bb[%d], (const char *)(INPUTS + %d));'
                            % (bufs, c["in"][len(nargs)], bufs, c["in"][len(nargs)]))
                nargs.append("nb[%d]" % bufs)
                bargs.append(("p", "bb[%d]" % bufs))
                bufs += 1
            else:
                ex = "(*(volatile %s *)(INPUTS + %d))" % (C_TYPES[t], c["in"][len(nargs)])
                nargs.append(ex)
                bargs.append((t, ex))
        L += sets
        L.append('    {')
        L.append('        %s r;' % c["rtype"])
        L.append('        __asm { sei }')
        L.append('        TSTART(); r = %s(%s); TSTOP(tn);' % (c["fn"], ", ".join(nargs)))
        cells_set = []
        for t, ex in bargs:
            if t == "p":
                cells_set.append('cell(%d, (unsigned)%s);' % (cellk, ex)); cellk += 1
            elif t == "l":
                cells_set.append('{ long v = %s; cell(%d, (unsigned)v); cell(%d, (unsigned)(v >> 16)); }' % (ex, cellk, cellk + 1)); cellk += 2
            elif t == "c":
                cells_set.append('cell(%d, (unsigned)(int)%s);' % (cellk, ex)); cellk += 1
            else:
                cells_set.append('cell(%d, (unsigned)%s);' % (cellk, ex)); cellk += 1
        L.append('        ' + " ".join(cells_set) + ' *(volatile unsigned char *)BCFN = %d;' % c["idx"])
        L.append('        TSTART(); BC(); TSTOP(tb);')
        if count:
            L.append('        tb = t_empty + (*(volatile unsigned long *)CNT & 0xffffff);')
        L.append('        {')
        L.append('            unsigned b = res(0); unsigned char ok = 1;')
        if c["res"] == "c":
            L.append('            if ((char)r != (char)b) ok = 0;')
        elif c["res"] == "i":
            L.append('            if ((unsigned)r != b) ok = 0;')
        elif c["res"] in ("p0", "p1"):
            j = int(c["res"][1])
            L.append('            if (r ? (unsigned)r - (unsigned)nb[%d] != b - (unsigned)bb[%d] : b != 0) ok = 0;' % (j, j))
        elif c["res"] == "str":
            L.append('            if (strcmp(r, (const char *)b) != 0) ok = 0;')
        for j in range(bufs):
            L.append('            if (memcmp(nb[%d], bb[%d], %d) != 0) ok = 0;' % (j, j, BUFSZ))
        L.append('            record(%d, ok);' % k)
        L.append('        }')
        L.append('    }')
        L.append('}')
    L.append('__native int main(void) {')
    L.append('    __asm { sei }')
    L.append('    *(volatile unsigned char *)1 = 0x36;        /* BASIC out: RAM at $A000 */')
    L.append('    if (blob[0] != 0x4c) for (;;) ;             /* keeps the blob linked */')
    L.append('    *(volatile unsigned char *)0xd011 &= 0xef;   /* screen off: no badlines */')
    L.append('    while (*(volatile unsigned char *)0xd012 != 0xff) ;')
    L.append('    while (*(volatile unsigned char *)0xd012 == 0xff) ;')
    L.append('    while (*(volatile unsigned char *)0xd012 != 0xff) ;')
    L.append('    TSTART(); TSTOP(t_empty);')
    L.append('    /* the C-to-bytecode entry and exit, on a function that returns 0 */')
    L.append('    *(volatile unsigned char *)BCFN = %d;' % null_idx)
    L.append('    TSTART(); sink = bench_null(); TSTOP(tn);')
    L.append('    TSTART(); BC(); TSTOP(tb); record(%d, *(volatile unsigned char *)BCERR == 0);' % len(cases))
    for c in cases:
        L.append('    case%d();' % c["k"])
    L.append('    *(volatile unsigned char *)0xd011 |= 0x10;')
    L.append('    *(volatile unsigned char *)DONE = 0x5a;')
    L.append('    for (;;) ;')
    L.append('    return 0;')
    L.append('}')
    return L


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode:
        sys.stdout.write(r.stdout + r.stderr)
        raise SystemExit("failed: %s" % " ".join(cmd))
    return r


BASE = 0x8000
BLOB_SIZE = 0xCE00 - BASE


def build(oscar_bc=False, count=False):
    """oscar_bc: compile the native side as Oscar64's own bytecode (-bc) instead."""
    os.makedirs(OUT, exist_ok=True)
    codes, blobs, omap, ctx, directory, m = build_code()
    lines, names, done, nforms = link(codes, blobs, omap, ctx, directory, m)
    cases, inputs = case_layout(names, m)
    lines += ["; ---- the bench's inputs and results ----", "INPUTS:"]
    for k in range(0, len(inputs), 16):
        lines.append("  .byte " + ", ".join("$%02x" % x for x in inputs[k:k + 16]))
    lines += ["RESULTS: .res %d" % (10 * (len(cases) + 1)), "DONE: .byte 0", "BLOB_END:",
              "FRAMES_BOTTOM = BLOB_END"]
    src = ["STACKS = $CE00", "FRAMES_TOP = $CE00"] + lines
    open(os.path.join(OUT, "bench.s"), "w").write("\n".join(src) + "\n")
    open(os.path.join(OUT, "bench.cfg"), "w").write(
        "MEMORY { RAM: start = $%04X, size = $%04X, file = %%O; }\n"
        "SEGMENTS { CODE: load = RAM, type = rw; }\n" % (BASE, BLOB_SIZE))
    run(["ca65", "-g"] + (["-D", "COUNT"] if count else []) + ["-I", HERE, "-o", os.path.join(OUT, "bench.o"), os.path.join(OUT, "bench.s")])
    run(["ld65", "-C", os.path.join(OUT, "bench.cfg"), "-o", os.path.join(OUT, "bench.bin"),
         "-Ln", os.path.join(OUT, "vm.lbl"), "-m", os.path.join(OUT, "bench.map"),
         os.path.join(OUT, "bench.o")])
    lab = {}
    for ln in open(os.path.join(OUT, "vm.lbl")):
        x = ln.split()
        lab[x[2].lstrip(".")] = int(x[1], 16)
    mb = {"BCFN": BASE + 3, "BCERR": BASE + 4, "BCRES": BASE + 5, "BCARGS": BASE + 13, "CNT": BASE + 45,
          "INPUTS": lab["INPUTS"], "RESULTS": lab["RESULTS"], "DONE": lab["DONE"]}
    c = harness(cases, BASE, mb, protos(m), names.index("__null"),
                os.path.getsize(os.path.join(OUT, "bench.bin")), count)
    open(os.path.join(OUT, "bench_main.c"), "w").write("\n".join(c) + "\n")
    B = os.path.join(ROOT, "build/bank-c64-sq7h")
    cmd = ["oscar64", "-Os", "-xb", "-g"] + (["-bc"] if oscar_bc else []) + [ "-i=%s/inc" % B, "-i=%s/stub" % B, "-i=%s" % os.path.join(ROOT, "src/hal"),
           "-dC64", "-dregister=", "-dNOFLOAT", "-dNH_PORT_MAIN", "-dNH_PORT_SYS",
           "-o=" + os.path.join(OUT, "bench.prg"), os.path.join(OUT, "bench_main.c"),
           os.path.join(ROOT, "port/src/hacklib.c")]
    run(["sh", "-c", "ulimit -v 3000000; exec \"$@\"", "sh"] + cmd)
    sizes = {
        "interpreter": lab["INTERP_END"] - BASE,
        "bytecode": lab["BYTECODE_END"] - lab["BYTECODE_START"],
        "data": lab["DATA_END"] - lab["DATA_START"],
        "blob": lab["BLOB_END"] - BASE,
        "forms implemented": done, "forms in the map": nforms,
    }
    json.dump({"sizes": sizes, "labels": {k: lab[k] for k in ("INPUTS", "RESULTS", "DONE")},
               "cases": [dict(k=c["k"], fn=c["fn"], args=c["args"]) for c in cases],
               "names": names}, open(os.path.join(OUT, "build.json"), "w"), indent=1)
    return sizes


def vice(*args):
    return subprocess.run(["python3", os.path.join(ROOT, "tools/vice.py")] + list(args),
                          capture_output=True, text=True, timeout=120).stdout


def read_mem(addr, n):
    bs = []
    for ln in vice("mem", hex(addr), str(n)).splitlines():
        for x in ln.split()[1:17]:
            if len(x) == 2:
                bs.append(int(x, 16))
    return bs[:n]


def run_bench(tag=""):
    """Boot the bench in headless VICE (VICE_PORT), wait for it, read the results."""
    import time
    d = json.load(open(os.path.join(OUT, "build.json")))
    vice("quit")
    print(vice("launch", "--prg", os.path.join(OUT, "bench.prg"), "--headless", "--warp").strip())
    try:
        for _ in range(60):
            time.sleep(2)
            if read_mem(d["labels"]["DONE"], 1) == [0x5A]:
                break
        else:
            raise SystemExit("the bench did not finish")
        n = len(d["cases"]) + 1
        bs = read_mem(d["labels"]["RESULTS"], 10 * n)
    finally:
        vice("quit")
    rows = []
    for k in range(n):
        r = bs[10 * k:10 * k + 10]
        rows.append(dict(case=d["cases"][k]["fn"] if k < n - 1 else "__null",
                         args=d["cases"][k]["args"] if k < n - 1 else [],
                         native=int.from_bytes(bytes(r[0:4]), "little"),
                         bytecode=int.from_bytes(bytes(r[4:8]), "little"), ok=r[8], err=r[9]))
    entry, nentry = rows[-1]["bytecode"], rows[-1]["native"]
    print("cycles, less each side's call of an empty function")
    print("%-12s %8s %9s %7s  %s" % ("", "native", "bytecode", "ratio", ""))
    for x in rows[:-1]:
        n, b = x["native"] - nentry, x["bytecode"] - entry
        print("%-12s %8d %9d %6.1fx  %s" % (x["case"], n, b, b / max(n, 1),
              "ok" if x["ok"] and not x["err"] else
              "MISMATCH" if not x["err"] else "TRAP %d" % x["err"]))
    print("an empty function called from C: native side %d cycles, bytecode %d" % (nentry, entry))
    tn = sum(x["native"] - nentry for x in rows[:-1])
    ti = sum(x["bytecode"] - entry for x in rows[:-1])
    print("all cases: native %d, bytecode %d: %.1fx" % (tn, ti, ti / tn))
    d["results"] = rows
    bad = [x["case"] for x in rows if not x["ok"] or x["err"]]
    d["oscar_sizes"] = oscar_sizes()
    if bad:
        json.dump(d, open(os.path.join(OUT, "results%s-FAILED.json" % tag), "w"), indent=1)
        raise SystemExit("cases failed: %s" % bad)
    json.dump(d, open(os.path.join(OUT, "results%s.json" % tag), "w"), indent=1)
    return rows


def oscar_sizes():
    """The bench functions' sizes in Oscar64's map (native or its bytecode)."""
    out = {}
    for ln in open(os.path.join(OUT, "bench.map")):
        mm = re.match(r"^([0-9a-f]+) - ([0-9a-f]+) : (\w+), (NATIVE|BYTE)_CODE", ln.strip())
        if mm and mm.group(3) in {c[0] for c in CASES}:
            out[mm.group(3)] = int(mm.group(2), 16) - int(mm.group(1), 16)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="store_true", help="build, then run in VICE (set VICE_PORT)")
    ap.add_argument("--forms", action="store_true", help="list the forms the bench uses")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--oscar-bc", action="store_true", help="the comparison side in Oscar64's bytecode")
    ap.add_argument("--count", action="store_true", help="count instructions executed instead of cycles")
    a = ap.parse_args()
    if a.build or a.run:
        print(build(a.oscar_bc, a.count))
        if a.run:
            run_bench("-oscarbc" if a.oscar_bc else "-count" if a.count else "")
        return
    codes, blobs, omap, ctx, directory, m = build_code()
    total = sum(len(b) for b in blobs.values())
    print("%d functions, %d bytes of bytecode" % (len(blobs), total))
    if a.forms:
        use = collections.Counter()
        ops = collections.Counter()
        for name, b in blobs.items():
            lo, fr, h = verify.parse_header(b)
            for at, end, f, vals, extra in asm.decode(b, omap, h):
                if at >= 0:
                    form = omap.bycode[tuple(omap_form(omap, b, at))]
                    use[form.op + " " + bytes(form.code).hex()] += 1
                ops[f.op] += 1
        print(len(use), "forms,", len(ops), "ops:", " ".join(sorted(ops)))


if __name__ == "__main__":
    main()
