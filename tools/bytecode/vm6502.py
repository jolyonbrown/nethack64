"""The 6502 bytecode interpreter, generated from the opcode map (ca65 source).

The machine is isa.py's.  On the 6502:
  - The evaluation stack is two pages, SLO and SHI (a cell's low and high bytes), indexed by
    X.  X points at the top cell and the stack grows down from STK_EMPTY ($F0): below $F0
    so that a handler may pop first and then reach the popped cells at SLO-1,x and SLO-2,x
    (absolute,X does not wrap within a page).  A two-cell value has its low cell deeper.
  - A frame is a block of RAM: FP points at cell 0 (the arguments, then the locals, two bytes
    each); the frame memory for address-taken locals sits below it, from FMB.  Frames grow
    down from FRAMES_TOP.
  - A call pushes, on the 6502 stack, the 6502 address to resume at, then IP, FP and FMB.
    The resume address is how a two-instruction form whose first half is a call carries on
    with its second half after the return: IP stays at the instruction's start until the
    form's last part has run.
  - IP points at the current instruction until its handler has finished; operands are read
    at fixed offsets from it.  Every handler ends by advancing IP by its length (adv1-adv7)
    or by taking a branch (br8, br16: the displacement counts from the instruction's end).

Each form gets its own handler, specialised for its fixed operands and encodings; the
operations behind them are the templates below.  An op without a template traps.
"""
from isa import OPS

ZP = {"IP": 0xF7, "FP": 0xF9, "T0": 0xFB, "T1": 0xFD}
STK_EMPTY = 0xF0


class Opnd:
    """One operand of a form part: its kind, fixed value or encoding, offset from IP."""

    def __init__(self, kind, fixed, enc, off):
        self.kind, self.fixed, self.enc, self.off = kind, fixed, enc, off

    @property
    def const(self):
        return self.fixed is not None

    def byte(self, k, dest=None):
        """Lines that load byte k (0 low, 1 high) of the 16-bit value into A."""
        if self.const:
            return ["lda #$%02x" % ((self.fixed >> (8 * k)) & 255)]
        e = self.enc
        if e in ("u8", "f8", "g8"):
            if k == 0:
                return ["ldy #%d" % self.off, "lda (IP),y"]
            return ["lda #0"]
        if e == "s8":
            if k == 0:
                return ["ldy #%d" % self.off, "lda (IP),y"]
            return ["ldy #%d" % self.off, "lda (IP),y", "ora #$7f", "bmi :+", "lda #0", ":"]
        if e == "nb":
            if k == 0:
                return ["ldy #%d" % self.off, "lda (IP),y"]
            return ["lda #$ff"]
        if e in ("u16", "f16", "a16"):
            return ["ldy #%d" % (self.off + k), "lda (IP),y"]
        raise ValueError("byte of %s" % e)

    def alu(self, k):
        """(setup lines, operand text) for an ALU instruction on byte k."""
        if self.const:
            return [], "#$%02x" % ((self.fixed >> (8 * k)) & 255)
        e = self.enc
        if k == 0 or e in ("u16", "f16", "a16"):
            return ["ldy #%d" % (self.off + (k if e in ("u16", "f16", "a16") else 0))], "(IP),y"
        if e in ("u8", "f8", "g8"):
            return [], "#0"
        if e == "nb":
            return [], "#$ff"
        return self.byte(1) + ["sta T1+1"], "T1+1"

    def to(self, lo, hi):
        """The 16-bit value into lo/hi."""
        out = self.byte(0) + ["sta %s" % lo]
        if hi:
            out += self.byte(1) + ["sta %s" % hi]
        return out

    def wide(self):
        """imm32/imm64: the bytes stored and how the rest extend."""
        if self.const:
            return None
        n, rest = self.enc.split(".")
        return int(n), int(rest[:-1]), rest[-1]


class Ctx:
    def __init__(self, g, length, label):
        self.g, self.length, self.label = g, length, label
        self.n = 0

    def lab(self, s="l"):
        self.n += 1
        return "%s_%s%d" % (self.label, s, self.n)


def take(ctx, lab):
    """Lines that take a branch to the displacement operand lab."""
    if lab.enc == "r8":
        return ["ldy #%d" % lab.off, "lda #%d" % ctx.length, "jmp br8"]
    return ["ldy #%d" % lab.off, "lda #%d" % ctx.length, "jmp br16"]


# Spaces the bench reaches directly: 0 (near) and 6, the C64's far character space, which holds
# 16-bit RAM addresses ($C100-$FBFF; a real build would switch $01 around the access).
DIRECT = (0, 6)


