"""Lower one IR function to abstract bytecode (isa.OPS): the encoder's middle.

The steps, in order (FnLower.run):
  simplify   aliases (freeze, pointer casts), GEPs to base + index*scale + constant
  narrow     a load wider than 16 bits whose uses only look at some of its bits (bitfields,
             the 32-bit property words) becomes a byte or word load of just those bits;
             read-modify-write of constant bits becomes BSET/BCLR
  fold       constant pointer offsets go into the memory instruction's offset field
  edges      phi nodes become parallel copies at the end of each predecessor, on a new block
             when the edge is critical
  ext        which i8 values are known zero- or sign-extended in their cell
  stackify   a value used once, later in its own block, is computed where it is used, on the
             stack, when no memory effect or call lies in between (WebAssembly's RegStackify)
  slots      the other values get frame cells: liveness, interference, copy-biased colouring
             with the busiest values in the lowest cells (the 1-byte forms)
  select     each block becomes a list of abstract instructions; branches name blocks
"""
import collections
import ir
from ir import Val, Inst, ity, PTR, VOID

W8, W16 = ity(8), ity(16)


class LowerError(Exception):
    pass


def kind_of(t):
    if t.kind == "ptr":
        return "w"
    if t.kind == "int":
        if t.bits <= 16:
            return "w"
        if t.bits <= 32:
            return "l"
        if t.bits <= 64:
            return "q"
    raise LowerError("no value kind for %r" % t)


def mask(bits):
    return (1 << bits) - 1


def u(v, bits):
    return v & mask(bits)


def sx(v, bits):
    v &= mask(bits)
    return v - (1 << bits) if v >> (bits - 1) else v


SIDE = {"store", "call", "icall", "bset", "bclr", "vastart", "memcopy"}


class Program:
    """Whole-game facts the lowering needs: far spaces, function signatures."""

    def __init__(self, struct_space, global_space, functions, declares):
        self.struct_space = struct_space    # TBAA/IR struct name -> space
        self.global_space = global_space    # global name -> space (absent: near)
        self.functions = functions          # name -> ir.Function (defined in the game)
        self.declares = declares            # name -> declare line
        self.stats = collections.Counter()


