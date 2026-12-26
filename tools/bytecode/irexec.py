"""A reference interpreter for the parsed IR, and the bytecode VM, for differential testing.

Both run one function of the game with every call stubbed: a stub records its callee and
arguments and returns a value that depends only on how many calls came before it.  Memory
starts as the same pseudo-random bytes in both (a hash of the address), memcpy/memset are
performed, and the frame's address-taken locals sit at the same addresses in both.  The test
passes when the return value, the sequence of calls with their arguments, and memory at each
call and at the end are the same.

The IR side is LLVM's semantics on unsigned N-bit values (poison is not modelled: overflow
wraps, which is one of the things poison allows).  The VM side is the bytecode's machine:
16-bit cells, an i8 with whatever high byte the code leaves, a 64-bit value in four cells.
Undefined behaviour on the IR side (division by zero, an over-wide shift, unreachable) makes
the test inconclusive, not a failure.
"""
import ir
from isa import OPS
import asm

FRAME = 0xD000          # frame memory (allocas)
ARGS = 0xC800           # the argument cells, for va_start
NATIVE_EFFECTS = {"__memcpy", "__memmove", "__memset", "llvm.memcpy.p0.p0.i16",
                  "llvm.memmove.p0.p0.i16", "llvm.memset.p0.i16"}


class UB(Exception):
    pass


class Budget(Exception):
    pass


def h32(x):
    x = (x * 0x9E3779B1 + 0x7F4A7C15) & 0xFFFFFFFF
    x ^= x >> 15
    x = (x * 0x85EBCA77) & 0xFFFFFFFF
    x ^= x >> 13
    return x


class Memory:
    def __init__(self, seed):
        self.seed = seed
        self.w = {}

    def init(self, a):
        return h32(a * 7919 + self.seed) & 0xFF

    def rd(self, a):
        a &= 0xFFFF
        v = self.w.get(a)
        return self.init(a) if v is None else v

    def wr(self, a, v):
        self.w[a & 0xFFFF] = v & 0xFF

    def rdn(self, a, n):
        v = 0
        for k in range(n):
            v |= self.rd(a + k) << (8 * k)
        return v

    def wrn(self, a, n, v):
        for k in range(n):
            self.wr(a + k, v >> (8 * k))

    def state(self):
        return frozenset((a, v) for a, v in self.w.items() if v != self.init(a))


def store_bytes(bits):
    return (bits + 7) // 8


def m(bits):
    return (1 << bits) - 1


def sx(v, bits):
    v &= m(bits)
    return v - (1 << bits) if v >> (bits - 1) else v


class Stubs:
    """The calls a run makes: (callee, argument values, memory state)."""

    def __init__(self, seed):
        self.seed = seed
        self.log = []
        self.rets = []          # the IR side: each call's result width and extension

    def ret(self):
        return h32(len(self.log) * 31 + self.seed + 99)

    def native(self, mem, name, args):
        if name in ("__memcpy", "__memmove") or name.startswith("llvm.memcpy") or name.startswith("llvm.memmove"):
            d, s, n = args[0], args[1], args[2]
            if n > 4096:
                raise UB("huge memcpy")
            data = [mem.rd(s + k) for k in range(n)]
            for k in range(n):
                mem.wr(d + k, data[k])
            return True
        if name == "__memset" or name.startswith("llvm.memset"):
            d, c, n = args[0], args[1], args[2]
            if n > 4096:
                raise UB("huge memset")
            for k in range(n):
                mem.wr(d + k, c)
            return True
        return False


# ---- the IR side -----------------------------------------------------------------------------