def need_near(sp):
    if sp.const:
        if sp.fixed not in DIRECT:
            return ["jmp trap_far"]
        return []
    return ["ldy #%d" % sp.off, "lda (IP),y", "beq :+", "cmp #6", "beq :+", "jmp trap_far", ":"]


def slot_y(slot, k=0):
    """Y = 2 * slot + k (traps if the slot is past 127)."""
    if slot.const:
        return ["ldy #%d" % (2 * slot.fixed + k)]
    out = ["ldy #%d" % slot.off, "lda (IP),y", "asl", "bcc :+", "jmp trap_frame", ":"]
    if k:
        out += ["ora #%d" % k]
    return out + ["tay"]


def ptr_t0(depth):
    """T0 = the cell at X+depth (a pointer)."""
    return ["lda SLO+%d,x" % depth, "sta T0", "lda SHI+%d,x" % depth, "sta T0+1"]


def off_y(off, width=1):
    """Y = a memory offset, for an access of `width` bytes reached with iny. Offsets whose
    last byte would pass 255 (Y wraps) are added to T0 first."""
    add16 = ["clc", "lda T0", "adc #<%d", "sta T0", "lda T0+1", "adc #>%d", "sta T0+1", "ldy #0"]
    if off.const:
        if off.fixed + width <= 256:
            return ["ldy #%d" % off.fixed]
        return [x.replace("%d", str(off.fixed)) for x in add16]
    if off.enc == "u8":
        out = ["ldy #%d" % off.off, "lda (IP),y", "tay"]
        if width > 1:   # the rare offset near 255: move it into T0
            out += ["cpy #%d" % (257 - width), "bcc :++", "tya", "clc", "adc T0", "sta T0",
                    "bcc :+", "inc T0+1", ":", "ldy #0", ":"]
        return out
    return ["ldy #%d" % off.off, "clc", "lda (IP),y", "adc T0", "sta T0", "iny", "lda (IP),y",
            "adc T0+1", "sta T0+1", "ldy #0"]


def addr_t0(a):
    """T0 = an addr operand: a g8 index into the address table, an a16 linked address, or a
    fixed index."""
    if a.const:
        return ["lda ATLO+%d" % a.fixed, "sta T0", "lda ATHI+%d" % a.fixed, "sta T0+1"]
    if a.enc == "g8":
        return ["ldy #%d" % a.off, "lda (IP),y", "tay", "lda ATLO,y", "sta T0", "lda ATHI,y", "sta T0+1"]
    return ["ldy #%d" % a.off, "lda (IP),y", "sta T0", "iny", "lda (IP),y", "sta T0+1"]


T = {}          # op -> template(ctx, operands) -> lines


def tmpl(*names):
    def deco(f):
        for n in names:
            T[n] = f
        return f
    return deco


# ---- constants and frame ----

@tmpl("K")
def _k(c, o):
    v = o[0]
    return ["dex"] + v.byte(0) + ["sta SLO,x"] + v.byte(1) + ["sta SHI,x"]


@tmpl("K2", "K4")
def _kw(c, o, op=None):
    v = o[0]
    ncell = 2 if c.op == "K2" else 4
    out = []
    if v.const:
        bs = [(v.fixed >> (8 * k)) & 255 for k in range(2 * ncell)]
        for k in range(ncell):
            out += ["dex", "lda #$%02x" % bs[2 * k], "sta SLO,x", "lda #$%02x" % bs[2 * k + 1], "sta SHI,x"]
        return out
    n, w, x = v.wide()
    # the stored bytes, then the extension: 0, or $FF when the top stored byte is negative
    if x == "s":
        out += ["ldy #%d" % (v.off + n - 1), "lda (IP),y", "ora #$7f", "bmi :+", "lda #0", ":", "sta T1"]
    else:
        out += ["lda #0", "sta T1"]
    for k in range(ncell):
        out += ["dex"]
        for h, arr in ((0, "SLO"), (1, "SHI")):
            b = 2 * k + h
            if b < n:
                out += ["ldy #%d" % (v.off + b), "lda (IP),y"]
            else:
                out += ["lda T1"]
            out += ["sta %s,x" % arr]
    return out


@tmpl("LDL")
def _ldl(c, o):
    return slot_y(o[0]) + ["dex", "lda (FP),y", "sta SLO,x", "iny", "lda (FP),y", "sta SHI,x"]


