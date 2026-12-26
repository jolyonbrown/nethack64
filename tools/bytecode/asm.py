"""The opcode map, the assembler and the decoder.

A form is one way to encode an abstract op: an opcode (one byte, or the escape byte $FF and
a second byte) and, per operand, either a fixed value or an encoding:
  u8 s8 nb u16   one byte unsigned / signed, one byte for $FF00-$FFFF, two bytes
  r8 r16         branch displacement from the end of the instruction
  f8 f16         function directory index
  a16            address: an index into the program's address list (a relocation; 2 bytes)
The map is built from the whole game's counts (build_map): every op gets a general form;
then forms are chosen greedily, by bytes saved, for the 255 one-byte opcodes; the rest go to
the escape page.  Decoding needs nothing but the map.

Switch tables are fixed-format (see enc_switch).  Function headers are two bytes: local
cells, frame memory in 2-byte units (255 = a 16-bit count follows).
"""
import collections, heapq, json
from isa import OPS, BRANCHES

ESC = 0xFF
ENC_LEN = {"u8": 1, "s8": 1, "nb": 1, "u16": 2, "r8": 1, "r16": 2, "f8": 1, "f16": 2, "a16": 2,
           "g8": 1}
GTABLE = 256            # addresses reached through the one-byte table (2 bytes an entry)
# wide constants: <bytes stored><width><z|s extension>, e.g. "1.32s" a sign-extended byte
for _w in (32, 64):
    for _n in (1, 2, 4, 8):
        if _n * 8 <= _w:
            for _x in "zs":
                ENC_LEN["%d.%d%s" % (_n, _w, _x)] = _n


def wide_parts(enc):
    n, rest = enc.split(".")
    return int(n), int(rest[:-1]), rest[-1]


def fits(enc, v):
    if "." in enc:
        n, w, x = wide_parts(enc)
        v &= (1 << w) - 1
        if x == "z":
            return v < (1 << (8 * n))
        sv = v - (1 << w) if v >> (w - 1) else v
        return -(1 << (8 * n - 1)) <= sv < (1 << (8 * n - 1))
    if enc == "u8":
        return 0 <= v <= 255
    if enc == "s8":
        v16 = v & 0xFFFF
        return v16 < 0x80 or v16 >= 0xFF80
    if enc == "nb":
        return 0xFF00 <= (v & 0xFFFF) <= 0xFFFF
    if enc == "u16":
        return 0 <= v <= 0xFFFF
    if enc == "r8":
        return -128 <= v <= 127
    if enc == "r16":
        return -32768 <= v <= 32767
    if enc == "f8":
        return 0 <= v <= 255
    if enc == "f16":
        return 0 <= v <= 0xFFFF
    if enc == "a16":
        return True
    if enc == "g8":
        return 0 <= v < GTABLE
    raise ValueError(enc)


def put(enc, v):
    if enc == "g8":
        return bytes([v])
    if "." in enc:
        n, w, x = wide_parts(enc)
        return bytes((v >> (8 * k)) & 255 for k in range(n))
    if enc in ("u8", "f8"):
        return bytes([v])
    if enc == "s8":
        return bytes([v & 0xFF])
    if enc == "nb":
        return bytes([v & 0xFF])
    if enc in ("u16", "f16", "a16"):
        return bytes([v & 0xFF, (v >> 8) & 0xFF])
    if enc == "r8":
        return bytes([v & 0xFF])
    if enc == "r16":
        return bytes([v & 0xFF, (v >> 8) & 0xFF])
    raise ValueError(enc)


def get(enc, b, p):
    if enc == "g8":
        return b[p], p + 1
    if "." in enc:
        n, w, x = wide_parts(enc)
        v = 0
        for k in range(n):
            v |= b[p + k] << (8 * k)
        if x == "s" and v >> (8 * n - 1):
            v -= 1 << (8 * n)
        return v & ((1 << w) - 1), p + n
    if enc in ("u8", "f8"):
        return b[p], p + 1
    if enc == "s8":
        v = b[p]
        return (v - 256 if v >= 128 else v) & 0xFFFF, p + 1
    if enc == "nb":
        return 0xFF00 | b[p], p + 1
    if enc in ("u16", "f16", "a16"):
        return b[p] | b[p + 1] << 8, p + 2
    if enc == "r8":
        v = b[p]
        return (v - 256 if v >= 128 else v), p + 1
    if enc == "r16":
        v = b[p] | b[p + 1] << 8
        return (v - 65536 if v >= 32768 else v), p + 2
    raise ValueError(enc)