class IRRun:
    def __init__(self, fn, gaddr, allocas, seed, budget=40000):
        self.fn, self.mod = fn, fn.module
        self.L = self.mod.layout
        self.gaddr = gaddr
        self.allocas = allocas
        self.mem = Memory(seed)
        self.stubs = Stubs(seed)
        self.budget = budget

    def val(self, env, v):
        k = v.kind
        if k == "ssa":
            return env[v.name]
        if k == "int":
            return v.value & m(v.ty.bits) if v.ty.kind == "int" else v.value & 0xFFFF
        if k in ("null", "zero", "undef"):
            return 0
        if k == "global":
            return (self.gaddr[v.name] + v.off) & 0xFFFF
        raise UB("value %s" % k)

    def run(self, args, varargs=()):
        fn = self.fn
        env = {}
        for (p, t, ext), a in zip(fn.params, args):
            env[p] = a
        # variadic arguments as cells after the fixed ones
        ncell = 0
        for p, t, ext in fn.params:
            ncell += 2 if (t.kind == "int" and t.bits > 16) else 1
        self.vabase = ARGS + 2 * ncell
        for n, c in enumerate(varargs):
            self.mem.wrn(self.vabase + 2 * n, 2, c)
        blk = fn.blocks[0]
        prev = None
        steps = 0
        while True:
            # phis, all at once
            phis = [i for i in blk.insts if i.op == "phi"]
            if phis:
                vals = []
                for ph in phis:
                    j = ph.attrs["labels"].index(prev)
                    vals.append(self.val(env, ph.args[j]))
                for ph, v in zip(phis, vals):
                    env[ph.dest] = v
            nxt = None
            for i in blk.insts:
                if i.op == "phi":
                    continue
                steps += 1
                if steps > self.budget:
                    raise Budget()
                r = self.step(env, i)
                if r is not None:
                    if r[0] == "ret":
                        return r[1], self.stubs.log, self.mem.state()
                    nxt = r[1]
                    break
            prev, blk = blk.name, fn.bymap[nxt]

    def step(self, env, i):
        op, a = i.op, i.args
        t = i.ty
        V = lambda x: self.val(env, x)
        if op in ir.BIN_OPS:
            bits = t.bits
            x, y = V(a[0]), V(a[1])
            if op == "add":
                r = x + y
            elif op == "sub":
                r = x - y
            elif op == "mul":
                r = x * y
            elif op == "and":
                r = x & y
            elif op == "or":
                r = x | y
            elif op == "xor":
                r = x ^ y
            elif op == "shl":
                if y >= bits:
                    raise UB("shift")
                r = x << y
            elif op == "lshr":
                if y >= bits:
                    raise UB("shift")
                r = x >> y
            elif op == "ashr":
                if y >= bits:
                    raise UB("shift")
                r = sx(x, bits) >> y
            elif op in ("udiv", "urem"):
                if y == 0:
                    raise UB("div0")
                r = x // y if op == "udiv" else x % y
            elif op in ("sdiv", "srem"):
                sxv, syv = sx(x, bits), sx(y, bits)
                if syv == 0:
                    raise UB("div0")
                q = abs(sxv) // abs(syv)
                if (sxv < 0) != (syv < 0):
                    q = -q
                r = q if op == "sdiv" else sxv - q * syv
            else:
                raise UB("float")
            env[i.dest] = r & m(bits)
            return None
        if op == "icmp":
            ot = i.attrs["opty"]
            bits = ot.bits if ot.kind == "int" else 16
            x, y = V(a[0]), V(a[1])
            pr = i.attrs["pred"]
            if pr in ("slt", "sle", "sgt", "sge"):
                x, y = sx(x, bits), sx(y, bits)
            r = {"eq": x == y, "ne": x != y, "slt": x < y, "sle": x <= y, "sgt": x > y,
                 "sge": x >= y, "ult": x < y, "ule": x <= y, "ugt": x > y, "uge": x >= y}[pr]
            env[i.dest] = int(r)
            return None
        if op == "select":
            env[i.dest] = V(a[1]) if V(a[0]) & 1 else V(a[2])
            return None
        if op in ("zext", "trunc", "ptrtoint", "inttoptr", "bitcast", "freeze"):
            bits = t.bits if t.kind == "int" else 16
            env[i.dest] = V(a[0]) & m(bits)
            return None
        if op == "sext":
            sb = i.attrs["srcty"].bits
            env[i.dest] = sx(V(a[0]), sb) & m(t.bits)
            return None
        if op == "gep":
            src = i.attrs["srcty"]
            addr = V(a[0])
            ty_ = src
            for n, x in enumerate(a[1:]):
                xv = sx(V(x), x.ty.bits) if x.ty.kind == "int" else V(x)
                if n == 0:
                    addr += xv * self.L.size(ty_)
                    continue
                ty_ = ir.resolve_struct(self.mod, ty_)
                if ty_.kind == "struct":
                    addr += self.L.field_offset(ty_, x.value)
                    ty_ = ty_.fields[x.value]
                else:
                    addr += xv * self.L.size(ty_.elem)
                    ty_ = ty_.elem
            env[i.dest] = addr & 0xFFFF
            return None
        if op == "load":
            p = V(a[0])
            if t.kind == "ptr":
                env[i.dest] = self.mem.rdn(p, 2)
            elif t.bits == 1:
                # clang keeps a boolean that only ever holds 0 or 1 as i1; random memory doesn't
                b = self.mem.rd(p)
                if b > 1:
                    raise UB("i1 load of %d" % b)
                env[i.dest] = b
            else:
                env[i.dest] = self.mem.rdn(p, store_bytes(t.bits)) & m(t.bits)
            return None
        if op == "store":
            v, p = V(a[0]), V(a[1])
            n = 2 if a[0].ty.kind == "ptr" else store_bytes(a[0].ty.bits)
            self.mem.wrn(p, n, v)
            return None
        if op == "alloca":
            env[i.dest] = (FRAME + self.allocas[i.dest]) & 0xFFFF
            return None
        if op == "call" or op == "icall":
            return self.call(env, i)
        if op == "br":
            return ("br", i.attrs["labels"][0])
        if op == "condbr":
            return ("br", i.attrs["labels"][0] if V(a[0]) & 1 else i.attrs["labels"][1])
        if op == "switch":
            x = V(a[0])
            for cv, lab in i.attrs["cases"]:
                if cv & m(a[0].ty.bits) == x:
                    return ("br", lab)
            return ("br", i.attrs["default"])
        if op == "ret":
            return ("ret", V(a[0]) if a else None)
        if op == "unreachable":
            raise UB("unreachable")
        raise UB("op %s" % op)

    def call(self, env, i):
        V = lambda x: self.val(env, x)
        if i.op == "call":
            name = i.attrs["callee"]
            args = i.args
        else:
            name = "indirect:%04x" % V(i.args[0])
            args = i.args[1:]
        if name.startswith("llvm."):
            base = name.split(".")[1]
            if base in ("smax", "smin", "umax", "umin"):
                bits = i.ty.bits
                x, y = V(args[0]), V(args[1])
                if base[0] == "s":
                    x, y = sx(x, bits), sx(y, bits)
                r = max(x, y) if base[1:] == "max" else min(x, y)
                env[i.dest] = r & m(bits)
                return None
            if base == "abs":
                bits = i.ty.bits
                env[i.dest] = abs(sx(V(args[0]), bits)) & m(bits)
                return None
            if base == "usub":
                env[i.dest] = max(V(args[0]) - V(args[1]), 0)
                return None
            if base == "fshl":
                bits = i.ty.bits
                x, y, s = V(args[0]), V(args[1]), V(args[2]) % bits
                env[i.dest] = ((x << s) | (y >> (bits - s))) & m(bits) if s else x
                return None
            if base == "va_start":
                self.mem.wrn(V(args[0]), 2, self.vabase)
                return None
            if base == "va_end":
                return None
            if base == "va_copy":
                self.mem.wrn(V(args[0]), 2, self.mem.rdn(V(args[1]), 2))
                return None
            if base in ("memcpy", "memmove", "memset"):
                vals = [V(x) for x in args[:3]]
                self.stubs.native(self.mem, "__" + base, vals)
                self.stubs.log.append(("__" + base, tuple(vals), self.mem.state()))
                self.stubs.rets.append(None)
                return None
            raise UB("intrinsic %s" % name)
        vals = []
        for x in args:
            v = V(x)
            if x.ty.kind == "int" and x.ty.bits > 16:
                vals.append(("l" if x.ty.bits <= 32 else "q", v))
            elif x.ty.kind == "int" and x.ty.bits <= 8:
                vals.append(("b" + (x.ext or ""), v))
            else:
                vals.append(("w", v))
        r = self.stubs.ret()
        self.stubs.log.append((name, tuple(vals), self.mem.state()))
        rbits = i.ty.bits if i.ty.kind == "int" else 16
        self.stubs.rets.append((rbits, i.attrs.get("retext")))
        if i.dest:
            bits = i.ty.bits if i.ty.kind == "int" else 16
            env[i.dest] = r & m(bits)
        return None


