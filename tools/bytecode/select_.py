"""Instruction selection: a lowered function (lower.FnLower after slots) to abstract bytecode.

Output: Code(name, blocks=[(label, [abstract instruction, ...]), ...], nparam, ncells, frame)
in layout order; branches name labels, and a block falls through to the next one.  The call
directory and global addresses are still names here: the assembler gives them numbers.
"""
import collections
from ir import Val, ity
from lower import kind_of, u, sx, LowerError
from isa import INVERT

CMP = {"eq": "EQ", "ne": "NE", "slt": "LTS", "sle": "LES", "sgt": "GTS", "sge": "GES",
       "ult": "LTU", "ule": "LEU", "ugt": "GTU", "uge": "GEU"}
SIGNED = {"slt", "sle", "sgt", "sge"}
UNSIGNED = {"ult", "ule", "ugt", "uge"}
BIN = {"add": "ADD", "sub": "SUB", "mul": "MUL", "sdiv": "DIVS", "udiv": "DIVU", "srem": "REMS",
       "urem": "REMU", "shl": "SHL", "lshr": "SHRU", "ashr": "SHRS", "and": "AND", "or": "OR",
       "xor": "XOR"}
SUFFIX = {"w": "", "l": "2", "q": "4"}
PURE_INTR = {"smax": "MAXS", "smin": "MINS", "umax": "MAXU", "umin": "MINU"}


class Code:
    def __init__(self, name):
        self.name = name
        self.blocks = []
        self.nparam = self.ncells = self.frame = 0
        self.calls = {}          # callee -> (argument cells, result kind) as this function sees it
        self.vararg = False