# the encodings each operand kind may take
KIND_ENCS = {
    "imm": ("u8", "s8", "nb", "u16"),
    "imm32": ("1.32z", "1.32s", "2.32z", "2.32s", "4.32z"),
    "imm64": ("1.64z", "1.64s", "2.64z", "2.64s", "4.64z", "4.64s", "8.64z"),
    "slot": ("u8",),
    "off": ("u8", "u16"),
    "sp": ("u8",),
    "addr": ("g8", "a16"),
    "fn": ("f8", "f16"),
    "lab": ("r8", "r16"),
    "n": ("u8",),
    "tab": (),
}
WIDEST = {"imm32": "4.32z", "imm64": "8.64z", "imm": "u16", "slot": "u8", "off": "u16", "sp": "u8", "addr": "a16", "fn": "f16",
          "lab": "r16", "n": "u8", "tab": None}


class Form:
    __slots__ = ("op", "fixed", "encs", "code", "length")

    def __init__(self, op, fixed, encs):
        self.op, self.fixed, self.encs = op, tuple(fixed), tuple(encs)
        self.code = None
        self.length = 0

    def key(self):
        return (self.op, self.fixed, self.encs)

    def oplen(self):
        return sum(ENC_LEN[e] for e in self.encs if e)

    def matches(self, operands):
        for f, e, v in zip(self.fixed, self.encs, operands):
            if f is not None:
                if v != f:
                    return False
            elif e and not fits(e, v):
                return False
        return True

    def to_json(self):
        return [self.op, list(self.fixed), list(self.encs), self.code]


def general_form(op):
    kinds = OPS[op][0]
    return Form(op, [None] * len(kinds), [WIDEST[k] for k in kinds])


def operand_values(ins, ctx, disp=None):
    """The numeric operands of an abstract instruction (branches: a displacement estimate)."""
    op = ins[0]
    kinds = OPS[op][0]
    out = []
    for k, v in zip(kinds, ins[1:]):
        if k == "fn":
            out.append(ctx.fnindex[v])
        elif k == "addr":
            out.append(ctx.addr_id(v))
        elif k == "lab":
            out.append(disp if disp is not None else 0)
        elif k == "tab":
            out.append(None)
        else:
            out.append(v)
    return out


class Ctx:
    """Program-wide numbering: functions (by call count) and addresses."""

    def __init__(self, codes, natives):
        cnt = collections.Counter()
        for c in codes:
            for _, ops in c.blocks:
                for ins in ops:
                    if ins[0] in ("CALL", "CALLV"):
                        cnt[ins[1]] += 1
        names = set(cnt) | {c.name for c in codes} | set(natives)
        order = sorted(names, key=lambda n: (-cnt[n], n))
        self.fnindex = {n: i for i, n in enumerate(order)}
        self.fnnames = order
        self.callcount = cnt
        # addresses numbered by use: the first GTABLE are the table
        acnt = collections.Counter()
        for c in codes:
            for _, ops in c.blocks:
                for ins in ops:
                    for k, v in zip(OPS[ins[0]][0], ins[1:]):
                        if k == "addr":
                            acnt[v] += 1
        self.addrlist = sorted(acnt, key=lambda a: (-acnt[a], a))
        self.addrs = {a: i for i, a in enumerate(self.addrlist)}
        self.addrcount = acnt

    def addr_id(self, a):
        i = self.addrs.get(a)
        if i is None:
            i = self.addrs[a] = len(self.addrlist)
            self.addrlist.append(a)
        return i


def candidate_forms(op, vals):
    """Forms that could encode an instruction with these operand values."""
    kinds = OPS[op][0]
    out = []
    # each operand: fixed to its value, or one of its encodings that fits
    choices = []
    for k, v in zip(kinds, vals):
        ch = []
        if k in ("imm", "imm32", "imm64", "slot", "off", "sp", "fn", "n", "addr"):
            ch.append(("fix", v))
        for e in KIND_ENCS[k]:
            if k == "lab" or (e == "a16") or fits(e, v):
                ch.append(("enc", e))
        if k == "tab":
            ch.append(("enc", None))
        choices.append(ch)
    def rec(n, fixed, encs):
        if n == len(kinds):
            out.append((tuple(fixed), tuple(encs)))
            return
        for t, x in choices[n]:
            if t == "fix":
                rec(n + 1, fixed + [x], encs + [None])
            else:
                rec(n + 1, fixed + [None], encs + [x])
    rec(0, [], [])
    return out


