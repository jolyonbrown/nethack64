"""A parser for the LLVM IR that tools/measure/bytecode_ir.sh makes (clang 18, msp430, -Oz).

Only what NetHack's code uses is handled, and anything else stops the parse with an error,
not a guess: the encoder built on this must account for every instruction.  Types are kept
whole (struct layouts are computed from the module's datalayout), constant expressions are
folded to "global + offset" where they are addresses, and the TBAA access tags are kept, since
they say which struct a memory access belongs to (and so which far space, docs/HOW-IT-RUNS.md).
"""
import re

# --- types -----------------------------------------------------------------------------------

class Ty:
    __slots__ = ("kind", "bits", "elem", "n", "fields", "name", "packed", "ret", "params", "vararg")

    def __init__(self, kind, **kw):
        self.kind = kind
        self.bits = kw.get("bits", 0)
        self.elem = kw.get("elem")
        self.n = kw.get("n", 0)
        self.fields = kw.get("fields")
        self.name = kw.get("name")
        self.packed = kw.get("packed", False)
        self.ret = kw.get("ret")
        self.params = kw.get("params")
        self.vararg = kw.get("vararg", False)

    def __repr__(self):
        if self.kind == "int":
            return "i%d" % self.bits
        if self.kind == "array":
            return "[%d x %r]" % (self.n, self.elem)
        if self.kind == "struct":
            return "%%%s" % self.name if self.name else "{%s}" % ", ".join(map(repr, self.fields or []))
        return self.kind


VOID, PTR, LABEL, META = Ty("void"), Ty("ptr"), Ty("label"), Ty("metadata")
FLOAT, DOUBLE = Ty("float"), Ty("double")
_INTS = {}


def ity(bits):
    t = _INTS.get(bits)
    if t is None:
        t = _INTS[bits] = Ty("int", bits=bits)
    return t


class Layout:
    """Sizes and alignments from 'e-m:e-p:16:16-i32:16-i64:16-f32:16-f64:16-a:8-n8:16-S16'."""

    def __init__(self, text):
        self.ptr_bits, self.int_align = 16, {1: 1, 8: 1, 16: 2, 32: 2, 64: 2}
        for part in text.split("-"):
            m = re.match(r"p:(\d+):(\d+)", part)
            if m:
                self.ptr_bits = int(m.group(1))
            m = re.match(r"i(\d+):(\d+)", part)
            if m:
                self.int_align[int(m.group(1))] = int(m.group(2)) // 8
        self.cache = {}

    def size(self, t):
        return self.size_align(t)[0]

    def align(self, t):
        return self.size_align(t)[1]

    def size_align(self, t):
        if t.kind == "int":
            nbytes = (t.bits + 7) // 8
            # LLVM rounds an odd width up to the next power of two for storage (i24 -> 4 bytes)
            store = 1
            while store < nbytes:
                store *= 2
            al = self.int_align.get(store * 8, min(store, 2))
            return (store + al - 1) // al * al, al
        if t.kind == "ptr":
            return self.ptr_bits // 8, 2
        if t.kind in ("float",):
            return 4, 2
        if t.kind == "double":
            return 8, 2
        if t.kind == "array":
            s, a = self.size_align(t.elem)
            return s * t.n, a
        if t.kind == "struct":
            key = id(t)
            if key in self.cache:
                return self.cache[key][:2]
            off, al = 0, 1
            offs = []
            for f in t.fields:
                fs, fa = self.size_align(f)
                if t.packed:
                    fa = 1
                off = (off + fa - 1) // fa * fa
                offs.append(off)
                off += fs
                al = max(al, fa)
            size = (off + al - 1) // al * al
            self.cache[key] = (size, al, offs)
            return size, al
        raise ValueError("no size for %r" % t)

    def field_offset(self, t, i):
        self.size_align(t)
        return self.cache[id(t)][2][i]


# --- tokens ----------------------------------------------------------------------------------