# ---- the VM side -----------------------------------------------------------------------------

class VMRun:
    def __init__(self, b, omap, directory, fnnames, addrlist, gaddr, retinfo, seed, budget=400000,
                 ir_rets=None):
        self.ir_rets = ir_rets or []
        self.b, self.omap = b, omap
        self.directory, self.fnnames = directory, fnnames
        self.addrlist, self.gaddr = addrlist, gaddr
        self.retinfo = retinfo
        self.mem = Memory(seed)
        self.stubs = Stubs(seed)
        self.budget = budget

    def addr(self, i):
        name, off = self.addrlist[i]
        return (self.gaddr[name] + off) & 0xFFFF

    def run(self, name, argcells, varcells=()):
        from verify import parse_header
        b = self.b
        loc, frame, h = parse_header(b)
        nparam = self.directory[name][0]
        cells = list(argcells) + [0x5A5A] * loc
        for n, c in enumerate(varcells):
            self.mem.wrn(ARGS + 2 * (nparam + n), 2, c)
        ins = asm.decode(b, self.omap, h)
        at = {x[0]: n for n, x in enumerate(ins)}
        st = []
        mem = self.mem
        pc = 0
        steps = 0
        M16 = 0xFFFF
        def pop():
            return st.pop()
        def popn(n):
            vs = st[len(st) - n:]
            del st[len(st) - n:]
            return vs
        def join(vs):
            r = 0
            for k, c in enumerate(vs):
                r |= c << (16 * k)
            return r
        def split(v, n):
            return [(v >> (16 * k)) & M16 for k in range(n)]
        while True:
            steps += 1
            if steps > self.budget:
                raise Budget()
            off, end, f, vals, extra = ins[pc]
            op = f.op
            nxt = pc + 1
            if op == "K":
                st.append(vals[0] & M16)
            elif op == "K2":
                st.extend(split(vals[0], 2))
            elif op == "K4":
                st.extend(split(vals[0], 4))
            elif op in ("LDL", "LDL2", "LDL4"):
                n = {"LDL": 1, "LDL2": 2, "LDL4": 4}[op]
                st.extend(cells[vals[0]:vals[0] + n])
            elif op in ("STL", "STL2", "STL4", "TEE", "TEE2"):
                n = 1 if op in ("STL", "TEE") else 2 if op.endswith("2") else 4
                vs = popn(n)
                cells[vals[0]:vals[0] + n] = vs
                if op.startswith("TEE"):
                    st.extend(vs)
            elif op == "LEA":
                st.append((FRAME + vals[0]) & M16)
            elif op == "KA":
                st.append(self.addr(vals[0]))
            elif op in ("DROP", "DROP2", "DROP4"):
                popn({"DROP": 1, "DROP2": 2, "DROP4": 4}[op])
            elif op == "DUP":
                st.append(st[-1])
            elif op == "SWAP":
                st[-1], st[-2] = st[-2], st[-1]
            elif op in ("LDW", "LDB", "LDSB", "LD2", "LD4"):
                p = (pop() + vals[1]) & M16
                st.extend(self.load(op, p))
            elif op == "TST2":
                p = (pop() + vals[1]) & M16
                st.append(int(mem.rdn(p, 4) != 0))
            elif op == "TST2A":
                st.append(int(mem.rdn(self.addr(vals[1]), 4) != 0))
            elif op in ("LDWA", "LDBA", "LDSBA", "LD2A", "LD4A"):
                st.extend(self.load(op[:-1], self.addr(vals[1])))
            elif op in ("STW", "STB", "ST2", "ST4"):
                n = {"STW": 1, "STB": 1, "ST2": 2, "ST4": 4}[op]
                v = join(popn(n))
                p = (pop() + vals[1]) & M16
                self.store(op, p, v)
            elif op in ("STWA", "STBA", "ST2A", "ST4A"):
                n = {"STWA": 1, "STBA": 1, "ST2A": 2, "ST4A": 4}[op]
                v = join(popn(n))
                self.store(op[:-1], self.addr(vals[1]), v)
            elif op in ("BSET", "BCLR"):
                p = (pop() + vals[1]) & M16
                x = mem.rd(p)
                mem.wr(p, x | vals[2] if op == "BSET" else x & ~vals[2])
            elif op in ("BSETA", "BCLRA"):
                p = self.addr(vals[1])
                x = mem.rd(p)
                mem.wr(p, x | vals[2] if op == "BSETA" else x & ~vals[2])
            elif op in W2:
                y = pop()
                x = pop()
                st.append(W2[op](x, y) & M16)
            elif op in W1:
                st.append(W1[op](pop()) & M16)
            elif op in WI:
                st.append(WI[op](pop(), vals[0]) & M16)
            elif op == "IDX":
                i_ = pop()
                base = pop()
                st.append((base + i_ * vals[0]) & M16)
            elif op == "SEL":
                y = pop()
                x = pop()
                c = pop()
                if c not in (0, 1):
                    raise AssertionError("SEL condition %#x" % c)
                st.append(x if c else y)
            elif op in L2:
                y = join(popn(2))
                x = join(popn(2))
                r = L2[op](x, y)
                if op[:2] in ("EQ", "NE", "LT", "LE", "GT", "GE"):
                    st.append(r)
                else:
                    st.extend(split(r & 0xFFFFFFFF, 2))
            elif op in ("SHL2", "SHRU2", "SHRS2"):
                s = pop()
                x = join(popn(2))
                if s >= 32:
                    raise UB("vm shift")
                r = x << s if op == "SHL2" else x >> s if op == "SHRU2" else sx(x, 32) >> s
                st.extend(split(r & 0xFFFFFFFF, 2))
            elif op in ("SHL4", "SHRU4", "SHRS4"):
                s = pop()
                x = join(popn(4))
                r = x << s if op == "SHL4" else x >> s if op == "SHRU4" else sx(x, 64) >> s
                st.extend(split(r & m(64), 4))
            elif op in Q2:
                y = join(popn(4))
                x = join(popn(4))
                r = Q2[op](x, y)
                if op in ("EQ4", "NE4"):
                    st.append(r)
                else:
                    st.extend(split(r & m(64), 4))
            elif op == "NEG2":
                st.extend(split(-join(popn(2)) & 0xFFFFFFFF, 2))
            elif op == "ABS2":
                st.extend(split(abs(sx(join(popn(2)), 32)) & 0xFFFFFFFF, 2))
            elif op == "NZ2":
                st.append(int(join(popn(2)) != 0))
            elif op == "NZ4":
                st.append(int(join(popn(4)) != 0))
            elif op == "SX2":
                st.extend(split(sx(pop(), 16) & 0xFFFFFFFF, 2))
            elif op == "ZX2":
                st.extend([pop(), 0])
            elif op == "TR2":
                x = popn(2)
                st.append(x[0])
            elif op == "ZX4":
                st.extend([pop(), 0, 0, 0])
            elif op == "TR4":
                st.append(popn(4)[0])
            elif op == "ZX24":
                st.extend(popn(2) + [0, 0])
            elif op == "TR42":
                st.extend(popn(4)[:2])
            elif op in ("SEL2", "SEL4"):
                n = 2 if op == "SEL2" else 4
                y = popn(n)
                x = popn(n)
                c = pop()
                if c not in (0, 1):
                    raise AssertionError("SEL condition %#x" % c)
                st.extend(x if c else y)
            elif op in ("CALL", "CALLV", "CALLI"):
                if op == "CALLI":
                    fp = pop()
                    callee = "indirect:%04x" % fp
                    ncell = vals[0]
                    rk = {0: "", 1: "w", 2: "l", 4: "q"}[vals[1]]
                else:
                    callee = self.fnnames[vals[0]]
                    n, v, rk = self.directory[callee]
                    ncell = n + (vals[1] if op == "CALLV" else 0)
                argc = popn(ncell)
                self.do_call(callee, argc, rk, st)
            elif op == "VASTART":
                p = pop()
                mem.wrn(p, 2, ARGS + 2 * nparam)
            elif op == "BR":
                nxt = at[end + vals[0]]
            elif op in ("BZ", "BNZ"):
                c = pop()
                if (c == 0) == (op == "BZ"):
                    nxt = at[end + vals[0]]
            elif op in BCC:
                y = pop()
                x = pop()
                if BCC[op](x, y):
                    nxt = at[end + vals[-1]]
            elif op in ("BEQI", "BNEI"):
                x = pop()
                if (x == vals[0]) == (op == "BEQI"):
                    nxt = at[end + vals[1]]
            elif op in ("SWITCH", "SWITCH2"):
                x = pop() if op == "SWITCH" else join(popn(2))
                cases, d = extra
                tgt = d
                for k, t in cases:
                    if k == x:
                        tgt = t
                        break
                nxt = at[end + tgt]
            elif op in ("RET", "RETW", "RET2", "RET4"):
                n = {"RET": 0, "RETW": 1, "RET2": 2, "RET4": 4}[op]
                r = popn(n) if n else None
                return r, self.stubs.log, self.mem.state()
            elif op == "TRAP":
                raise UB("trap")
            else:
                raise AssertionError("VM has no %s" % op)
            pc = nxt

    def load(self, op, p):
        mem = self.mem
        if op == "LDW":
            return [mem.rdn(p, 2)]
        if op == "LDB":
            return [mem.rd(p)]
        if op == "LDSB":
            return [sx(mem.rd(p), 8) & 0xFFFF]
        if op == "LD2":
            v = mem.rdn(p, 4)
            return [v & 0xFFFF, v >> 16]
        if op == "LD4":
            v = mem.rdn(p, 8)
            return [(v >> (16 * k)) & 0xFFFF for k in range(4)]
        raise AssertionError(op)

    def store(self, op, p, v):
        n = {"STW": 2, "STB": 1, "ST2": 4, "ST4": 8}[op]
        self.mem.wrn(p, n, v)

    def do_call(self, callee, argc, rk, st):
        if self.stubs.native(self.mem, callee, argc[:3]) or callee in ("__memcpy", "__memset", "__memmove"):
            self.stubs.log.append((callee, tuple(argc), self.mem.state()))
            return
        k = len(self.stubs.log)
        r = self.stubs.ret()
        self.stubs.log.append((callee, tuple(argc), self.mem.state()))
        if rk == "w":
            # the callee's convention for its result, as the IR call site says it
            bits, ext = self.ir_rets[k] if k < len(self.ir_rets) and self.ir_rets[k] else \
                self.retinfo.get(callee, (16, None))
            if bits == 8 and ext == "S":
                r = sx(r, 8)
            elif bits == 8 and ext == "Z":
                r &= 0xFF
            elif bits == 1:
                r &= 1
            st.append(r & 0xFFFF)
        elif rk == "l":
            st.extend([r & 0xFFFF, (r >> 16) & 0xFFFF])
        elif rk == "q":
            r = r | (h32(r) << 32)
            st.extend([(r >> (16 * k)) & 0xFFFF for k in range(4)])