class Super:
    """Two forms in one opcode: their operands follow in order.  A branch in either part counts
    its displacement from the end of the whole instruction."""
    __slots__ = ("parts", "code", "length", "op")

    def __init__(self, a, b):
        self.parts = (a, b)
        self.op = a.op + "+" + b.op
        self.code = None
        self.length = 0

    def key(self):
        return ("+",) + self.parts[0].key() + self.parts[1].key()

    def oplen(self):
        return self.parts[0].oplen() + self.parts[1].oplen()

    def to_json(self):
        return ["+", self.parts[0].to_json()[:3], self.parts[1].to_json()[:3], self.code]


def min_pattern(op, vals):
    """Two patterns for one instruction: every operand fixed, or each in its smallest encoding."""
    kinds = OPS[op][0]
    if any(k == "tab" for k in kinds):
        return []
    fixed_all = []
    if all(k in ("imm", "imm32", "imm64", "slot", "off", "sp", "fn", "n", "addr") for k in kinds):
        fixed_all = [(tuple(vals), tuple([None] * len(kinds)))]
    encs = []
    for k, v in zip(kinds, vals):
        for e in KIND_ENCS[k]:
            if k == "lab" or fits(e, v):
                encs.append(e)
                break
        else:
            return fixed_all
    return fixed_all + [(tuple([None] * len(kinds)), tuple(encs))]


def instruction_keys(codes, ctx, disps):
    """Per function: [(instruction key or None for a label)], with branch displacements."""
    out = {}
    for c in codes:
        nins = sum(len(o) for _, o in c.blocks)
        dd = disps.get(c.name, {}) if disps else None
        n = 0
        seq = []
        for _, ops in c.blocks:
            seq.append(None)
            n += 1
            for ins in ops:
                op = ins[0]
                if op in BRANCHES:
                    if dd is not None:
                        vals = operand_values(ins, ctx, disp=dd.get(n, 0))
                    else:
                        vals = operand_values(ins, ctx, disp=0 if nins < 60 else 1000)
                else:
                    vals = operand_values(ins, ctx)
                seq.append((op, tuple(vals)))
                n += 1
        out[c.name] = seq
    return out


PAIR_FIRST_EXCLUDE = {"BR", "SWITCH", "SWITCH2", "RET", "RETW", "RET2", "RET4", "TRAP"}