@tmpl("LDL2", "LDL4")
def _ldln(c, o):
    n = 2 if c.op == "LDL2" else 4
    out = slot_y(o[0])
    for k in range(n):
        out += ["dex", "lda (FP),y", "sta SLO,x", "iny", "lda (FP),y", "sta SHI,x"]
        if k < n - 1:
            out += ["iny"]
    return out


@tmpl("STL", "TEE")
def _stl(c, o):
    out = slot_y(o[0]) + ["lda SLO,x", "sta (FP),y", "iny", "lda SHI,x", "sta (FP),y"]
    return out + (["inx"] if c.op == "STL" else [])


@tmpl("STL2", "STL4", "TEE2")
def _stln(c, o):
    n = 4 if c.op == "STL4" else 2
    # the cell for slot s+k is at X+(n-1-k)
    out = slot_y(o[0])
    for k in range(n):
        d = n - 1 - k
        out += ["lda SLO+%d,x" % d, "sta (FP),y", "iny", "lda SHI+%d,x" % d, "sta (FP),y"]
        if k < n - 1:
            out += ["iny"]
    if c.op != "TEE2":
        out += ["inx"] * n
    return out


@tmpl("LEA")
def _lea(c, o):
    v = o[0]
    s0, a0 = v.alu(0)
    s1, a1 = v.alu(1)
    return ["dex"] + s0 + ["clc", "lda FMB", "adc " + a0, "sta SLO,x"] + s1 + \
        ["lda FMB+1", "adc " + a1, "sta SHI,x"]


@tmpl("KA")
def _ka(c, o):
    return addr_t0(o[0]) + ["dex", "lda T0", "sta SLO,x", "lda T0+1", "sta SHI,x"]


@tmpl("DROP")
def _drop(c, o):
    return ["inx"]


@tmpl("DROP2")
def _drop2(c, o):
    return ["inx", "inx"]


@tmpl("DROP4")
def _drop4(c, o):
    return ["inx", "inx", "inx", "inx"]


@tmpl("DUP")
def _dup(c, o):
    return ["dex", "lda SLO+1,x", "sta SLO,x", "lda SHI+1,x", "sta SHI,x"]


@tmpl("SWAP")
def _swap(c, o):
    return ["lda SLO,x", "pha", "lda SLO+1,x", "sta SLO,x", "pla", "sta SLO+1,x",
            "lda SHI,x", "pha", "lda SHI+1,x", "sta SHI,x", "pla", "sta SHI+1,x"]


# ---- memory ----

@tmpl("LDW", "LDB", "LDSB")
def _ld(c, o):
    sp, off = o
    out = need_near(sp) + ptr_t0(0) + off_y(off, 2 if c.op == "LDW" else 1) + ["lda (T0),y", "sta SLO,x"]
    if c.op == "LDW":
        return out + ["iny", "lda (T0),y", "sta SHI,x"]
    if c.op == "LDB":
        return out + ["lda #0", "sta SHI,x"]
    return out + ["ora #$7f", "bmi :+", "lda #0", ":", "sta SHI,x"]


@tmpl("LD2", "LD4")
def _ldn(c, o):
    sp, off = o
    n = 2 if c.op == "LD2" else 4
    out = need_near(sp) + ptr_t0(0) + off_y(off, 2 * n) + ["inx"]
    for k in range(n):
        out += ["dex", "lda (T0),y", "sta SLO,x", "iny", "lda (T0),y", "sta SHI,x"]
        if k < n - 1:
            out += ["iny"]
    return out


@tmpl("TST2")
def _tst2(c, o):
    sp, off = o
    return need_near(sp) + ptr_t0(0) + off_y(off, 4) + [
        "lda (T0),y", "iny", "ora (T0),y", "iny", "ora (T0),y", "iny", "ora (T0),y",
        "beq :+", "lda #1", ":", "sta SLO,x", "lda #0", "sta SHI,x"]


@tmpl("LDWA", "LDBA", "LDSBA")
def _lda(c, o):
    sp, a = o
    out = need_near(sp) + addr_t0(a) + ["ldy #0", "dex", "lda (T0),y", "sta SLO,x"]
    if c.op == "LDWA":
        return out + ["iny", "lda (T0),y", "sta SHI,x"]
    if c.op == "LDBA":
        return out + ["lda #0", "sta SHI,x"]
    return out + ["ora #$7f", "bmi :+", "lda #0", ":", "sta SHI,x"]


@tmpl("LD2A", "LD4A")
def _ldna(c, o):
    sp, a = o
    n = 2 if c.op == "LD2A" else 4
    out = need_near(sp) + addr_t0(a) + ["ldy #0"]
    for k in range(n):
        out += ["dex", "lda (T0),y", "sta SLO,x", "iny", "lda (T0),y", "sta SHI,x"]
        if k < n - 1:
            out += ["iny"]
    return out