def s16(x):
    return sx(x, 16)


def divs(x, y):
    a, b = s16(x), s16(y)
    if b == 0:
        raise UB("vm div0")
    q = abs(a) // abs(b)
    return -q if (a < 0) != (b < 0) else q


def rems(x, y):
    a, b = s16(x), s16(y)
    return a - divs(x, y) * b


def nz(y):
    if y == 0:
        raise UB("vm div0")
    return y


W2 = {"ADD": lambda x, y: x + y, "SUB": lambda x, y: x - y, "MUL": lambda x, y: x * y,
      "DIVS": divs, "REMS": rems, "DIVU": lambda x, y: x // nz(y), "REMU": lambda x, y: x % nz(y),
      "SHL": lambda x, y: x << y if y < 16 else 0, "SHRU": lambda x, y: x >> y,
      "SHRS": lambda x, y: s16(x) >> min(y, 15), "AND": lambda x, y: x & y,
      "OR": lambda x, y: x | y, "XOR": lambda x, y: x ^ y,
      "MINS": lambda x, y: min(s16(x), s16(y)), "MAXS": lambda x, y: max(s16(x), s16(y)),
      "MINU": min, "MAXU": max, "SUBSATU": lambda x, y: max(x - y, 0),
      "ROTL": lambda x, n: ((x << (n & 15)) | (x >> (16 - (n & 15)))) if n & 15 else x,
      "EQ": lambda x, y: int(x == y), "NE": lambda x, y: int(x != y),
      "LTS": lambda x, y: int(s16(x) < s16(y)), "LES": lambda x, y: int(s16(x) <= s16(y)),
      "GTS": lambda x, y: int(s16(x) > s16(y)), "GES": lambda x, y: int(s16(x) >= s16(y)),
      "LTU": lambda x, y: int(x < y), "LEU": lambda x, y: int(x <= y),
      "GTU": lambda x, y: int(x > y), "GEU": lambda x, y: int(x >= y)}