def build_map(codes, ctx, primary=255, disps=None, nsuper=0):
    """Choose the one-byte forms by bytes saved over the whole game: primary - nsuper single
    forms, then nsuper two-instruction forms.  disps: each branch's displacement in an earlier
    assembly (code name -> {instruction index: displacement})."""
    seqs = instruction_keys(codes, ctx, disps)
    occ = collections.Counter()
    pairs = collections.Counter()
    for seq in seqs.values():
        for k in seq:
            if k is not None:
                occ[k] += 1
        for x, y in zip(seq, seq[1:]):
            if x is not None and y is not None and x[0] not in PAIR_FIRST_EXCLUDE \
                    and y[0] not in ("SWITCH", "SWITCH2"):
                pairs[(x, y)] += 1
    forms = {}
    for op in sorted(OPS):
        f = general_form(op)
        forms[f.key()] = f
    def cost(key, f, page):
        op, vals = key
        if not f.matches(vals):
            return None
        return (1 if page == 0 else 2) + f.oplen()
    cur = {}
    for key in occ:
        g = forms[general_form(key[0]).key()]
        c = cost(key, g, 1) if g.matches(key[1]) else None
        cur[key] = 99 if c is None else c
    cand = collections.defaultdict(list)
    for key in occ:
        op, vals = key
        for fixed, encs in candidate_forms(op, vals):
            cand[(op, fixed, encs)].append(key)
    def gain(ck):
        op, fixed, encs = ck
        f = Form(op, fixed, encs)
        g = 0
        for key in cand[ck]:
            c = cost(key, f, 0)
            if c is not None and c < cur[key]:
                g += occ[key] * (cur[key] - c)
        return g
    ckeys = sorted(cand, key=repr)
    heap = [(-gain(ck), n) for n, ck in enumerate(ckeys)]
    heapq.heapify(heap)
    chosen = []
    nsingle = primary - nsuper
    while heap and len(chosen) < nsingle:
        g, n = heapq.heappop(heap)
        ck = ckeys[n]
        ng = gain(ck)
        if ng <= 0:
            continue
        if heap and -heap[0][0] > ng:
            heapq.heappush(heap, (-ng, n))
            continue
        f = Form(*ck)
        chosen.append(f)
        for key in cand[ck]:
            c = cost(key, f, 0)
            if c is not None and c < cur[key]:
                cur[key] = c
    # two-instruction forms, by bytes saved over the single forms just chosen; a pair
    # already served is not counted twice
    supers = []
    if nsuper:
        scand = collections.defaultdict(int)
        for (x, y), cnt in pairs.items():
            base = cur[x] + cur[y]
            for fa, ea in min_pattern(*x):
                for fb, eb in min_pattern(*y):
                    a, b = Form(x[0], fa, ea), Form(y[0], fb, eb)
                    c = 1 + a.oplen() + b.oplen()
                    if c < base:
                        scand[(a.key(), b.key())] += cnt * (base - c)
        used = set()
        for (ka, kb), g in sorted(scand.items(), key=lambda kv: (-kv[1], repr(kv[0]))):
            if len(supers) >= nsuper:
                break
            # one fixed-operand pattern per op pair at most twice, to spread the opcodes
            sig = (ka[0], kb[0])
            if sum(1 for s_ in supers if (s_.parts[0].op, s_.parts[1].op) == sig) >= 6:
                continue
            supers.append(Super(Form(*ka), Form(*kb)))
    pmap = []
    for n, f in enumerate(chosen + supers):
        f.code = (n,)
        pmap.append(f)
    taken = {f.key() for f in chosen}
    n = 0
    for op in sorted(OPS):
        g = general_form(op)
        if g.key() in taken:
            continue
        extra = []
        kinds = OPS[op][0]
        if "lab" in kinds:
            e = list(g.encs)
            e[kinds.index("lab")] = "r8"
            extra.append(Form(op, g.fixed, e))
        for h in [g] + extra:
            if h.key() in taken:
                continue
            h.code = (ESC, n)
            n += 1
            pmap.append(h)
    if n > 256:
        raise ValueError("escape page overflow: %d" % n)
    return OpMap(pmap)


class OpMap:
    def __init__(self, forms):
        self.forms = forms
        self.byop = collections.defaultdict(list)
        self.bypair = collections.defaultdict(list)
        self.bycode = {}
        for f in forms:
            f.length = len(f.code) + f.oplen()
            self.bycode[f.code] = f
            if isinstance(f, Super):
                self.bypair[(f.parts[0].op, f.parts[1].op)].append(f)
            else:
                self.byop[f.op].append(f)
        for op in self.byop:
            self.byop[op].sort(key=lambda f: f.length)
        for k in self.bypair:
            self.bypair[k].sort(key=lambda f: f.length)

    def pick(self, op, vals):
        for f in self.byop[op]:
            if f.matches(vals):
                return f
        raise ValueError("no form for %s %r" % (op, vals))

    def pick_pair(self, opa, va, opb, vb):
        for f in self.bypair.get((opa, opb), ()):
            if f.parts[0].matches(va) and f.parts[1].matches(vb):
                return f
        return None

    def to_json(self):
        return [f.to_json() for f in self.forms]

    @classmethod
    def from_json(cls, data):
        """The map as to_json wrote it (a fixed operand of None is an encoded one)."""
        forms = []
        for x in data:
            if x[0] == "+":
                a = Form(x[1][0], [tuple(v) if isinstance(v, list) else v for v in x[1][1]], x[1][2])
                b = Form(x[2][0], [tuple(v) if isinstance(v, list) else v for v in x[2][1]], x[2][2])
                f = Super(a, b)
                f.code = tuple(x[3])
            else:
                f = Form(x[0], [tuple(v) if isinstance(v, list) else v for v in x[1]], x[2])
                f.code = tuple(x[3])
            forms.append(f)
        return cls(forms)