@tmpl("TST2A")
def _tst2a(c, o):
    sp, a = o
    return need_near(sp) + addr_t0(a) + [
        "ldy #0", "lda (T0),y", "iny", "ora (T0),y", "iny", "ora (T0),y", "iny", "ora (T0),y",
        "beq :+", "lda #1", ":", "dex", "sta SLO,x", "lda #0", "sta SHI,x"]


@tmpl("STW", "STB")
def _st(c, o):
    sp, off = o
    out = need_near(sp) + ptr_t0(1) + off_y(off, 2 if c.op == "STW" else 1) + ["lda SLO,x", "sta (T0),y"]
    if c.op == "STW":
        out += ["iny", "lda SHI,x", "sta (T0),y"]
    return out + ["inx", "inx"]


@tmpl("ST2", "ST4")
def _stn(c, o):
    sp, off = o
    n = 2 if c.op == "ST2" else 4
    out = need_near(sp) + ptr_t0(n) + off_y(off, 2 * n)
    for k in range(n):
        d = n - 1 - k
        out += ["lda SLO+%d,x" % d, "sta (T0),y", "iny", "lda SHI+%d,x" % d, "sta (T0),y"]
        if k < n - 1:
            out += ["iny"]
    return out + ["inx"] * (n + 1)


@tmpl("STWA", "STBA")
def _sta(c, o):
    sp, a = o
    out = need_near(sp) + addr_t0(a) + ["ldy #0", "lda SLO,x", "sta (T0),y"]
    if c.op == "STWA":
        out += ["iny", "lda SHI,x", "sta (T0),y"]
    return out + ["inx"]


@tmpl("ST2A", "ST4A")
def _stna(c, o):
    sp, a = o
    n = 2 if c.op == "ST2A" else 4
    out = need_near(sp) + addr_t0(a) + ["ldy #0"]
    for k in range(n):
        d = n - 1 - k
        out += ["lda SLO+%d,x" % d, "sta (T0),y", "iny", "lda SHI+%d,x" % d, "sta (T0),y"]
        if k < n - 1:
            out += ["iny"]
    return out + ["inx"] * n


@tmpl("BSET", "BCLR")
def _bset(c, o):
    sp, off, imm = o
    s, a = imm.alu(0)
    out = need_near(sp) + ptr_t0(0) + s
    if s:       # the mask is in the stream: keep it
        out += ["lda " + a, "sta T1"]
        a = "T1"
    out += off_y(off) + ["lda (T0),y"]
    if c.op == "BSET":
        out += ["ora " + a]
    else:
        out += ["sta T1+1", "lda " + a, "eor #$ff", "and T1+1"]
    return out + ["sta (T0),y", "inx"]


@tmpl("BSETA", "BCLRA")
def _bseta(c, o):
    sp, a, imm = o
    s, m = imm.alu(0)
    out = need_near(sp) + s
    if s:
        out += ["lda " + m, "sta T1"]
        m = "T1"
    out += addr_t0(a) + ["ldy #0", "lda (T0),y"]
    if c.op == "BSETA":
        out += ["ora " + m]
    else:
        out += ["sta T1+1", "lda " + m, "eor #$ff", "and T1+1"]
    return out + ["sta (T0),y"]


# ---- 16-bit arithmetic: the second operand at X, the first at X+1, result at X+1 ----

def bin16(lo_ins, hi_ins, pre=()):
    return list(pre) + ["inx", "lda SLO,x", lo_ins + " SLO-1,x", "sta SLO,x",
                        "lda SHI,x", hi_ins + " SHI-1,x", "sta SHI,x"]


T["ADD"] = lambda c, o: bin16("adc", "adc", ["clc"])
T["SUB"] = lambda c, o: bin16("sbc", "sbc", ["sec"])
T["AND"] = lambda c, o: bin16("and", "and")
T["OR"] = lambda c, o: bin16("ora", "ora")
T["XOR"] = lambda c, o: bin16("eor", "eor")


def imm16(ins, pre=()):
    def f(c, o):
        s0, a0 = o[0].alu(0)
        s1, a1 = o[0].alu(1)
        return list(pre) + s0 + ["lda SLO,x", ins + " " + a0, "sta SLO,x"] + s1 + \
            ["lda SHI,x", ins + " " + a1, "sta SHI,x"]
    return f


T["ADDI"] = imm16("adc", ["clc"])
T["ANDI"] = imm16("and")
T["ORI"] = imm16("ora")
T["XORI"] = imm16("eor")