TOKEN = re.compile(r'''
    (?P<str>c?"(?:[^"\\]|\\.)*")
  | (?P<local>%(?:"[^"]*"|[-\w.$]+))
  | (?P<global>@(?:"[^"]*"|[-\w.$]+))
  | (?P<meta>![-\w.$]*)
  | (?P<attr>\#\d+)
  | (?P<num>-?0x[0-9A-Fa-f]+|-?\d+(?:\.\d+(?:e[-+]?\d+)?)?)
  | (?P<word>[A-Za-z_][\w.]*)
  | (?P<ellipsis>\.\.\.)
  | (?P<punct>[()\[\]{}<>,=*:])
''', re.X)


def tokenize(s):
    out, pos = [], 0
    while pos < len(s):
        if s[pos] in " \t":
            pos += 1
            continue
        if s[pos] == ";":
            break
        m = TOKEN.match(s, pos)
        if not m:
            raise SyntaxError("cannot tokenize at %r" % s[pos:pos + 40])
        out.append((m.lastgroup, m.group()))
        pos = m.end()
    return out


# --- values ----------------------------------------------------------------------------------

class Val:
    """An operand.  kind: 'ssa' (name), 'int' (value), 'null', 'undef', 'global' (name, off),
    'label' (name), 'cexpr' (an integer constant expression on addresses, kept as text)."""
    __slots__ = ("kind", "ty", "name", "value", "off", "ext")

    def __init__(self, kind, ty, name=None, value=0, off=0):
        self.kind, self.ty, self.name, self.value, self.off = kind, ty, name, value, off
        self.ext = None

    def __repr__(self):
        if self.kind == "ssa":
            return self.name
        if self.kind == "int":
            return str(self.value)
        if self.kind == "global":
            return "@%s%+d" % (self.name, self.off) if self.off else "@" + self.name
        return self.kind


class Inst:
    __slots__ = ("op", "dest", "ty", "args", "attrs", "block", "line")

    def __init__(self, op, dest=None, ty=None, args=None, **attrs):
        self.op, self.dest, self.ty = op, dest, ty
        self.args = args if args is not None else []
        self.attrs = attrs
        self.block = None
        self.line = ""

    def __repr__(self):
        return "%s%s %r %s" % (self.dest + " = " if self.dest else "", self.op, self.ty,
                               ", ".join(map(repr, self.args)))


class Block:
    __slots__ = ("name", "insts", "preds", "succs")

    def __init__(self, name):
        self.name, self.insts, self.preds, self.succs = name, [], [], []


class Function:
    def __init__(self, name, ret, params, vararg):
        self.name, self.ret, self.params, self.vararg = name, ret, params, vararg
        self.blocks = []
        self.module = None

    def block(self, name):
        return self.bymap[name]


class Global:
    def __init__(self, name, ty, const, external, init_text):
        self.name, self.ty, self.const, self.external, self.init_text = (
            name, ty, const, external, init_text)


class Module:
    def __init__(self, path):
        self.path = path
        self.types = {}
        self.globals = {}
        self.functions = []
        self.declares = {}
        self.meta = {}
        self.layout = Layout("")


# --- parser ----------------------------------------------------------------------------------

CAST_OPS = {"zext", "sext", "trunc", "bitcast", "ptrtoint", "inttoptr", "addrspacecast",
            "fptosi", "sitofp", "fptoui", "uitofp", "fpext", "fptrunc"}
BIN_OPS = {"add", "sub", "mul", "udiv", "sdiv", "urem", "srem", "shl", "lshr", "ashr", "and",
           "or", "xor", "fadd", "fsub", "fmul", "fdiv", "frem"}
FLAGS = {"nuw", "nsw", "exact", "disjoint", "inbounds", "nneg", "samesign", "nusw", "fast",
         "nnan", "ninf", "nsz", "arcp", "contract", "afn", "reassoc"}