W1 = {"NEG": lambda x: -x, "NOT": lambda x: ~x, "ZXB": lambda x: x & 0xFF,
      "SXB": lambda x: sx(x, 8), "ABS": lambda x: abs(s16(x)), "EQZ": lambda x: int(x == 0),
      "NEZ": lambda x: int(x != 0)}
WI = {"ADDI": lambda x, c: x + c, "ANDI": lambda x, c: x & c, "ORI": lambda x, c: x | c,
      "XORI": lambda x, c: x ^ c, "MULI": lambda x, c: x * c, "SHLI": lambda x, n: x << n,
      "SHRUI": lambda x, n: x >> n, "SHRSI": lambda x, n: s16(x) >> n,
      "EQI": lambda x, c: int(x == c), "NEI": lambda x, c: int(x != c)}


def s32(x):
    return sx(x, 32)


def divs32(x, y):
    a, b = s32(x), s32(y)
    if b == 0:
        raise UB("vm div0")
    q = abs(a) // abs(b)
    return -q if (a < 0) != (b < 0) else q


L2 = {"ADD2": lambda x, y: x + y, "SUB2": lambda x, y: x - y, "MUL2": lambda x, y: x * y,
      "DIVS2": divs32, "REMS2": lambda x, y: s32(x) - divs32(x, y) * s32(y),
      "DIVU2": lambda x, y: x // nz(y), "REMU2": lambda x, y: x % nz(y),
      "AND2": lambda x, y: x & y, "OR2": lambda x, y: x | y, "XOR2": lambda x, y: x ^ y,
      "MINS2": lambda x, y: min(s32(x), s32(y)), "MAXS2": lambda x, y: max(s32(x), s32(y)),
      "MINU2": min, "MAXU2": max,
      "EQ2": lambda x, y: int(x == y), "NE2": lambda x, y: int(x != y),
      "LTS2": lambda x, y: int(s32(x) < s32(y)), "LES2": lambda x, y: int(s32(x) <= s32(y)),
      "GTS2": lambda x, y: int(s32(x) > s32(y)), "GES2": lambda x, y: int(s32(x) >= s32(y)),
      "LTU2": lambda x, y: int(x < y), "LEU2": lambda x, y: int(x <= y),
      "GTU2": lambda x, y: int(x > y), "GEU2": lambda x, y: int(x >= y)}
Q2 = {"ADD4": lambda x, y: x + y, "AND4": lambda x, y: x & y, "OR4": lambda x, y: x | y,
      "XOR4": lambda x, y: x ^ y, "EQ4": lambda x, y: int(x == y), "NE4": lambda x, y: int(x != y)}
BCC = {"BEQ": lambda x, y: x == y, "BNE": lambda x, y: x != y,
       "BLTS": lambda x, y: s16(x) < s16(y), "BLES": lambda x, y: s16(x) <= s16(y),
       "BGTS": lambda x, y: s16(x) > s16(y), "BGES": lambda x, y: s16(x) >= s16(y),
       "BLTU": lambda x, y: x < y, "BLEU": lambda x, y: x <= y,
       "BGTU": lambda x, y: x > y, "BGEU": lambda x, y: x >= y}