@tmpl("NEG")
def _neg(c, o):
    return ["sec", "lda #0", "sbc SLO,x", "sta SLO,x", "lda #0", "sbc SHI,x", "sta SHI,x"]


@tmpl("NOT")
def _not(c, o):
    return ["lda SLO,x", "eor #$ff", "sta SLO,x", "lda SHI,x", "eor #$ff", "sta SHI,x"]


@tmpl("ZXB")
def _zxb(c, o):
    return ["lda #0", "sta SHI,x"]


@tmpl("SXB")
def _sxb(c, o):
    return ["lda SLO,x", "ora #$7f", "bmi :+", "lda #0", ":", "sta SHI,x"]


@tmpl("ABS")
def _abs(c, o):
    return ["lda SHI,x", "bpl :+", "sec", "lda #0", "sbc SLO,x", "sta SLO,x", "lda #0", "sbc SHI,x",
            "sta SHI,x", ":"]


# routines: the operands where the handler leaves them, the result likewise
for _op, _r in (("MUL", "mul16"), ("DIVS", "divs16"), ("DIVU", "divu16"), ("REMS", "rems16"),
                ("REMU", "remu16"), ("SHL", "shl16"), ("SHRU", "shru16"), ("SHRS", "shrs16"),
                ("MINS", "mins16"), ("MAXS", "maxs16"), ("MINU", "minu16"), ("MAXU", "maxu16"),
                ("SUBSATU", "subsatu16"), ("ROTL", "rotl16")):
    T[_op] = (lambda r: lambda c, o: ["jsr " + r])(_r)


@tmpl("MULI")
def _muli(c, o):
    return ["dex"] + o[0].to("SLO,x", None) + o[0].byte(1) + ["sta SHI,x", "jsr mul16"]


def shift_imm(c, o, step):
    n = o[0]
    if n.const:
        k = n.fixed & 15
        if k >= 8 and step != "shrs":
            if step == "shl":
                out = ["lda SLO,x", "sta SHI,x", "lda #0", "sta SLO,x"]
                return out + ["asl SLO,x", "rol SHI,x"] * (k - 8)
            out = ["lda SHI,x", "sta SLO,x", "lda #0", "sta SHI,x"]
            return out + ["lsr SLO,x"] * (k - 8)
        body = {"shl": ["asl SLO,x", "rol SHI,x"], "shru": ["lsr SHI,x", "ror SLO,x"],
                "shrs": ["lda SHI,x", "cmp #$80", "ror SHI,x", "ror SLO,x"]}[step]
        return body * k
    return ["ldy #%d" % n.off, "lda (IP),y", "tay", "jsr %si16" % step]


T["SHLI"] = lambda c, o: shift_imm(c, o, "shl")
T["SHRUI"] = lambda c, o: shift_imm(c, o, "shru")
T["SHRSI"] = lambda c, o: shift_imm(c, o, "shrs")


@tmpl("IDX")
def _idx(c, o):
    v = o[0]
    if v.const and v.fixed & (v.fixed - 1) == 0 and v.fixed:
        k = v.fixed.bit_length() - 1
        out = ["asl SLO,x", "rol SHI,x"] * k
    else:
        out = ["dex"] + v.byte(0) + ["sta SLO,x"] + v.byte(1) + ["sta SHI,x", "jsr mul16"]
    return out + bin16("adc", "adc", ["clc"])


# ---- 16-bit compares ----
# Each leaves its condition in the carry (set: true); bool16 makes it a 0/1 cell.

CMP = {
    # unsigned: x+1 (a) against x (b)
    "LTU": ["lda SLO+1,x", "cmp SLO,x", "lda SHI+1,x", "sbc SHI,x", "lda #0", "rol", "eor #1", "lsr"],
    "GEU": ["lda SLO+1,x", "cmp SLO,x", "lda SHI+1,x", "sbc SHI,x"],
    "GTU": ["lda SLO,x", "cmp SLO+1,x", "lda SHI,x", "sbc SHI+1,x", "lda #0", "rol", "eor #1", "lsr"],
    "LEU": ["lda SLO,x", "cmp SLO+1,x", "lda SHI,x", "sbc SHI+1,x"],
    # signed: N xor V of a - b
    "LTS": ["lda SLO+1,x", "cmp SLO,x", "lda SHI+1,x", "sbc SHI,x", "bvc :+", "eor #$80", ":", "asl"],
    "GES": ["lda SLO+1,x", "cmp SLO,x", "lda SHI+1,x", "sbc SHI,x", "bvc :+", "eor #$80", ":", "eor #$80", "asl"],
    "GTS": ["lda SLO,x", "cmp SLO+1,x", "lda SHI,x", "sbc SHI+1,x", "bvc :+", "eor #$80", ":", "asl"],
    "LES": ["lda SLO,x", "cmp SLO+1,x", "lda SHI,x", "sbc SHI+1,x", "bvc :+", "eor #$80", ":", "eor #$80", "asl"],
}