# ---- switch tables ------------------------------------------------------------------------------
#   sparse, byte keys:  n:u8, default:r16, n x (key:u8, target:r16)        (SWITCH, first byte 0)
#   sparse, word keys:  1, n:u8, default:r16, n x (key:u16, target:r16)
#   dense:              2, first:u16, n:u8, default:r16, n x target:r16
#   32-bit (SWITCH2):   n:u8, default:r16, n x (key:u32, target:r16)
# displacements are from the end of the table

def switch_layout(op, tab):
    cases, default = tab
    if op == "SWITCH2":
        return "q32", 1 + 2 + len(cases) * 6
    keys = [c for c, _ in cases]
    sparse_b = 1 + 1 + 2 + len(cases) * 3 if all(k < 256 for k in keys) else None
    sparse_w = 1 + 1 + 2 + len(cases) * 4
    lo, hi = min(keys), max(keys)
    dense = 1 + 2 + 1 + 2 + (hi - lo + 1) * 2 if hi - lo < 255 else None
    best = min((s, n) for s, n in ((sparse_b, "b"), (sparse_w, "w"), (dense, "d")) if s)
    return best[1], best[0]


def enc_switch(op, tab, kind, target_disp):
    cases, default = tab
    if op == "SWITCH2":
        out = bytes([len(cases)]) + put("r16", target_disp(default))
        for k, lab in cases:
            out += bytes([k & 255, (k >> 8) & 255, (k >> 16) & 255, (k >> 24) & 255])
            out += put("r16", target_disp(lab))
        return out
    if kind == "b":
        out = bytes([0, len(cases)]) + put("r16", target_disp(default))
        for k, lab in cases:
            out += bytes([k]) + put("r16", target_disp(lab))
        return out
    if kind == "w":
        out = bytes([1, len(cases)]) + put("r16", target_disp(default))
        for k, lab in cases:
            out += put("u16", k) + put("r16", target_disp(lab))
        return out
    keys = dict(cases)
    lo, hi = min(keys), max(keys)
    out = bytes([2]) + put("u16", lo) + bytes([hi - lo + 1]) + put("r16", target_disp(default))
    for k in range(lo, hi + 1):
        out += put("r16", target_disp(keys.get(k, default)))
    return out


def dec_switch(op, b, p):
    """Return (cases [(key, displacement)], default displacement, end)."""
    if op == "SWITCH2":
        n = b[p]
        d, q = get("r16", b, p + 1)
        cases = []
        for _ in range(n):
            k = b[q] | b[q + 1] << 8 | b[q + 2] << 16 | b[q + 3] << 24
            t, q = get("r16", b, q + 4)
            cases.append((k, t))
        return cases, d, q
    kind = b[p]
    if kind in (0, 1):
        n = b[p + 1]
        d, q = get("r16", b, p + 2)
        cases = []
        for _ in range(n):
            if kind == 0:
                k, q = b[q], q + 1
            else:
                k, q = get("u16", b, q)
            t, q = get("r16", b, q)
            cases.append((k, t))
        return cases, d, q
    lo, q = get("u16", b, p + 1)
    n = b[q]
    d, q = get("r16", b, q + 1)
    cases = []
    for k in range(n):
        t, q = get("r16", b, q)
        cases.append((lo + k, t))
    return cases, d, q


# ---- assembling a function ----------------------------------------------------------------------

def header(code):
    loc = code.ncells - code.nparam
    if loc > 255:
        raise ValueError("%s: %d local cells" % (code.name, loc))
    fr = (code.frame + 1) // 2
    if fr < 255:
        return bytes([loc, fr])
    return bytes([loc, 255, fr & 255, fr >> 8])