class Selector:
    def __init__(self, lw):
        self.lw = lw
        self.fn = lw.fn
        self.stats = lw.stats
        self.out = None

    def emit(self, *ins):
        self.out.append(ins)

    # ---- values -------------------------------------------------------------------------------

    def st(self, v):
        """Extension state of an i8 operand ('Z', 'S', 'ZS', '' or None for a constant)."""
        if v.kind == "ssa":
            return self.lw.ext.get(v.name, "")
        return None

    def const(self, v, kind, bits, need):
        if v.kind in ("null", "zero", "undef"):
            val = 0
        elif v.kind == "int":
            val = v.value
        else:
            raise LowerError("const of %s" % v.kind)
        if kind == "w":
            if bits == 1:
                c = val & 1
            elif bits == 8:
                c = u(val, 8) if need == "Z" else u(sx(val, 8), 16)
            elif bits < 16:
                c = u(val, bits)        # the odd widths come from bit-mask switches: zero-extend
            else:
                c = u(val, 16)
            self.emit("K", c)
        elif kind == "l":
            self.emit("K2", u(val, 32))
        else:
            self.emit("K4", u(val, 64))
        if bits == 8:
            return "ZS" if u(val, 8) < 128 else need or "S"
        return "Z"

    def value(self, v, need=None):
        """Push v; for an i8, make sure of need ('Z' or 'S'); return the state pushed."""
        lw = self.lw
        t = v.ty
        kind = kind_of(t) if t.kind != "label" else "w"
        bits = t.bits if t.kind == "int" else 16
        if v.kind == "ssa":
            if v.name in lw.allocas:
                self.emit("LEA", lw.allocas[v.name])
                return "Z"
            if v.name in lw.stacked:
                s = self.inst(lw.defs[v.name], need)
            else:
                k = lw.var_kind(v.name)
                self.emit("LDL" + SUFFIX[k].replace("4", "4"), lw.slot[v.name])
                s = lw.ext.get(v.name, "")
            if bits == 8 and need and need not in (s or ""):
                self.emit("ZXB" if need == "Z" else "SXB")
                self.stats["normalise " + need] += 1
                s = need
            return s
        if v.kind == "global":
            self.emit("KA", (v.name, v.off))
            return "Z"
        return self.const(v, kind, bits, need)

    # ---- instructions -------------------------------------------------------------------------

    def mem(self, i, pk, kind, bits, store):
        """Emit a memory access's pointer; return (space, absolute-address or None, offset)."""
        lw = self.lw
        p = i.args[pk]
        sp, why = lw.space_of(i, pk)
        self.stats["space " + why] += 1
        off = i.attrs.get("off", 0)
        if p.kind == "global":
            return sp, (p.name, p.off + off), 0
        if p.kind in ("null", "int"):
            return sp, ("", (p.value if p.kind == "int" else 0) + off), 0
        self.value(p)
        return sp, None, off

    def inst(self, i, need=None):
        """Emit i with its result left on the stack; return the result's i8 state."""
        op, a = i.op, i.args
        t = i.ty
        if op in BIN:
            kind = kind_of(t)
            bits = t.bits
            n0 = n1 = None
            if bits == 8:
                if op in ("lshr", "udiv", "urem"):
                    n0 = n1 = "Z"
                elif op in ("ashr", "sdiv", "srem"):
                    n0, n1 = "S", ("Z" if op == "ashr" else "S")
                elif op in ("shl",):
                    n1 = "Z"
            if bits not in (1, 8, 16, 32, 64):
                self.stats["odd width %d" % bits] += 1
            if kind == "w" or op in ("shl", "lshr", "ashr") and kind in "lq" and a[1].kind == "int":
                self.value(a[0], n0)
                if kind == "w":
                    self.value(a[1], n1)
                else:
                    self.emit("K", a[1].value & 0xFFFF)
            else:
                self.value(a[0], n0)
                if op in ("shl", "lshr", "ashr"):
                    self.value(a[1])
                    self.emit("TR" + SUFFIX[kind])
                else:
                    self.value(a[1], n1)
            name = BIN[op] + SUFFIX[kind]
            if kind == "q" and name not in ("ADD4", "AND4", "OR4", "XOR4", "SHL4", "SHRU4", "SHRS4"):
                raise LowerError("64-bit %s" % op)
            self.emit(name)
            return self.lw.natural(i, self.st) if bits == 8 else "Z"
        if op == "icmp":
            ot = i.attrs["opty"]
            kind = kind_of(ot)
            pred = i.attrs["pred"]
            n = self.cmp_need(i)
            self.value(a[0], n)
            self.value(a[1], n)
            self.emit(CMP[pred] + SUFFIX[kind])
            return "Z"
        if op == "select" and t.kind == "int" and t.bits == 1:
            # on 0/1 values: c ? 1 : b is c | b, c ? b : 0 is c & b, c ? 1 : 0 is c
            one = lambda v: v.kind == "int" and v.value & 1
            zero = lambda v: v.kind in ("int", "null", "zero") and not (v.value & 1 if v.kind == "int" else 0)
            if one(a[1]) and zero(a[2]):
                self.value(a[0])
                return "Z"
            if zero(a[1]) and one(a[2]):
                self.value(a[0])
                self.emit("EQZ")
                return "Z"
            if one(a[1]):
                self.value(a[0])
                self.value(a[2])
                self.emit("OR")
                return "Z"
            if zero(a[2]):
                self.value(a[0])
                self.value(a[1])
                self.emit("AND")
                return "Z"
        if op == "select":
            kind = kind_of(t)
            self.value(a[0])
            s1 = self.value(a[1], need)
            s2 = self.value(a[2], need)
            self.emit("SEL" + SUFFIX[kind])
            return self.lw.natural(i, self.st)
        if op in ("zext", "sext", "trunc"):
            return self.cast(i, need)
        if op == "load":
            kind = kind_of(t)
            bits = t.bits if t.kind == "int" else 16
            sp, absaddr, off = self.mem(i, 0, kind, bits, False)
            if kind == "w" and bits <= 8:
                signed = need == "S" or i.dest in self.lw.sload
                name = "LDSB" if signed else "LDB"
                res = "S" if signed else "Z"
            else:
                name = {"w": "LDW", "l": "LD2", "q": "LD4"}[kind]
                res = "Z"
            if absaddr is not None:
                self.emit(name + "A", sp, absaddr)
            else:
                self.emit(name, sp, off)
            return res
        if op == "gep":
            self.value(a[0])
            for v, s in zip(a[1:], i.attrs["scales"]):
                if kind_of(v.ty) != "w":
                    self.value(v)
                    self.emit("TR2")
                else:
                    self.value(v, "S" if v.ty.bits == 8 else None)
                self.emit("IDX", s)
            if i.attrs["coff"]:
                self.emit("ADDI", u(i.attrs["coff"], 16))
            return "Z"
        if op == "call" or op == "icall":
            return self.call(i)
        raise LowerError("no selection for %s" % op)

    def cmp_need(self, i):
        ot = i.attrs["opty"]
        if not (ot.kind == "int" and ot.bits == 8):
            return None
        pred = i.attrs["pred"]
        if pred in SIGNED:
            return "S"
        if pred in UNSIGNED:
            return "Z"
        s0, s1 = self.st(i.args[0]), self.st(i.args[1])
        both = [s for s in (s0, s1) if s is not None]
        for fam in ("Z", "S"):
            if all(fam in s for s in both):
                return fam if len(both) < 2 or True else None
        return "Z"

    def cast(self, i, need):
        op, v = i.op, i.args[0]
        st_, dt = i.attrs["srcty"], i.ty
        sk, dk = kind_of(st_), kind_of(dt)
        sb = st_.bits if st_.kind == "int" else 16
        db = dt.bits if dt.kind == "int" else 16
        if op == "zext":
            if sb == 1:
                self.value(v)
            elif sb == 8:
                self.value(v, "Z")
            else:
                self.value(v)
            if sk == "w" and dk == "l":
                self.emit("ZX2")
            elif sk == "w" and dk == "q":
                self.emit("ZX4")
            elif sk == "l" and dk == "q":
                self.emit("ZX24")
            return "Z" if db == 8 else "Z"
        if op == "sext":
            if sb == 1:
                self.value(v)
                self.emit("NEG")
                if dk == "l":
                    self.emit("SX2")
                elif dk == "q":
                    raise LowerError("sext i1 to i64")
                return "S"
            if sb == 8:
                self.value(v, "S")
            else:
                self.value(v)
            if sk == "w" and dk == "l":
                self.emit("SX2")
            elif dk == "q":
                raise LowerError("sext to i64")
            return "S"
        if op == "trunc":
            self.value(v)
            if sk == "l" and dk == "w":
                self.emit("TR2")
            elif sk == "q" and dk == "w":
                self.emit("TR4")
            elif sk == "q" and dk == "l":
                self.emit("TR42")
            if db == 1:
                self.emit("ANDI", 1)
                return "Z"
            return ""
        raise LowerError(op)

    def call_sig(self, i):
        """(cells of fixed arguments, cells of variadic arguments, result kind)."""
        fnty = i.attrs.get("fnty")
        args = i.args if i.op == "call" else i.args[1:]
        cells = [{"w": 1, "l": 2, "q": 4}[kind_of(x.ty)] for x in args]
        if fnty is not None and fnty.vararg:
            nfix = len(fnty.params)
            return sum(cells[:nfix]), sum(cells[nfix:]), kind_of(i.ty) if i.ty.kind != "void" else ""
        return sum(cells), None, kind_of(i.ty) if i.ty.kind != "void" else ""

    def call(self, i):
        lw = self.lw
        if i.op == "call":
            callee = i.attrs["callee"]
            if callee.startswith("llvm."):
                return self.intrinsic(i, callee)
        args = i.args if i.op == "call" else i.args[1:]
        for x in args:
            self.value(x, x.ext if x.ty.kind == "int" and x.ty.bits == 8 else None)
        fix, var, rk = self.call_sig(i)
        if i.op == "icall":
            self.value(i.args[0])
            self.emit("CALLI", fix + (var or 0), {"": 0, "w": 1, "l": 2, "q": 4}[rk])
        elif var is not None:
            self.emit("CALLV", callee, var)
            self.code.calls.setdefault(callee, set()).add((fix, "v", rk))
        else:
            self.emit("CALL", callee)
            self.code.calls.setdefault(callee, set()).add((fix, "", rk))
        if rk == "w" and i.ty.bits == 8:
            return i.attrs.get("retext") or ""
        return "Z"

    def intrinsic(self, i, name):
        parts = name.split(".")
        base = parts[1]
        a = i.args
        if base in PURE_INTR:
            kind = kind_of(i.ty)
            n = None
            if i.ty.bits == 8:
                n = "S" if base[0] == "s" else "Z"
            self.value(a[0], n)
            self.value(a[1], n)
            self.emit(PURE_INTR[base] + SUFFIX[kind])
            return n or "Z"
        if base == "abs":
            kind = kind_of(i.ty)
            self.value(a[0], "S" if i.ty.bits == 8 else None)
            self.emit("ABS" + SUFFIX[kind])
            return "S"
        if base == "usub":
            self.value(a[0], "Z" if i.ty.bits == 8 else None)
            self.value(a[1], "Z" if i.ty.bits == 8 else None)
            self.emit("SUBSATU")
            return "Z"
        if base == "fshl":
            if not (a[0].kind == a[1].kind == "ssa" and a[0].name == a[1].name) or i.ty.bits != 16:
                raise LowerError("funnel shift")
            self.value(a[0])
            self.value(a[2])
            self.emit("ROTL")
            return "Z"
        if base in ("memcpy", "memmove", "memset"):
            self.value(a[0])
            self.value(a[1], "Z" if base == "memset" else None)
            self.value(a[2])
            nm = "__" + base
            self.emit("CALL", nm)
            self.code.calls.setdefault(nm, set()).add((3, "", ""))
            return None
        if base == "va_start":
            self.value(a[0])
            self.emit("VASTART")
            return None
        if base == "va_end":
            return None
        if base == "va_copy":
            self.value(a[0])
            self.value(a[1])
            self.emit("LDW", 0, 0)
            self.emit("STW", 0, 0)
            return None
        raise LowerError("intrinsic %s" % name)

    # ---- roots --------------------------------------------------------------------------------

    def root(self, i, nxt):
        lw = self.lw
        op = i.op
        if op == "store":
            kind = kind_of(i.ty)
            bits = i.ty.bits if i.ty.kind == "int" else 16
            sp, absaddr, off = self.mem(i, 1, kind, bits, True)
            self.value(i.args[0])
            name = {"w": "STW", "l": "ST2", "q": "ST4"}[kind]
            if kind == "w" and bits <= 8:
                name = "STB"
            if absaddr is not None:
                self.emit(name + "A", sp, absaddr)
            else:
                self.emit(name, sp, off)
            return
        if op in ("bset", "bclr"):
            sp, absaddr, off = self.mem(i, 0, "w", 8, True)
            name = op.upper()
            if absaddr is not None:
                self.emit(name + "A", sp, absaddr, i.attrs["bits"])
            else:
                self.emit(name, sp, off, i.attrs["bits"])
            return
        if op == "pcopy":
            self.copies(i.args, i.attrs["dests"])
            return
        self.root_value(i)

    def copies(self, srcs, dests):
        lw = self.lw
        if True:
            pairs = []
            for s, d in zip(srcs, dests):
                if s.kind == "ssa" and s.name not in lw.stacked and s.name not in lw.allocas \
                        and lw.slot.get(s.name) == lw.slot[d] and lw.var_kind(s.name) == lw.var_kind(d):
                    self.stats["copies coalesced"] += 1
                    continue
                pairs.append((s, d))
            for s, d in pairs:
                dt = lw.phidefs[d].ty
                need = None
                if dt.kind == "int" and dt.bits == 8:
                    ds = lw.ext.get(d, "")
                    need = "Z" if ds == "Z" else "S" if ds == "S" else None
                self.value(s, need)
            for s, d in reversed(pairs):
                k = lw.var_kind(d)
                self.emit("STL" + SUFFIX[k], lw.slot[d])
            self.stats["copies"] += len(pairs)

    def root_value(self, i):
        lw = self.lw
        op = i.op
        if op == "br":
            self.emit("BR", i.attrs["labels"][0])
            return
        if op == "condbr":
            T, F = i.attrs["labels"]
            c = i.args[0]
            dests = i.attrs.get("dests")
            if c.kind == "ssa" and c.name in lw.stacked and lw.defs[c.name].op == "icmp" \
                    and kind_of(lw.defs[c.name].attrs["opty"]) == "w":
                d = lw.defs[c.name]
                n = self.cmp_need(d)
                self.value(d.args[0], n)
                # a constant second operand waits until after the copies, so that it can
                # still fuse into the branch (BEQI, BZ, ...)
                defer = bool(dests) and d.args[1].kind in ("int", "null")
                if not defer:
                    self.value(d.args[1], n)
                br = "B" + CMP[d.attrs["pred"]]
                if dests:
                    self.copies(i.args[1:], dests)
                    dests = None
                if defer:
                    self.value(d.args[1], n)
            elif c.kind == "int" and not dests:
                self.emit("BR", T if c.value & 1 else F)
                return
            else:
                self.value(c)
                br = "BNZ"
            if dests:
                self.copies(i.args[1:], dests)
            self.emit(br, T)
            self.emit("BR", F)
            return
        if op == "switch":
            v = i.args[0]
            bits = v.ty.bits
            if kind_of(v.ty) == "l":
                self.value(v)
                cases = tuple((u(cv, 32), lab) for cv, lab in i.attrs["cases"])
                self.emit("SWITCH2", (cases, i.attrs["default"]))
                return
            if kind_of(v.ty) != "w":
                raise LowerError("wide switch")
            s = self.value(v)
            fam = "S" if s and "S" in s and "Z" not in s else "Z"
            if bits == 8 and fam == "Z" and "Z" not in (s or ""):
                self.emit("ZXB")
            cases = []
            for cv, lab in i.attrs["cases"]:
                if bits == 8:
                    c = u(cv, 8) if fam == "Z" else u(sx(cv, 8), 16)
                else:
                    c = u(cv, 16)
                cases.append((c, lab))
            self.emit("SWITCH", (tuple(cases), i.attrs["default"]))
            return
        if op == "ret":
            if i.args:
                v = i.args[0]
                k = kind_of(v.ty)
                need = self.fn.retext if v.ty.kind == "int" and v.ty.bits == 8 else None
                self.value(v, need)
                self.emit({"w": "RETW", "l": "RET2", "q": "RET4"}[k])
            else:
                self.emit("RET")
            return
        if op == "unreachable":
            self.emit("TRAP")
            return
        # a value-producing instruction emitted on its own
        need = None
        if i.dest and i.ty.kind == "int" and i.ty.bits == 8:
            s = lw.ext.get(i.dest, "")
            need = "S" if s == "S" else "Z" if s == "Z" else None
        r = self.inst(i, need)
        if i.dest is None or i.ty.kind == "void":
            return
        k = kind_of(i.ty)
        if i.dest in lw.slot:
            if i.ty.kind == "int" and i.ty.bits == 8:
                want = lw.ext.get(i.dest, "")
                if want and r is not None and not all(c in r for c in want):
                    # the analysis promised more than this instruction gives
                    if "S" in want:
                        self.emit("SXB")
                    else:
                        self.emit("ZXB")
                    self.stats["normalise at def"] += 1
            self.emit("STL" + SUFFIX[k], lw.slot[i.dest])
        else:
            self.emit("DROP" + SUFFIX[k])

    def run(self):
        lw = self.lw
        code = Code(self.fn.name)
        self.code = code
        code.nparam = lw.nparam_cells
        code.ncells = lw.ncells
        code.frame = lw.frame_bytes
        code.vararg = self.fn.vararg
        blocks = self.fn.blocks
        for n, b in enumerate(blocks):
            self.out = []
            nxt = blocks[n + 1].name if n + 1 < len(blocks) else None
            for i in lw.roots[b.name]:
                self.root(i, nxt)
            code.blocks.append([b.name, peephole(self.out)])
        layout(code)
        return code