def bool16_c(cmp):
    """A compare to a 0/1 cell."""
    return cmp + ["inx", "lda #0", "sta SHI,x", "rol", "sta SLO,x"]


for _op, _cmp in CMP.items():
    T[_op] = (lambda cm: lambda c, o: bool16_c(cm))(_cmp)


@tmpl("EQ", "NE")
def _eq(c, o):
    t, f = ("1", "0") if c.op == "EQ" else ("0", "1")
    return ["lda SLO,x", "cmp SLO+1,x", "bne :+", "lda SHI,x", "cmp SHI+1,x", "bne :+",
            "lda #%s" % t, "bpl :++", ":", "lda #%s" % f, ":", "inx", "sta SLO,x", "lda #0", "sta SHI,x"]


@tmpl("EQZ", "NEZ")
def _eqz(c, o):
    t, f = ("1", "0") if c.op == "EQZ" else ("0", "1")
    return ["lda SLO,x", "ora SHI,x", "beq :+", "lda #%s" % f, "bpl :++", ":", "lda #%s" % t, ":",
            "sta SLO,x", "lda #0", "sta SHI,x"]


@tmpl("EQI", "NEI")
def _eqi(c, o):
    t, f = ("1", "0") if c.op == "EQI" else ("0", "1")
    s0, a0 = o[0].alu(0)
    s1, a1 = o[0].alu(1)
    return s0 + ["lda SLO,x", "cmp " + a0, "bne :+"] + s1 + ["lda SHI,x", "cmp " + a1, "bne :+",
            "lda #%s" % t, "bpl :++", ":", "lda #%s" % f, ":", "sta SLO,x", "lda #0", "sta SHI,x"]


@tmpl("SEL")
def _sel(c, o):
    # condition at X+2, the true value at X+1, the false at X
    return ["lda SLO+2,x", "beq :+", "inx", "inx", "lda SLO-1,x", "sta SLO,x", "lda SHI-1,x", "sta SHI,x",
            "jmp :++", ":", "lda SLO,x", "sta SLO+2,x", "lda SHI,x", "sta SHI+2,x", "inx", "inx", ":"]


# ---- 32-bit: a value is a low cell (deeper) and a high cell; b at X..X+1, a at X+2..X+3 ----

def bin32(ins, pre=()):
    out = list(pre)
    for src, dst in (("SLO+1,x", "SLO+3,x"), ("SHI+1,x", "SHI+3,x"), ("SLO,x", "SLO+2,x"), ("SHI,x", "SHI+2,x")):
        out += ["lda " + dst, ins + " " + src, "sta " + dst]
    return out + ["inx", "inx"]


T["ADD2"] = lambda c, o: bin32("adc", ["clc"])
T["SUB2"] = lambda c, o: bin32("sbc", ["sec"])
T["AND2"] = lambda c, o: bin32("and")
T["OR2"] = lambda c, o: bin32("ora")
T["XOR2"] = lambda c, o: bin32("eor")

for _op, _r in (("MUL2", "mul32"), ("DIVU2", "divu32"), ("REMU2", "remu32"), ("DIVS2", "divs32"),
                ("REMS2", "rems32"), ("SHL2", "shl32"), ("SHRU2", "shru32"), ("SHRS2", "shrs32"),
                ("MINS2", "mins32"), ("MAXS2", "maxs32"), ("MINU2", "minu32"), ("MAXU2", "maxu32")):
    T[_op] = (lambda r: lambda c, o: ["jsr " + r])(_r)


@tmpl("NEG2")
def _neg2(c, o):
    out = ["sec"]
    for a in ("SLO+1,x", "SHI+1,x", "SLO,x", "SHI,x"):
        out += ["lda #0", "sbc " + a, "sta " + a]
    return out


@tmpl("ABS2")
def _abs2(c, o):
    out = ["lda SHI,x", "bpl :+", "sec"]
    for a in ("SLO+1,x", "SHI+1,x", "SLO,x", "SHI,x"):
        out += ["lda #0", "sbc " + a, "sta " + a]
    return out + [":"]