class FnLower:
    def __init__(self, fn, prog):
        self.fn, self.prog, self.mod = fn, prog, fn.module
        self.L = self.mod.layout
        self.stats = prog.stats
        self.tmp = 0

    # ---- helpers ------------------------------------------------------------------------------

    def newname(self):
        self.tmp += 1
        return "%%t%d" % self.tmp

    def all_insts(self):
        for b in self.fn.blocks:
            for i in b.insts:
                yield i

    def compute_defs_uses(self):
        self.defs = {}
        self.uses = collections.defaultdict(list)
        for p, t, ext in self.fn.params:
            self.defs[p] = None
        for b in self.fn.blocks:
            for i in b.insts:
                if i.dest:
                    self.defs[i.dest] = i
                for k, a in enumerate(i.args):
                    if a.kind == "ssa":
                        self.uses[a.name].append((i, k))

    def replace_uses(self, old, new):
        for i, k in self.uses.get(old, []):
            if i.args[k].kind == "ssa" and i.args[k].name == old:
                nv = Val(new.kind, i.args[k].ty if new.kind != "ssa" else new.ty, name=new.name,
                         value=new.value, off=new.off)
                nv.ext = i.args[k].ext
                i.args[k] = nv

    def remove_dead(self):
        changed = True
        while changed:
            changed = False
            self.compute_defs_uses()
            for b in self.fn.blocks:
                keep = []
                for i in b.insts:
                    if i.dest and not self.uses.get(i.dest) and i.op not in SIDE \
                            and not (i.op == "load" and i.attrs.get("volatile")):
                        changed = True
                        continue
                    keep.append(i)
                b.insts = keep

    # ---- simplify ---------------------------------------------------------------------------

    def simplify(self):
        self.compute_defs_uses()
        alias = {}
        for i in self.all_insts():
            if i.op == "phi":
                ins_ = [a for a in i.args if not (a.kind == "ssa" and a.name == i.dest)]
                if ins_ and all(same_val(a, ins_[0]) for a in ins_) and ins_[0].kind in ("ssa", "global", "int", "null"):
                    alias[i.dest] = ins_[0]
                    continue
            if i.op == "freeze" or (i.op in ("ptrtoint", "inttoptr", "bitcast")
                                    and kind_of(i.ty) == "w"
                                    and kind_of(i.attrs["srcty"]) == "w"):
                alias[i.dest] = i.args[0]
        def res(v):
            seen = 0
            while v.kind == "ssa" and v.name in alias:
                v = alias[v.name]
                seen += 1
                if seen > 100:
                    raise LowerError("alias loop")
            return v
        for i in self.all_insts():
            for k, a in enumerate(i.args):
                if a.kind == "ssa" and a.name in alias:
                    r = res(a)
                    nv = Val(r.kind, a.ty, name=r.name, value=r.value, off=r.off)
                    nv.ext = a.ext
                    i.args[k] = nv
        for b in self.fn.blocks:
            b.insts = [i for i in b.insts if i.dest not in alias]
        # GEPs: base + sum(index * scale) + constant
        for i in self.all_insts():
            if i.op == "gep":
                src = i.attrs["srcty"]
                base, idx = i.args[0], i.args[1:]
                coff, dyn = 0, []
                t = src
                for n, v in enumerate(idx):
                    if n == 0:
                        scale = self.L.size(t)
                        nxt = t
                    else:
                        t = ir.resolve_struct(self.mod, t)
                        if t.kind == "struct":
                            if v.kind != "int":
                                raise LowerError("variable struct index")
                            coff += self.L.field_offset(t, v.value)
                            t = t.fields[v.value]
                            continue
                        elif t.kind == "array":
                            scale = self.L.size(t.elem)
                            nxt = t.elem
                        else:
                            raise LowerError("gep into %r" % t)
                    if v.kind == "int":
                        coff += sx(v.value, v.ty.bits) * scale
                    elif v.kind in ("null", "zero", "undef"):
                        pass
                    else:
                        if v.ty.bits == 8:
                            self.stats["gep i8 index"] += 1
                        if v.ty.bits > 16:
                            self.stats["gep wide index"] += 1
                        dyn.append((v, scale))
                    t = nxt
                i.args = [base] + [v for v, s in dyn]
                i.attrs["scales"] = [s for v, s in dyn]
                i.attrs["coff"] = coff
                i.attrs["srcname"] = src.name if src.kind == "struct" else None
                if src.kind == "array":
                    e = src.elem
                    while e.kind == "array":
                        e = e.elem
                    if e.kind == "struct":
                        i.attrs["srcname"] = e.name
            if i.op in ("load", "store"):
                i.attrs.setdefault("off", 0)
        # a gep of a gep with only a constant part folds into one
        self.compute_defs_uses()
        for i in self.all_insts():
            if i.op == "gep" and i.args[0].kind == "ssa":
                d = self.defs.get(i.args[0].name)
                if d is not None and d.op == "gep" and len(d.args) == 1:
                    i.args[0] = d.args[0]
                    i.attrs["coff"] += d.attrs["coff"]
                    i.attrs["srcname"] = i.attrs["srcname"] or d.attrs["srcname"]
            if i.op == "gep" and i.args[0].kind == "global" and len(i.args) == 1:
                pass

    # ---- narrowing --------------------------------------------------------------------------

    def narrow(self):
        self.compute_defs_uses()
        for b in self.fn.blocks:
            for i in list(b.insts):
                if i.op == "load" and i.ty.kind == "int" and i.ty.bits > 16 \
                        and not i.attrs.get("volatile"):
                    if self.narrow_load(b, i):
                        self.stats["narrowed loads"] += 1
                        self.compute_defs_uses()
        self.remove_dead()
        # read-modify-write of constant bits
        self.compute_defs_uses()
        for b in self.fn.blocks:
            for i in list(b.insts):
                if i.op == "store" and i.ty.kind == "int" and i.ty.bits > 8:
                    if self.narrow_rmw(b, i):
                        self.stats["narrowed rmw"] += 1
                        self.compute_defs_uses()
        self.remove_dead()

    def narrow_load(self, blk, L):
        N = L.ty.bits
        info = {L.dest: (0, mask(N), N)}
        work = [L.dest]
        exits, icmps = [], []
        while work:
            v = work.pop()
            s, B, T = info[v]
            for U, k in self.uses.get(v, []):
                a = U.args
                if U.op == "lshr" and k == 0 and a[1].kind == "int" and T > 16:
                    C = a[1].value
                    nv = (s + C, B >> C, T)
                elif U.op == "and" and T > 16 and a[1 - k].kind == "int":
                    nv = (s, B & u(a[1 - k].value, T), T)
                elif U.op == "trunc" and T > 16:
                    M = U.ty.bits
                    nv = (s, B & mask(M), M)
                elif U.op == "icmp" and T > 16 and U.attrs["pred"] in ("eq", "ne") \
                        and a[1 - k].kind in ("int", "null", "zero"):
                    K = u(a[1 - k].value, T) if a[1 - k].kind == "int" else 0
                    if K & ~B:
                        return False
                    icmps.append((U, s, B, K))
                    continue
                elif T <= 16 and v != L.dest:
                    continue
                else:
                    return False
                if U.dest in info and info[U.dest] != nv:
                    return False
                if U.dest not in info:
                    info[U.dest] = nv
                    if nv[2] <= 16:
                        exits.append(U.dest)
                    work.append(U.dest)
        D = 0
        for v in exits:
            s, B, T = info[v]
            D |= B << s
        for U, s, B, K in icmps:
            D |= B << s
        D &= mask(N)
        if D == 0:
            return False
        lo = (D & -D).bit_length() - 1
        hi = D.bit_length() - 1
        o = lo // 8
        if hi < 8 * o + 8:
            W = 8
        elif hi < 8 * o + 16:
            W = 16
        else:
            return False
        # the new load replaces L where it is
        nl = Inst("load", L.dest + "n", ity(W), [L.args[0]], **dict(L.attrs))
        nl.attrs["off"] = L.attrs.get("off", 0) + o
        nl.attrs["narrowed"] = True
        nl.block = blk
        idx = blk.insts.index(L)
        blk.insts[idx] = nl
        base = Val("ssa", ity(W), name=nl.dest)
        if W == 8:
            z = Inst("zext", nl.dest + "z", W16, [base], srcty=W8)
            z.block = blk
            blk.insts.insert(idx + 1, z)
            base = Val("ssa", W16, name=z.dest)
        sh = 8 * o
        for v in exits:
            s, B, T = info[v]
            d = self.defs[v]
            k = s - sh
            Mk = (B << s) >> sh
            seq = []
            cur = base
            if Mk != mask(16) and Mk & mask(W) != mask(W) or (W == 16 and Mk != mask(16)):
                a = Inst("and", self.newname(), W16, [cur, Val("int", W16, value=Mk)])
                seq.append(a)
                cur = Val("ssa", W16, name=a.dest)
            if k > 0:
                a = Inst("lshr", self.newname(), W16, [cur, Val("int", W16, value=k)])
                seq.append(a)
                cur = Val("ssa", W16, name=a.dest)
            elif k < 0:
                a = Inst("shl", self.newname(), W16, [cur, Val("int", W16, value=-k)])
                seq.append(a)
                cur = Val("ssa", W16, name=a.dest)
            if T < 16:
                a = Inst("trunc", self.newname(), ity(T), [cur], srcty=W16)
                seq.append(a)
                cur = Val("ssa", ity(T), name=a.dest)
            if not seq:
                a = Inst("freeze", self.newname(), W16, [cur])
                seq.append(a)
                cur = Val("ssa", W16, name=a.dest)
            db = d.block
            di = db.insts.index(d)
            for n, a in enumerate(seq):
                a.block = db
                db.insts.insert(di + 1 + n, a)
            self.replace_uses(v, cur)
        for U, s, B, K in icmps:
            Mk = (B << s) >> sh
            Kk = (K << s) >> sh
            cur = base
            ub = U.block
            ui = ub.insts.index(U)
            if not (Mk == mask(W) and W == 16) and not (W == 8 and Mk == mask(8)):
                a = Inst("and", self.newname(), W16, [cur, Val("int", W16, value=Mk)])
                a.block = ub
                ub.insts.insert(ui, a)
                cur = Val("ssa", W16, name=a.dest)
            U.args = [cur, Val("int", W16, value=Kk)]
            U.attrs["opty"] = W16
        # freeze placeholders are aliases; resolve them
        self.compute_defs_uses()
        for bb in self.fn.blocks:
            for x in list(bb.insts):
                if x.op == "freeze" and x.dest.startswith("%t"):
                    self.replace_uses(x.dest, x.args[0])
                    bb.insts.remove(x)
        return True

    def narrow_rmw(self, blk, S):
        """store (and/or (load p) K) p, with constant K: BSET/BCLR on the changed byte."""
        v = S.args[0]
        if v.kind != "ssa":
            return False
        d = self.defs.get(v.name)
        if d is None or d.op not in ("and", "or") or d.args[1].kind != "int" \
                or d.args[0].kind != "ssa" or len(self.uses[v.name]) != 1:
            return False
        L = self.defs.get(d.args[0].name)
        if L is None or L.op != "load" or L.block is not blk or d.block is not blk:
            return False
        if not same_ptr(L, S) or L.ty.bits != S.ty.bits:
            return False
        # nothing between the load and the store may write memory
        a, z = blk.insts.index(L), blk.insts.index(S)
        if any(x.op in SIDE for x in blk.insts[a + 1:z]):
            return False
        N = S.ty.bits
        K = u(d.args[1].value, N)
        changed = (mask(N) & ~K) if d.op == "and" else K
        if changed == 0:
            return False
        lo = (changed & -changed).bit_length() - 1
        hi = changed.bit_length() - 1
        o = lo // 8
        if hi >= 8 * o + 8:
            return False
        bits = (changed >> (8 * o)) & 0xFF
        op = "bclr" if d.op == "and" else "bset"
        n = Inst(op, None, VOID, [S.args[1]], off=S.attrs.get("off", 0) + o, bits=bits,
                 tbaa=S.attrs.get("tbaa"))
        n.block = blk
        blk.insts[z] = n
        return True

    # ---- addressing ---------------------------------------------------------------------------

    def fold(self):
        changed = True
        while changed:
            changed = False
            self.compute_defs_uses()
            for i in self.all_insts():
                if i.op in ("load", "store", "bset", "bclr"):
                    pk = 0 if i.op in ("load", "bset", "bclr") else 1
                    p = i.args[pk]
                    if p.kind == "ssa":
                        d = self.defs.get(p.name)
                        if d is not None and d.op == "gep" and len(d.args) == 1:
                            newoff = i.attrs.get("off", 0) + d.attrs["coff"]
                            if 0 <= newoff < 256:
                                i.args[pk] = d.args[0]
                                i.attrs["off"] = newoff
                                i.attrs["srcname"] = i.attrs.get("srcname") or d.attrs["srcname"]
                                changed = True
                    elif p.kind == "global":
                        pass
        self.remove_dead()

    # ---- phi elimination ------------------------------------------------------------------------

    def edges(self):
        fn = self.fn
        newblocks = []
        # a conditional branch carries the copies of one of its edges, made after its
        # condition is computed (both ways go on; the copied-to values are dead the other way)
        hoist = {}
        for P in fn.blocks:
            t = P.insts[-1]
            if t.op != "condbr" or t.attrs["labels"][0] == t.attrs["labels"][1]:
                continue
            best = None
            for k, lab in enumerate(t.attrs["labels"]):
                B = fn.bymap[lab]
                dests = [i.dest for i in B.insts if i.op == "phi"]
                n = len(dests)
                other = t.attrs["labels"][1 - k]
                # the copies happen whichever way the branch goes: none of their destinations
                # may still be needed down the other edge (a loop exit reading the old counter)
                if n and (best is None or n > best[0]) and \
                        not any(self.live_in_avoiding(d, other, B.name, P.name) for d in dests):
                    best = (n, lab)
            if best:
                hoist[P.name] = best[1]
        for b in list(fn.blocks):
            phis = [i for i in b.insts if i.op == "phi"]
            if not phis:
                continue
            for pname in list(dict.fromkeys(b.preds)):
                P = fn.bymap[pname]
                srcs, dests = [], []
                for ph in phis:
                    labs = ph.attrs["labels"]
                    j = labs.index(pname)
                    srcs.append(ph.args[j])
                    dests.append(ph.dest)
                term = P.insts[-1]
                pc = Inst("pcopy", None, VOID, srcs, dests=dests)
                if term.op == "condbr" and hoist.get(pname) == b.name:
                    term.args = [term.args[0]] + srcs
                    term.attrs["dests"] = dests
                elif term.op == "br":
                    pc.block = P
                    P.insts.insert(len(P.insts) - 1, pc)
                else:
                    sname = "%s>%s" % (pname, b.name)
                    S = ir.Block(sname)
                    pc.block = S
                    br = Inst("br", None, VOID, [], labels=[b.name])
                    br.block = S
                    S.insts = [pc, br]
                    S.preds, S.succs = [pname], [b.name]
                    if term.op == "condbr":
                        term.attrs["labels"] = [sname if l == b.name else l
                                                for l in term.attrs["labels"]]
                    elif term.op == "switch":
                        if term.attrs["default"] == b.name:
                            term.attrs["default"] = sname
                        term.attrs["cases"] = [(v, sname if l == b.name else l)
                                               for v, l in term.attrs["cases"]]
                    P.succs = [sname if s == b.name else s for s in P.succs]
                    b.preds = [sname if p == pname else p for p in b.preds]
                    fn.bymap[sname] = S
                    newblocks.append((P, S))
            b.insts = [i for i in b.insts if i.op != "phi"]
            for ph in phis:
                self.phidefs[ph.dest] = ph
        # a split block goes right after its predecessor
        order = []
        after = collections.defaultdict(list)
        for P, S in newblocks:
            after[P.name].append(S)
        for b in fn.blocks:
            order.append(b)
            order.extend(after[b.name])
        fn.blocks = order

    def live_in_avoiding(self, d, start, defblock, pred):
        """Is SSA value d (defined at defblock's entry) used on the edge pred -> start, or on
        some path from start that does not pass through defblock?  A phi's use counts at the
        end of its predecessor."""
        fn = self.fn
        use_blocks = set()
        for u_, k in self.uses.get(d, []):
            if u_.op == "phi":
                if u_.block.name == start and u_.attrs["labels"][k] == pred:
                    return True
                use_blocks.add(u_.attrs["labels"][k])
            else:
                use_blocks.add(u_.block.name)
        seen, work = set(), [start]
        while work:
            b = work.pop()
            if b in seen or b == defblock:
                continue
            seen.add(b)
            if b in use_blocks:
                return True
            work.extend(fn.bymap[b].succs)
        return False

    # ---- extension states of i8 values --------------------------------------------------------

    def use_need(self, user, k):
        """What a use needs of an i8 operand: 'S', 'Z' or None."""
        op = user.op
        if op == "sext":
            return "S"
        if op == "zext":
            return "Z"
        if op == "icmp":
            p = user.attrs["pred"]
            return "S" if p[0] == "s" else "Z" if p[0] == "u" else None
        if op in ("ashr", "sdiv", "srem"):
            return "S" if k == 0 or op != "ashr" else "Z"
        if op in ("lshr", "udiv", "urem"):
            return "Z"
        if op in ("call", "icall"):
            return user.args[k].ext
        if op == "ret":
            return self.fn.retext
        if op == "gep" and k > 0:
            return "S"
        return None

    def ext_analysis(self):
        """For each i8 value: 'Z' zero-extended, 'S' sign-extended, 'ZS' both (0..127), ''."""
        # an i8 load whose uses want it sign-extended is loaded that way (LDSB)
        self.sload = set()
        for i in self.all_insts():
            if i.op == "load" and i.ty.kind == "int" and i.ty.bits == 8:
                needs = {self.use_need(u_, k) for u_, k in self.uses.get(i.dest, [])}
                if "S" in needs and "Z" not in needs:
                    self.sload.add(i.dest)
        st = {}
        for p, t, ext in self.fn.params:
            if t.kind == "int" and t.bits == 8:
                st[p] = ext or ""
            elif t.kind == "int" and t.bits == 1:
                st[p] = "Z"
        def meet(a, b):
            if a is None:
                return b
            if b is None:
                return a
            return "".join(c for c in "ZS" if c in a and c in b)
        def cst(v):
            c = u(v.value, 8) if v.kind == "int" else 0
            return "ZS" if c < 128 else None      # None: either, chosen at the use
        def state(v):
            if v.kind == "ssa":
                return st.get(v.name, "")
            if v.kind in ("int", "null", "zero"):
                return cst(v)
            return None
        for it in range(6):
            changed = False
            for i in self.all_insts():
                outs = []
                cp = copy_parts(i)
                if cp:
                    for s, d in zip(*cp):
                        if self.phidefs[d].ty.kind == "int" and self.phidefs[d].ty.bits == 8:
                            outs.append((d, state(s), True))
                elif i.dest and i.ty.kind == "int" and i.ty.bits in (1, 8):
                    outs.append((i.dest, self.natural(i, state), False))
                for d, s, is_phi in outs:
                    if is_phi:
                        old = st.get(d, "#")
                        new = s if old == "#" else meet(old, s)
                        if old != "#" and new is not None and old is not None and len(new) < len(old):
                            pass
                    else:
                        new = s
                    if new is None:
                        new = "S" if is_phi else new
                    if new is None:
                        new = ""
                    if st.get(d) != new:
                        if is_phi and d in st and it > 0:
                            new = meet(st[d], new) or ""
                        st[d] = new
                        changed = True
            if not changed:
                break
        # a phi's state is the meet of all its inputs: recompute exactly
        ph_inputs = collections.defaultdict(list)
        for i in self.all_insts():
            cp = copy_parts(i)
            if cp:
                for s, d in zip(*cp):
                    ph_inputs[d].append(s)
        for it in range(10):
            changed = False
            for d, srcs in ph_inputs.items():
                t = self.phidefs[d].ty
                if not (t.kind == "int" and t.bits in (1, 8)):
                    continue
                m = None
                any_set = False
                for s in srcs:
                    ss = state(s)
                    if ss is None:
                        # a constant of 128 or more cannot be both: copies() materialise it
                        # sign-extended, so the phi is at best S (Codex review 2026-12-26)
                        ss = "S"
                    m = ss if not any_set else meet(m, ss)
                    any_set = True
                if not any_set:
                    m = "S"
                if t.bits == 1:
                    m = "Z"
                if st.get(d) != m:
                    st[d] = m
                    changed = True
            for i in self.all_insts():
                if i.dest and i.ty.kind == "int" and i.ty.bits in (1, 8) and i.op != "pcopy":
                    n = self.natural(i, state)
                    if n is None:
                        n = ""
                    if st.get(i.dest) != n:
                        st[i.dest] = n
                        changed = True
            if not changed:
                break
        self.ext = st

    def natural(self, i, state):
        op, a = i.op, i.args
        if i.ty.bits == 1:
            return "Z"
        if op == "load":
            return "S" if i.dest in self.sload else "Z"
        if op in ("call", "icall"):
            return i.attrs.get("retext") or ""
        if op == "trunc":
            return ""
        if op in ("zext",):
            return "Z"
        if op == "sext":
            return "S"
        if op in ("lshr", "udiv", "urem"):
            return "Z"
        if op in ("ashr", "sdiv", "srem"):
            return "S"
        def m2(x, y):
            if x is None:
                return y if y is not None else "S"
            if y is None:
                return x
            return "".join(c for c in "ZS" if c in x and c in y)
        if op == "and":
            for k in (0, 1):
                if a[k].kind == "int":
                    c = u(a[k].value, 8)
                    return "ZS" if c < 128 else (state(a[1 - k]) or "")
            x, y = state(a[0]) or "", state(a[1]) or ""
            r = ""
            if "Z" in x or "Z" in y:
                r += "Z"
            if "S" in x and "S" in y:
                r += "S"
            return r
        if op in ("or", "xor"):
            for k in (0, 1):
                if a[k].kind == "int":
                    c = u(a[k].value, 8)
                    x = state(a[1 - k]) or ""
                    if c < 128:
                        return x
                    if op == "or":
                        return "S"
                    return "S" if "S" in x else ""
            return m2(state(a[0]) or "", state(a[1]) or "")
        if op == "select":
            return m2(state(a[1]), state(a[2])) or ""
        if op in ("smin", "smax"):
            return "S"
        if op in ("umin", "umax"):
            return "Z"
        return ""

    # ---- stackify -----------------------------------------------------------------------------

    def operand_order(self, i):
        """The operands in the order their code runs (stack order)."""
        if i.op == "store":
            return [1, 0]
        if i.op in ("call",):
            return list(range(len(i.args)))
        if i.op == "icall":
            return list(range(1, len(i.args))) + [0]
        return list(range(len(i.args)))

    def effects(self, i):
        """'r' reads memory, 'w' writes, 'x' call (both, and ordered)."""
        if i.op in ("call", "icall", "memcopy"):
            if i.op == "call" and i.attrs["callee"].startswith("llvm.") and \
                    i.attrs["callee"].split(".")[1] in ("smin", "smax", "umin", "umax", "abs",
                                                         "fshl", "fshr", "usub", "uadd"):
                return ""
            return "x"
        if i.op == "load":
            return "x" if i.attrs.get("volatile") else "r"
        if i.op in ("store", "bset", "bclr", "vastart"):
            return "w"
        if i.op in ("sdiv", "udiv", "srem", "urem"):
            return ""
        return ""

    def conflicts(self, d, x):
        ed, ex = self.effects(d), self.effects(x)
        if not ed or not ex:
            return False
        if ed == "r" and ex == "r":
            return False
        return True

    def stackify(self):
        self.compute_defs_uses()
        self.stacked = set()
        for b in self.fn.blocks:
            order = b.insts
            pos = len(order) - 1
            while pos >= 0:
                user = order[pos]
                start = self.treeify(order, user, pos, b)
                pos = start - 1
            b.insts = order

    def single_use(self, name):
        us = self.uses.get(name, [])
        return len(us) == 1

    def treeify(self, order, user, upos, blk):
        """Pull user's operands' definitions in just before it; return the tree's first index."""
        ins = upos
        ops = self.operand_order(user)
        for k in reversed(ops):
            a = user.args[k]
            if a.kind != "ssa":
                continue
            d = self.defs.get(a.name)
            if d is None or d.block is not blk or d.op in ("phi", "alloca"):
                continue
            if not self.single_use(a.name) or a.name in self.stacked:
                continue
            if user.op == "pcopy":
                pass
            try:
                dpos = order.index(d, 0, ins)
            except ValueError:
                continue
            if any(self.conflicts(d, x) for x in order[dpos + 1:ins]):
                continue
            order.pop(dpos)
            ins -= 1
            order.insert(ins, d)
            self.stacked.add(a.name)
            ins = self.treeify(order, d, ins, blk)
        return ins

    # ---- slots --------------------------------------------------------------------------------

    def var_kind(self, name):
        if name in self.phidefs:
            return kind_of(self.phidefs[name].ty)
        for p, t, ext in self.fn.params:
            if p == name:
                return kind_of(t)
        return kind_of(self.defs[name].ty)

    def slot_vars(self, i):
        """(uses, defs) of slot variables at instruction i, in emission semantics."""
        uses, defs = [], []
        def walk(v):
            if v.kind != "ssa":
                return
            if v.name in self.stacked:
                walk_inst(self.defs[v.name])
            elif v.name in self.allocas:
                return
            else:
                uses.append(v.name)
        def walk_inst(x):
            for k in self.operand_order(x):
                walk(x.args[k])
        walk_inst(i)
        cp = copy_parts(i)
        if cp:
            defs = list(cp[1])
        elif i.dest and i.dest not in self.stacked and i.op != "alloca":
            defs = [i.dest]
        return uses, defs

    def slots(self):
        fn = self.fn
        self.compute_defs_uses()
        self.allocas = {}
        frame = 0
        for i in self.all_insts():
            if i.op == "alloca":
                sz = self.L.size(i.attrs["allocty"]) * i.attrs["count"]
                al = max(1, self.L.align(i.attrs["allocty"]))
                frame = (frame + al - 1) // al * al
                self.allocas[i.dest] = frame
                frame += sz
        self.frame_bytes = frame
        # the roots: instructions emitted on their own (not stacked, not allocas)
        roots = {}
        for b in fn.blocks:
            roots[b.name] = [i for i in b.insts if i.dest not in self.stacked and i.op != "alloca"]
        self.roots = roots
        # liveness
        ue, kill = {}, {}
        for b in fn.blocks:
            u_, k_ = [], set()
            for i in roots[b.name]:
                us, ds = self.slot_vars(i)
                for x in us:
                    if x not in k_:
                        u_.append(x)
                k_.update(ds)
            ue[b.name], kill[b.name] = set(u_), k_
        live_in = {b.name: set() for b in fn.blocks}
        live_out = {b.name: set() for b in fn.blocks}
        changed = True
        while changed:
            changed = False
            for b in reversed(fn.blocks):
                lo = set()
                for s in b.succs:
                    lo |= live_in[s]
                li = ue[b.name] | (lo - kill[b.name])
                if lo != live_out[b.name] or li != live_in[b.name]:
                    live_out[b.name], live_in[b.name] = lo, li
                    changed = True
        # interference
        params = [p for p, t, e in fn.params]
        allv = set(params)
        weight = collections.Counter()
        inter = collections.defaultdict(set)
        copies = collections.defaultdict(set)
        entry = fn.blocks[0].name
        for b in fn.blocks:
            live = set(live_out[b.name])
            for i in reversed(roots[b.name]):
                us, ds = self.slot_vars(i)
                for d in ds:
                    allv.add(d)
                    weight[d] += 1
                cp = copy_parts(i)
                if cp:
                    src_of = {}
                    for s, d in zip(*cp):
                        if s.kind == "ssa" and s.name not in self.stacked:
                            src_of[d] = s.name
                            copies[d].add(s.name)
                            copies[s.name].add(d)
                    for d in ds:
                        for x in live:
                            if x != d and x != src_of.get(d):
                                inter[d].add(x)
                                inter[x].add(d)
                    for d1 in ds:
                        for d2 in ds:
                            if d1 != d2:
                                inter[d1].add(d2)
                else:
                    for d in ds:
                        for x in live:
                            if x != d:
                                inter[d].add(x)
                                inter[x].add(d)
                live -= set(ds)
                for x in us:
                    live.add(x)
                    allv.add(x)
                    weight[x] += 1
            if b.name == entry:
                # the parameters are all defined on entry
                for p in params:
                    for x in live | set(params):
                        if x != p:
                            inter[p].add(x)
                            inter[x].add(p)
        for p in params:
            weight[p] += 0
        # colouring: parameters first, in their cells; then by weight
        slot = {}
        cell = 0
        for p in params:
            slot[p] = cell
            cell += self.kcells(self.var_kind(p))
        self.nparam_cells = cell
        rest = sorted((v for v in allv if v not in slot), key=lambda v: (-weight[v], v))
        for v in rest:
            n = self.kcells(self.var_kind(v))
            busy = set()
            for x in inter[v]:
                if x in slot:
                    busy.update(range(slot[x], slot[x] + self.kcells(self.var_kind(x))))
            pref = [slot[c] for c in sorted(copies[v]) if c in slot
                    and self.kcells(self.var_kind(c)) == n]
            # a copy partner need not interfere, but only because it may share the slot
            # exactly; a partial overlap of two-cell values would clobber one with the other
            partners = [(slot[p], self.kcells(self.var_kind(p))) for p in sorted(copies[v]) if p in slot]
            def ok(c):
                if busy & set(range(c, c + n)):
                    return False
                for ps, pn in partners:
                    if (ps, pn) != (c, n) and ps < c + n and c < ps + pn:
                        return False
                return True
            choice = None
            for c in pref:
                if ok(c):
                    choice = c
                    break
            if choice is None:
                c = 0
                while not ok(c):
                    c += 1
                choice = c
            slot[v] = choice
        self.slot = slot
        self.ncells = max([slot[v] + self.kcells(self.var_kind(v)) for v in slot] + [0])
        self.weight = weight

    @staticmethod
    def kcells(k):
        return {"w": 1, "l": 2, "q": 4}[k]

    # ---- selection ----------------------------------------------------------------------------

    def space_of(self, i, pk):
        """The far space of a memory access (0 near)."""
        p = i.args[pk]
        if p.kind == "global":
            return self.prog.global_space.get(p.name, 0), "global"
        sn = i.attrs.get("srcname")
        if sn and sn.startswith("struct."):
            sn = sn[7:]
        if sn and sn in self.prog.struct_space:
            return self.prog.struct_space[sn], "gep"
        self.mixed_ptr = self.guessed_ptr = False
        prov = self.provenance(p, set())
        if self.mixed_ptr:
            self.prog.stats["space mixed (phi of two spaces)"] += 1
        if prov is not None:
            if self.guessed_ptr:
                self.prog.stats["space prov, partly unknown"] += 1
            return prov, "prov"
        tb = ir.tbaa_base(self.mod, i.attrs.get("tbaa"))
        if tb:
            base, acc, off = tb
            if base in self.prog.struct_space:
                return self.prog.struct_space[base], "tbaa"
            if base == "omnipotent char" or acc == "omnipotent char" and base == acc:
                return 6, "char"
        if sn:
            return 0, "near struct"
        return 0, "unknown"

    def provenance(self, v, seen):
        if v.kind == "global":
            return self.prog.global_space.get(v.name, 0)
        if v.kind != "ssa" or v.name in seen:
            return None
        seen.add(v.name)
        if v.name in self.allocas:
            return 0
        d = self.defs.get(v.name) or self.phidefs.get(v.name)
        if d is None:
            return None
        if d.op == "gep":
            sn = d.attrs.get("srcname")
            if sn and sn.startswith("struct."):
                sn = sn[7:]
            if sn and sn in self.prog.struct_space:
                return self.prog.struct_space[sn]
            return self.provenance(d.args[0], seen)
        if d.op == "phi":
            ps = [self.provenance(x, seen) for x in d.args if x.kind not in ("null", "undef")]
            known = [x for x in ps if x is not None]
            if len(set(known)) > 1:
                # one load, two spaces: a static space cannot serve it (Codex review)
                self.mixed_ptr = True
            if known and all(x == known[0] for x in known):
                if len(known) < len(ps):
                    self.guessed_ptr = True
                return known[0]
            return None
        if d.op == "select":
            ps = [self.provenance(x, seen) for x in d.args[1:] if x.kind not in ("null", "undef")]
            ps = [x for x in ps if x is not None]
            if ps and all(x == ps[0] for x in ps):
                return ps[0]
        return None

    def run(self):
        self.phidefs = {}
        self.simplify()
        self.narrow()
        self.fold()
        self.compute_defs_uses()
        self.edges()
        self.compute_defs_uses()
        self.ext_analysis()
        self.stackify()
        self.slots()
        import select_ as sel
        return sel.Selector(self).run()


def same_val(a, b):
    if a.kind != b.kind:
        return False
    if a.kind == "ssa":
        return a.name == b.name
    if a.kind == "global":
        return a.name == b.name and a.off == b.off
    if a.kind == "int":
        return a.value == b.value
    return a.kind in ("null",)


def copy_parts(i):
    """(sources, destinations) of the parallel copies an instruction makes, or None."""
    if i.op == "pcopy":
        return i.args, i.attrs["dests"]
    d = i.attrs.get("dests") if i.op == "condbr" else None
    if d:
        return i.args[1:], d
    return None


def same_ptr(a, b):
    pa = a.args[0] if a.op == "load" else a.args[1]
    pb = b.args[0] if b.op == "load" else b.args[1]
    if pa.kind != pb.kind:
        return False
    if pa.kind == "ssa":
        return pa.name == pb.name and a.attrs.get("off", 0) == b.attrs.get("off", 0)
    if pa.kind == "global":
        return pa.name == pb.name and pa.off == pb.off and \
            a.attrs.get("off", 0) == b.attrs.get("off", 0)
    return False