PARAM_ATTRS = {"noundef", "signext", "zeroext", "nonnull", "nocapture", "readonly", "writeonly",
               "returned", "noalias", "inreg", "immarg", "nofree", "byval", "sret", "align",
               "dereferenceable", "dereferenceable_or_null", "range", "noext", "writable",
               "dead_on_unwind", "initializes", "captures", "readnone", "nest", "swiftself", "allocalign", "allocptr", "nofpclass"}


class P:
    def __init__(self, toks, mod):
        self.t, self.i, self.mod = toks, 0, mod

    def peek(self, k=0):
        j = self.i + k
        return self.t[j] if j < len(self.t) else (None, None)

    def next(self):
        tok = self.t[self.i]
        self.i += 1
        return tok

    def eat(self, text):
        if self.peek()[1] == text:
            self.i += 1
            return True
        return False

    def expect(self, text):
        k, v = self.next()
        if v != text:
            raise SyntaxError("expected %r, got %r" % (text, v))

    def at_end(self):
        return self.i >= len(self.t)

    # types
    def ty(self):
        k, v = self.next()
        if k == "word":
            if re.match(r"i\d+$", v):
                t = ity(int(v[1:]))
            elif v == "ptr":
                t = PTR
            elif v == "void":
                t = VOID
            elif v == "label":
                t = LABEL
            elif v == "metadata":
                t = META
            elif v == "float":
                t = FLOAT
            elif v == "double":
                t = DOUBLE
            elif v == "opaque":
                t = Ty("struct", fields=[], name="opaque")
            else:
                raise SyntaxError("unknown type %r" % v)
        elif k == "local":
            name = v[1:]
            t = self.mod.types.get(name)
            if t is None:
                t = self.mod.types[name] = Ty("struct", name=name, fields=None)
        elif v == "[":
            n = int(self.next()[1])
            self.expect("x")
            el = self.ty()
            self.expect("]")
            t = Ty("array", n=n, elem=el)
        elif v == "{":
            t = Ty("struct", fields=self.fieldlist("}"))
        elif v == "<":
            self.expect("{")
            t = Ty("struct", fields=self.fieldlist("}"), packed=True)
            self.expect(">")
        else:
            raise SyntaxError("bad type token %r" % v)
        while self.peek()[1] == "(" and self.function_type_follows():
            self.next()
            params, vararg = [], False
            while not self.eat(")"):
                if self.eat("..."):
                    vararg = True
                else:
                    params.append(self.ty())
                self.eat(",")
            t = Ty("func", ret=t, params=params, vararg=vararg)
        while self.eat("*"):
            t = PTR
        return t

    def function_type_follows(self):
        # '(' after a type starts a function type only if a type or ... or ) follows
        k, v = self.peek(1)
        return v in (")", "...") or (k == "word" and (re.match(r"i\d+$", v) or v in ("ptr", "void", "float", "double"))) or k == "local" or v in ("[", "{")

    def fieldlist(self, close):
        fields = []
        while not self.eat(close):
            fields.append(self.ty())
            self.eat(",")
        return fields

    def skip_attrs(self):
        """Skip parameter attributes; return 'S' or 'Z' if signext or zeroext was among them."""
        ext = None
        while True:
            k, v = self.peek()
            if v in PARAM_ATTRS:
                if v == "signext":
                    ext = "S"
                elif v == "zeroext":
                    ext = "Z"
                self.next()
                if self.peek()[1] == "(":
                    depth = 0
                    while True:
                        k2, v2 = self.next()
                        if v2 == "(":
                            depth += 1
                        elif v2 == ")":
                            depth -= 1
                            if depth == 0:
                                break
                elif v == "align":
                    pass
                if v == "align" and self.peek()[0] == "num":
                    self.next()
            else:
                return ext

    # values
    def value(self, ty):
        k, v = self.next()
        if k == "local":
            return Val("ssa", ty, name=v)
        if k == "num":
            if ty.kind in ("float", "double"):
                return Val("fconst", ty, value=v)
            n = int(v, 0)
            return Val("int", ty, value=n)
        if k == "global":
            return Val("global", ty, name=v[1:])
        if k == "word":
            if v in ("true", "false"):
                return Val("int", ty, value=1 if v == "true" else 0)
            if v == "null":
                return Val("null", ty)
            if v in ("undef", "poison"):
                return Val("undef", ty)
            if v == "zeroinitializer":
                return Val("zero", ty)
            if v == "getelementptr":
                return self.cexpr_gep(ty)
            if v in CAST_OPS:
                self.expect("(")
                st = self.ty()
                inner = self.value(st)
                self.expect("to")
                dt = self.ty()
                self.expect(")")
                if v in ("ptrtoint", "inttoptr", "bitcast") and inner.kind in ("global", "null", "int"):
                    r = Val(inner.kind, dt, name=inner.name, value=inner.value, off=inner.off)
                    return r
                raise SyntaxError("constant cast %s of %r" % (v, inner))
            if v in BIN_OPS or v == "icmp":
                raise SyntaxError("constant expression %s" % v)
        if k == "str":
            return Val("str", ty, name=v)
        if v == "{" or v == "[" or v == "<":
            # aggregate constants appear only in global initialisers, which the encoder ignores
            raise SyntaxError("aggregate constant operand")
        raise SyntaxError("bad value %r %r" % (k, v))

    def cexpr_gep(self, _ty):
        while self.peek()[1] in FLAGS:
            self.next()
        self.expect("(")
        src = self.ty()
        self.expect(",")
        bt = self.ty()
        base = self.value(bt)
        idx = []
        while self.eat(","):
            while self.peek()[1] in FLAGS or self.peek()[1] == "inrange":
                self.next()
            it = self.ty()
            iv = self.value(it)
            idx.append(iv)
        self.expect(")")
        if base.kind != "global" or any(i.kind != "int" for i in idx):
            raise SyntaxError("non-constant gep constant expression")
        off = gep_offset(self.mod.layout, src, [i.value for i in idx])
        return Val("global", PTR, name=base.name, off=base.off + off)

    def typed_value(self):
        t = self.ty()
        ext = self.skip_attrs()
        v = self.value(t)
        v.ext = ext
        return v