CMP32 = {
    "LTU2": ("a", "b", "c0"), "GEU2": ("a", "b", "c1"), "GTU2": ("b", "a", "c0"), "LEU2": ("b", "a", "c1"),
    "LTS2": ("a", "b", "n1"), "GES2": ("a", "b", "n0"), "GTS2": ("b", "a", "n1"), "LES2": ("b", "a", "n0"),
}


@tmpl(*CMP32)
def _cmp32(c, o):
    x, y, how = CMP32[c.op]
    A = {"a": ("SLO+3,x", "SHI+3,x", "SLO+2,x", "SHI+2,x"), "b": ("SLO+1,x", "SHI+1,x", "SLO,x", "SHI,x")}
    p, q = A[x], A[y]
    out = ["lda %s" % p[0], "cmp %s" % q[0]]
    for k in (1, 2, 3):
        out += ["lda %s" % p[k], "sbc %s" % q[k]]
    if how[0] == "n":
        out += ["bvc :+", "eor #$80", ":"]
        if how == "n0":
            out += ["eor #$80"]
        out += ["asl"]
    elif how == "c0":
        out += ["lda #0", "rol", "eor #1", "lsr"]
    return out + ["inx", "inx", "inx", "lda #0", "sta SHI,x", "rol", "sta SLO,x"]


@tmpl("EQ2", "NE2")
def _eq2(c, o):
    t, f = ("1", "0") if c.op == "EQ2" else ("0", "1")
    out = []
    for a, b in (("SLO,x", "SLO+2,x"), ("SHI,x", "SHI+2,x"), ("SLO+1,x", "SLO+3,x"), ("SHI+1,x", "SHI+3,x")):
        out += ["lda " + a, "cmp " + b, "bne :+"]
    return out + ["lda #%s" % t, "bpl :++", ":", "lda #%s" % f, ":", "inx", "inx", "inx", "sta SLO,x",
                  "lda #0", "sta SHI,x"]


@tmpl("NZ2")
def _nz2(c, o):
    return ["lda SLO,x", "ora SHI,x", "ora SLO+1,x", "ora SHI+1,x", "beq :+", "lda #1", ":", "inx",
            "sta SLO,x", "lda #0", "sta SHI,x"]


@tmpl("SX2")
def _sx2(c, o):
    return ["dex", "lda SHI+1,x", "ora #$7f", "bmi :+", "lda #0", ":", "sta SLO,x", "sta SHI,x"]


@tmpl("ZX2")
def _zx2(c, o):
    return ["dex", "lda #0", "sta SLO,x", "sta SHI,x"]


@tmpl("TR2")
def _tr2(c, o):
    return ["inx"]


@tmpl("SEL2")
def _sel2(c, o):
    # condition at X+4; the true value's low cell at X+3, high X+2; the false value's at X+1, X
    return ["lda SLO+4,x", "bne :+",
            "lda SLO+1,x", "sta SLO+3,x", "lda SHI+1,x", "sta SHI+3,x",
            "lda SLO,x", "sta SLO+2,x", "lda SHI,x", "sta SHI+2,x", ":",
            "lda SLO+3,x", "sta SLO+4,x", "lda SHI+3,x", "sta SHI+4,x",
            "lda SLO+2,x", "sta SLO+3,x", "lda SHI+2,x", "sta SHI+3,x",
            "inx", "inx", "inx"]


# ---- calls ----

def fn_y(fn):
    if fn.const:
        return ["ldy #%d" % fn.fixed] if fn.fixed < 256 else ["jmp trap_fn"]
    if fn.enc == "f8":
        return ["ldy #%d" % fn.off, "lda (IP),y", "tay"]
    return ["ldy #%d" % (fn.off + 1), "lda (IP),y", "beq :+", "jmp trap_fn", ":", "dey", "lda (IP),y", "tay"]


@tmpl("CALL")
def _call(c, o):
    after = c.lab("ret")
    return fn_y(o[0]) + ["lda #>(%s-1)" % after, "pha", "lda #<(%s-1)" % after, "pha", "jmp do_call", after + ":"]


@tmpl("RET", "RETW", "RET2", "RET4")
def _ret(c, o):
    return ["jmp do_ret"]


# ---- control ----

@tmpl("BR")
def _br(c, o):
    return take(c, o[0])


@tmpl("BZ", "BNZ")
def _bz(c, o):
    skip = c.lab("f")
    j = "bne" if c.op == "BZ" else "beq"
    return ["inx", "lda SLO-1,x", "ora SHI-1,x", "%s %s" % (j, skip)] + take(c, o[0]) + [skip + ":"]