def peephole(ops):
    out = []
    IMM = {"ADD": "ADDI", "AND": "ANDI", "OR": "ORI", "XOR": "XORI", "MUL": "MULI",
           "SHL": "SHLI", "SHRU": "SHRUI", "SHRS": "SHRSI", "EQ": "EQI", "NE": "NEI",
           "BEQ": "BEQI", "BNE": "BNEI"}
    for ins in ops:
        out.append(ins)
        changed = True
        while changed and len(out) >= 2:
            changed = False
            a, b = out[-2], out[-1]
            if a[0] == "K" and len(b) == 1 and b[0] in IMM:
                c = a[1]
                if b[0] in ("EQ", "NE") and c == 0:
                    out[-2:] = [(b[0] + "Z",)]
                elif b[0] in ("SHL", "SHRU", "SHRS"):
                    out[-2:] = [(IMM[b[0]], c & 15)]
                else:
                    out[-2:] = [(IMM[b[0]], c)]
                changed = True
            elif a[0] == "K" and b[0] in ("BEQ", "BNE"):
                if a[1] == 0:
                    out[-2:] = [("BZ" if b[0] == "BEQ" else "BNZ", b[1])]
                else:
                    out[-2:] = [(IMM[b[0]], a[1], b[1])]
                changed = True
            elif a[0] in ("LD2", "LD2A") and b[0] == "NZ2":
                out[-2:] = [("TST2" + a[0][3:],) + tuple(a[1:])]
                changed = True
            elif a[0] in ("K2", "K4") and a[1] == 0 and b[0] in ("EQ2", "NE2", "EQ4", "NE4"):
                nz = "NZ" + b[0][-1]
                out[-2:] = [(nz,)] if b[0].startswith("NE") else [(nz,), ("EQZ",)]
                changed = True
            elif a[0] == "K" and b[0] == "SUB" and len(b) == 1:
                out[-2:] = [("ADDI", (-a[1]) & 0xFFFF)]
                changed = True
            elif a[0] == "ADDI" and a[1] == 0:
                out.pop(-2)
                changed = True
            elif a[0] == "IDX" and a[1] == 1:
                out[-2] = ("ADD",)
                changed = True
            elif a[0] in ("EQZ", "NEZ") and b[0] in ("BZ", "BNZ"):
                flip = a[0] == "EQZ"
                nb = b[0] if not flip else ("BNZ" if b[0] == "BZ" else "BZ")
                out[-2:] = [(nb, b[1])]
                changed = True
            elif a[0] in ("STL", "STL2") and b[0] == "LD" + a[0][2:] and a[1] == b[1]:
                out[-2:] = [("TEE" + a[0][3:], a[1])]
                changed = True
            elif b[0] == "IDX" and b[1] == 1:
                out[-1] = ("ADD",)
                changed = True
    return out


def layout(code):
    """Drop jumps to the next block; turn 'Bcc T; BR F' into one branch when T or F is next."""
    bl = code.blocks
    for n, (name, ops) in enumerate(bl):
        nxt = bl[n + 1][0] if n + 1 < len(bl) else None
        if len(ops) >= 2 and ops[-1][0] == "BR" and ops[-2][0] in INVERT:
            c = ops[-2]
            T, F = c[-1], ops[-1][1]
            if T == nxt:
                inv = (INVERT[c[0]],) + tuple(c[1:-1]) + (F,)
                ops[-2:] = [inv]
            elif F == nxt:
                ops[-1:] = []
            continue
        if ops and ops[-1][0] == "BR" and ops[-1][1] == nxt:
            ops.pop()