def gep_offset(layout, src, idx):
    """Byte offset of a GEP with constant indices."""
    off = idx[0] * layout.size(src)
    t = src
    for i in idx[1:]:
        if t.kind == "struct":
            off += layout.field_offset(t, i)
            t = t.fields[i]
        elif t.kind == "array":
            off += i * layout.size(t.elem)
            t = t.elem
        else:
            raise SyntaxError("gep into %r" % t)
    return off


def resolve_struct(mod, t):
    if t.kind == "struct" and t.fields is None:
        r = mod.types.get(t.name)
        if r is None or r.fields is None:
            raise SyntaxError("opaque struct %s" % t.name)
        return r
    return t


def parse_meta_line(mod, line):
    m = re.match(r"!(\d+) = (?:distinct )?!\{(.*)\}\s*$", line)
    if not m:
        return
    items = []
    for part in re.findall(r'!"[^"]*"|!\d+|i\d+ -?\d+|null', m.group(2)):
        if part.startswith('!"'):
            items.append(part[2:-1])
        elif part.startswith("!"):
            items.append(int(part[1:]))
        elif part == "null":
            items.append(None)
        else:
            items.append(int(part.split()[1]))
    mod.meta[int(m.group(1))] = items


def parse_inst(p, mod):
    dest = None
    if p.peek()[0] == "local" and p.peek(1)[1] == "=":
        dest = p.next()[1]
        p.next()
    while p.peek()[1] in ("tail", "musttail", "notail"):
        p.next()
    op = p.next()[1]
    if op in BIN_OPS:
        while p.peek()[1] in FLAGS:
            p.next()
        t = p.ty()
        a = p.value(t)
        p.expect(",")
        b = p.value(t)
        return Inst(op, dest, t, [a, b])
    if op in ("icmp", "fcmp"):
        while p.peek()[1] in FLAGS:
            p.next()
        pred = p.next()[1]
        t = p.ty()
        a = p.value(t)
        p.expect(",")
        b = p.value(t)
        return Inst(op, dest, ity(1), [a, b], pred=pred, opty=t)
    if op in CAST_OPS or op == "freeze":
        while p.peek()[1] in FLAGS:
            p.next()
        st = p.ty()
        v = p.value(st)
        if op == "freeze":
            return Inst("freeze", dest, st, [v])
        p.expect("to")
        dt = p.ty()
        return Inst(op, dest, dt, [v], srcty=st)
    if op == "select":
        c = p.typed_value()
        p.expect(",")
        a = p.typed_value()
        p.expect(",")
        b = p.typed_value()
        return Inst("select", dest, a.ty, [c, a, b])
    if op == "load":
        vol = p.eat("volatile")
        t = p.ty()
        p.expect(",")
        ptr = p.typed_value()
        return Inst("load", dest, t, [ptr], volatile=vol)
    if op == "store":
        vol = p.eat("volatile")
        v = p.typed_value()
        p.expect(",")
        ptr = p.typed_value()
        return Inst("store", None, v.ty, [v, ptr], volatile=vol)
    if op == "getelementptr":
        while p.peek()[1] in FLAGS:
            p.next()
        src = p.ty()
        p.expect(",")
        base = p.typed_value()
        idx = []
        while p.peek()[1] == "," and p.peek(1)[1] != "align" and p.peek(1)[0] != "meta":
            p.next()
            while p.peek()[1] in FLAGS:
                p.next()
            idx.append(p.typed_value())
        return Inst("gep", dest, PTR, [base] + idx, srcty=src)
    if op == "phi":
        t = p.ty()
        inc = []
        while True:
            p.expect("[")
            v = p.value(t)
            p.expect(",")
            lab = p.next()[1]
            p.expect("]")
            inc.append((v, lab))
            if not p.eat(","):
                break
            if p.peek()[1] != "[":
                p.i -= 1
                break
        return Inst("phi", dest, t, [v for v, _ in inc], labels=[l for _, l in inc])
    if op == "br":
        if p.peek()[1] == "label":
            p.next()
            return Inst("br", None, VOID, [], labels=[p.next()[1]])
        c = p.typed_value()
        p.expect(",")
        p.expect("label")
        a = p.next()[1]
        p.expect(",")
        p.expect("label")
        b = p.next()[1]
        return Inst("condbr", None, VOID, [c], labels=[a, b])
    if op == "switch":
        v = p.typed_value()
        p.expect(",")
        p.expect("label")
        default = p.next()[1]
        p.expect("[")
        cases = []
        while not p.eat("]"):
            ct = p.ty()
            cv = p.value(ct)
            p.expect(",")
            p.expect("label")
            cases.append((cv.value, p.next()[1]))
        return Inst("switch", None, VOID, [v], default=default, cases=cases)
    if op == "ret":
        if p.peek()[1] == "void":
            p.next()
            return Inst("ret", None, VOID, [])
        v = p.typed_value()
        return Inst("ret", None, v.ty, [v])
    if op == "unreachable":
        return Inst("unreachable", None, VOID, [])
    if op == "alloca":
        t = p.ty()
        count = 1
        if p.peek()[1] == "," and p.peek(1)[1] != "align":
            p.next()
            cv = p.typed_value()
            count = cv.value
        return Inst("alloca", dest, PTR, [], allocty=t, count=count)
    if op == "call":
        retext = None
        while p.peek()[0] == "word" and p.peek()[1] not in ("void", "ptr", "float", "double") and not re.match(r"i\d+$", p.peek()[1]):
            w = p.next()[1]
            if w == "signext":
                retext = "S"
            elif w == "zeroext":
                retext = "Z"
        rt = p.ty()
        fnty = None
        if rt.kind == "func":
            fnty, rt = rt, rt.ret
        else:
            p.skip_attrs()
        k, callee = p.next()
        p.expect("(")
        args = []
        while not p.eat(")"):
            if p.peek()[1] == "metadata":
                # llvm.dbg and friends: dropped by the caller
                depth = 0
                while True:
                    k2, v2 = p.next()
                    if v2 in "([{":
                        depth += 1
                    elif v2 in ")]}":
                        if depth == 0:
                            p.i -= 1
                            break
                        depth -= 1
                    elif v2 == "," and depth == 0:
                        p.i -= 1
                        break
            else:
                args.append(p.typed_value())
            p.eat(",")
        if k == "global":
            return Inst("call", dest, rt, args, callee=callee[1:], fnty=fnty, retext=retext)
        return Inst("icall", dest, rt, [Val("ssa", PTR, name=callee)] + args, fnty=fnty,
                    retext=retext)
    raise SyntaxError("unknown instruction %r" % op)