BCMP = {"BEQ": None, "BNE": None, "BLTU": ("GEU", "bcc"), "BGEU": ("GEU", "bcs"), "BGTU": ("LEU", "bcc"),
        "BLEU": ("LEU", "bcs"), "BLTS": ("LTS", "bcs"), "BGES": ("LTS", "bcc"), "BGTS": ("GTS", "bcs"),
        "BLES": ("GTS", "bcc")}


@tmpl(*BCMP)
def _bcc(c, o):
    skip = c.lab("f")
    if c.op in ("BEQ", "BNE"):
        if c.op == "BEQ":
            out = ["inx", "inx", "lda SLO-2,x", "cmp SLO-1,x", "bne %s" % skip, "lda SHI-2,x",
                   "cmp SHI-1,x", "bne %s" % skip]
            return out + take(c, o[0]) + [skip + ":"]
        tk = c.lab("t")
        out = ["inx", "inx", "lda SLO-2,x", "cmp SLO-1,x", "bne %s" % tk, "lda SHI-2,x",
               "cmp SHI-1,x", "beq %s" % skip, tk + ":"]
        return out + take(c, o[0]) + [skip + ":"]
    cmpop, jt = BCMP[c.op]
    inv = {"bcc": "bcs", "bcs": "bcc"}[jt]
    return CMP[cmpop] + ["inx", "inx", "%s %s" % (inv, skip)] + take(c, o[0]) + [skip + ":"]


@tmpl("BEQI", "BNEI")
def _beqi(c, o):
    imm, lab = o
    skip = c.lab("f")
    s0, a0 = imm.alu(0)
    s1, a1 = imm.alu(1)
    if c.op == "BEQI":
        out = s0 + ["lda SLO,x", "cmp " + a0, "bne %s" % skip] + s1 + ["lda SHI,x", "cmp " + a1,
               "bne %s" % skip, "inx"] + take(c, lab) + [skip + ":", "inx"]
        return out
    tk = c.lab("t")
    return s0 + ["lda SLO,x", "cmp " + a0, "bne %s" % tk] + s1 + ["lda SHI,x", "cmp " + a1,
                 "beq %s" % skip, tk + ":", "inx"] + take(c, lab) + [skip + ":", "inx"]


@tmpl("SWITCH")
def _switch(c, o):
    return ["lda #%d" % c.length, "jmp do_switch"]


@tmpl("TRAP")
def _trap(c, o):
    return ["jmp trap_op"]


# ---- the generator ----

def parts_of(form):
    from asm import Super
    return form.parts if isinstance(form, Super) else (form,)


def handler(form, label):
    """ca65 lines for one form, or None if one of its ops has no template."""
    base = len(form.code)
    length = base + form.oplen()
    c = Ctx(None, length, label)
    out = []
    off = base
    for part in parts_of(form):
        if part.op not in T:
            return None
        kinds = OPS[part.op][0]
        ops = []
        for k, fx, e in zip(kinds, part.fixed, part.encs):
            ops.append(Opnd(k, fx, e, off))
            if fx is None and e:
                from asm import ENC_LEN
                off += ENC_LEN[e]
        c.op = part.op
        out += T[part.op](c, ops)
    last = parts_of(form)[-1].op
    if last not in ("BR", "SWITCH", "RET", "RETW", "RET2", "RET4", "TRAP"):
        out += ["jmp adv1"] if length == 1 else ["lda #%d" % length, "jmp advn"]
    return out


def generate(omap):
    """The interpreter's handlers and dispatch tables: (lines, implemented forms, all forms)."""
    lines, prim, esc = [], ["trap_op"] * 256, ["trap_op"] * 256
    done = 0
    for f in omap.forms:
        if len(f.code) == 1:
            lab = "F%02X" % f.code[0]
        else:
            lab = "E%02X" % f.code[1]
        h = handler(f, lab)
        if h is None:
            continue
        done += 1
        lines += ["; %s" % (f.op if not hasattr(f, "fixed") else "%s %r %r" % (f.op, f.fixed, f.encs)), lab + ":"]
        lines += ["  " + x if not x.endswith(":") else x for x in h]
        if len(f.code) == 1:
            prim[f.code[0]] = lab
        else:
            esc[f.code[1]] = lab
    prim[0xFF] = "do_escape"
    tables = ["JLO: .lobytes " + ", ".join(prim), "JHI: .hibytes " + ", ".join(prim),
              "EJLO: .lobytes " + ", ".join(esc), "EJHI: .hibytes " + ", ".join(esc)]
    return lines, tables, done, len(omap.forms)