def assemble(code, ctx, omap, disps=None):
    """Bytes of one function; branch forms widened until every displacement fits, pairs fused
    where a two-instruction form is shorter.  disps, if given, receives each branch's
    displacement by instruction index."""
    flat = []          # ("L", label) or ("I", instruction)
    for lab, ops in code.blocks:
        flat.append(("L", lab))
        for ins in ops:
            flat.append(("I", ins))
    hdr = header(code)
    wide = set()       # branch instructions forced to a wider form
    nofuse = set()     # first instructions of pairs not to fuse
    for it in range(60):
        pos, labpos = len(hdr), {}
        groups = []    # (flat indexes, form, size)
        n = 0
        while n < len(flat):
            t, x = flat[n]
            if t == "L":
                labpos[x] = pos
                n += 1
                continue
            op = x[0]
            if op in ("SWITCH", "SWITCH2"):
                f = omap.pick(op, [None])
                kind, tl = switch_layout(op, x[1])
                groups.append(((n,), (f, kind), f.length + tl))
                pos += f.length + tl
                n += 1
                continue
            va = operand_values(x, ctx, disp=(1000 if n in wide else 0))
            fa = omap.pick(op, va)
            if n not in nofuse and n + 1 < len(flat) and flat[n + 1][0] == "I" \
                    and op not in PAIR_FIRST_EXCLUDE and flat[n + 1][1][0] not in ("SWITCH", "SWITCH2"):
                y = flat[n + 1][1]
                vb = operand_values(y, ctx, disp=0)
                sp_ = omap.pick_pair(op, va, y[0], vb)
                if sp_ is not None:
                    fb = omap.pick(y[0], operand_values(y, ctx, disp=(1000 if n + 1 in wide else 0)))
                    if sp_.length < fa.length + fb.length:
                        groups.append(((n, n + 1), sp_, sp_.length))
                        pos += sp_.length
                        n += 2
                        continue
            groups.append(((n,), fa, fa.length))
            pos += fa.length
            n += 1
        # check displacements
        bad = False
        pos = len(hdr)
        for idxs, f, size in groups:
            end = pos + size
            for n in idxs:
                x = flat[n][1]
                if x[0] in BRANCHES:
                    d = labpos[x[-1]] - end
                    if not -128 <= d <= 127:
                        if len(idxs) == 2:
                            nofuse.add(idxs[0])
                            bad = True
                        elif n not in wide:
                            wide.add(n)
                            bad = True
            pos = end
        if not bad:
            break
    else:
        raise ValueError("%s: branches did not settle" % code.name)
    out = bytearray(hdr)
    pos = len(hdr)
    for idxs, f, size in groups:
        end = pos + size
        if isinstance(f, tuple):
            x = flat[idxs[0]][1]
            fm, kind = f
            b = bytes(fm.code) + enc_switch(x[0], x[1], kind, lambda lab: labpos[lab] - end)
        else:
            parts = f.parts if isinstance(f, Super) else (f,)
            b = bytes(f.code)
            for n, part in zip(idxs, parts):
                x = flat[n][1]
                op = x[0]
                vals = operand_values(x, ctx, disp=(labpos[x[-1]] - end) if op in BRANCHES else None)
                if op in BRANCHES and disps is not None:
                    disps[n] = labpos[x[-1]] - end
                if not part.matches(vals):
                    if isinstance(f, Super):
                        raise ValueError("%s: pair no longer fits" % code.name)
                    part = omap.pick(op, vals)
                    if len(part.code) + part.oplen() != size:
                        raise ValueError("%s: form changed size in the last pass" % code.name)
                    b = bytes(part.code)
                for fx, e, v in zip(part.fixed, part.encs, vals):
                    if fx is None and e:
                        b += put(e, v)
        if len(b) != size:
            raise ValueError("%s: size mismatch" % code.name)
        out += b
        pos = end
    return bytes(out)


def decode(b, omap, start=0, end=None):
    """Decode a function body after its header: [(offset, end, form, operand values, extra)].
    A two-instruction form gives two entries; the second's offset is negative (not a place a
    branch may go), and both have the whole instruction's end."""
    end = len(b) if end is None else end
    p = start
    out = []
    while p < end:
        at = p
        c = b[p]
        if c == ESC:
            key = (ESC, b[p + 1])
            p += 2
        else:
            key = (c,)
            p += 1
        f = omap.bycode.get(key)
        if f is None:
            raise ValueError("bad opcode %r at %d" % (key, at))
        parts = f.parts if isinstance(f, Super) else (f,)
        got = []
        for part in parts:
            vals = []
            for fx, e in zip(part.fixed, part.encs):
                if fx is not None:
                    vals.append(fx)
                elif e:
                    v, p = get(e, b, p)
                    vals.append(v)
                else:
                    vals.append(None)
            got.append((part, vals))
        extra = None
        if f.op in ("SWITCH", "SWITCH2"):
            cases, d, p = dec_switch(f.op, b, p)
            extra = (cases, d)
        for k, (part, vals) in enumerate(got):
            out.append((at if k == 0 else -1 - at, p, part, vals, extra if k == 0 else None))
    return out