def parse_inst_line(line, mod):
    body = line
    tbaa = None
    m = re.search(r"!tbaa !(\d+)", body)
    if m:
        tbaa = int(m.group(1))
    # attachments and alignment are not operands
    body = re.split(r",\s*!", body)[0]
    body = re.sub(r",\s*align \d+\s*$", "", body)
    body = re.sub(r"\s#\d+\s*$", "", body)
    p = P(tokenize(body), mod)
    ins = parse_inst(p, mod)
    ins.attrs["tbaa"] = tbaa
    ins.line = line.strip()
    return ins


def parse_module(path):
    mod = Module(path)
    lines = open(path).read().split("\n")
    # pass 1: datalayout, types, metadata
    for ln in lines:
        if ln.startswith("target datalayout"):
            mod.layout = Layout(ln.split('"')[1])
        elif ln.startswith("!") and " = " in ln:
            parse_meta_line(mod, ln)
    for ln in lines:
        m = re.match(r'%("[^"]*"|[-\w.$]+) = type (.*)$', ln)
        if m:
            name = m.group(1)
            p = P(tokenize(m.group(2)), mod)
            t = p.ty()
            old = mod.types.get(name)
            if old is not None and old.fields is None:
                old.fields, old.packed = t.fields, t.packed
            else:
                t.name = name
                mod.types[name] = t
    # pass 2: globals, declarations, functions
    i = 0
    fn = None
    pending = ""
    while i < len(lines):
        ln = lines[i]
        i += 1
        if fn is None:
            if ln.startswith("@"):
                m = re.match(r'@("[^"]*"|[-\w.$]+) = (.*)$', ln)
                name, rest = m.group(1), m.group(2)
                words = rest.split()
                external = "external" in words[:4] or "extern_weak" in words[:4]
                const = " constant " in " " + rest + " "
                k = [w for w in ("global", "constant") if w in words]
                kw = k[0]
                tytext = rest.split(" " + kw + " ", 1)[1] if (" " + kw + " ") in rest else rest[len(kw) + 1:]
                p = P(tokenize(tytext.split(", align")[0].split(", section")[0]), mod)
                t = p.ty()
                init = None if external else tytext
                g = Global(name, t, const, external, init)
                g.local = "private" in words[:4] or "internal" in words[:4]
                mod.globals[name] = g
            elif ln.startswith("declare"):
                m = re.search(r'@("[^"]*"|[-\w.$]+)\(', ln)
                mod.declares[m.group(1)] = ln
            elif ln.startswith("define"):
                m = re.search(r'@("[^"]*"|[-\w.$]+)\((.*)\)[^)]*\{\s*$', ln)
                name, plist = m.group(1), m.group(2)
                pre = ln[:m.start()].split()
                params, vararg = [], False
                p = P(tokenize(plist), mod)
                while not p.at_end():
                    if p.eat("..."):
                        vararg = True
                        continue
                    t = p.ty()
                    ext = p.skip_attrs()
                    pname = p.next()[1]
                    params.append((pname, t, ext))
                    p.eat(",")
                rp = P(tokenize(" ".join(pre[1:])), mod)
                rt = None
                while not rp.at_end():
                    k, v = rp.peek()
                    if v in ("void", "ptr") or re.match(r"i\d+$", v or ""):
                        rt = rp.ty()
                    else:
                        rp.next()
                fn = Function(name, rt, params, vararg)
                fn.internal = "internal" in pre or "private" in pre
                fn.retext = "S" if "signext" in pre else "Z" if "zeroext" in pre else None
                fn.module = mod
                first = params and None
                cur = Block("entry%d" % len(params))
                # the entry block is named after the first unused number
                cur.name = str(len(params))
                fn.blocks.append(cur)
            continue
        if ln.startswith("}"):
            finish_function(fn)
            mod.functions.append(fn)
            fn = None
            continue
        s = ln.strip()
        if not s or s.startswith(";"):
            continue
        m = re.match(r'("[^"]*"|[-\w.$]+):', s)
        if m and not s.startswith("%"):
            name = m.group(1)
            if fn.blocks and not fn.blocks[-1].insts and len(fn.blocks) == 1:
                fn.blocks[-1].name = name
            else:
                fn.blocks.append(Block(name))
            continue
        if s.startswith("switch ") or " = switch " in s:
            while "]" not in s:
                s += " " + lines[i].strip()
                i += 1
        ins = parse_inst_line(s, mod)
        if ins.op == "call" and (ins.attrs["callee"].startswith("llvm.lifetime")
                                 or ins.attrs["callee"].startswith("llvm.dbg")
                                 or ins.attrs["callee"] in ("llvm.assume",)):
            continue
        b = fn.blocks[-1]
        ins.block = b
        b.insts.append(ins)
    return mod


def finish_function(fn):
    fn.bymap = {b.name: b for b in fn.blocks}
    for b in fn.blocks:
        t = b.insts[-1]
        if t.op == "br" or t.op == "condbr":
            b.succs = list(t.attrs["labels"])
        elif t.op == "switch":
            seen = [t.attrs["default"]]
            for _, l in t.attrs["cases"]:
                if l not in seen:
                    seen.append(l)
            b.succs = seen
        elif t.op in ("ret", "unreachable"):
            b.succs = []
        else:
            raise SyntaxError("%s: block %s ends in %s" % (fn.name, b.name, t.op))
        b.succs = [s.lstrip("%") for s in b.succs]
    for b in fn.blocks:
        for s in b.succs:
            fn.bymap[s].preds.append(b.name)
    for b in fn.blocks:
        for ins in b.insts:
            if ins.op == "phi":
                ins.attrs["labels"] = [l.lstrip("%") for l in ins.attrs["labels"]]
            if ins.op in ("br", "condbr"):
                ins.attrs["labels"] = [l.lstrip("%") for l in ins.attrs["labels"]]
            if ins.op == "switch":
                ins.attrs["default"] = ins.attrs["default"].lstrip("%")
                ins.attrs["cases"] = [(v, l.lstrip("%")) for v, l in ins.attrs["cases"]]


def tbaa_base(mod, tag):
    """(base type name, access type name, offset) of a TBAA access tag, or None."""
    if tag is None:
        return None
    node = mod.meta.get(tag)
    if not node or len(node) < 3:
        return None
    base, acc, off = node[0], node[1], node[2]
    bn = mod.meta.get(base, [None])[0]
    an = mod.meta.get(acc, [None])[0]
    return bn, an, off
