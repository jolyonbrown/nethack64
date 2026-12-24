#!/usr/bin/env python3
"""Size-only model of a NetHack-specific bytecode (panel experiment 3, docs/FOOTPRINT-PANEL.md).

Reads LLVM IR that clang made from port/'s C for a 16-bit target (tools/measure/bytecode_ir.sh)
and counts the bytes each function would take in a compact stack bytecode, then sets that
against what the same functions take as native 6502 code in a linked build's map.  Nothing is
executed and nothing is generated: the question is only whether a bytecode could be dense
enough to be worth building (Opus 5.6's rule: at or under 0.45 of native it is; over 0.55 not).

The encoding being modelled, one stack of 16-bit cells (32-bit values take two):
  locals and arguments   LDL/STL/TEE n: 1 byte for the 16 busiest slots, 2 bytes otherwise
  constants              -1..14: 1 byte; 8-bit: 2; 16-bit: 3; 32-bit: 5
  globals                LDG/STG addr, address constants (strings too): 3 bytes
  memory                 LD/ST through the stack: 1; at a constant field offset: 2
  arithmetic, compares   1 byte; a compare feeding the next branch fuses into it
  branches               2 bytes (8-bit displacement), 3 when the target is too far;
                         a jump to the next block is free
  calls                  3 bytes, 2 for the 256 most-called functions; indirect 2
  switch                 3 + 4 a case
  phi                    a push and a store at the end of each predecessor
  function header        2 bytes
The far translation, bank calls and string-argument copies are the interpreter's business,
so they cost nothing here; that is the point of the design.

Values used once, later in the same block, stay on the stack when the stack order allows it
(a small simulation, with SWAP for two-operand mismatches); everything else goes to a slot.
--optimistic lets every single-use value in its block ride the stack, a lower bound.
"""
import argparse, collections, glob, json, os, re, sys

TOKEN = re.compile(r'%[-\w.$]+|@[-\w.$]+|"[^"]*"|c"[^"]*"|[-\w.$]+|[(),\[\]{}*=<>]')
INT = re.compile(r'^-?\d+$')
DEF = re.compile(r'^define\b.*?@([-\w.$]+)\((.*)\)[^{]*\{')
LABEL = re.compile(r'^([-\w.$]+):')
FREE_INTRINSICS = ("llvm.lifetime", "llvm.dbg", "llvm.assume", "llvm.experimental.noalias")
OP_INTRINSICS = ("llvm.umin", "llvm.umax", "llvm.smin", "llvm.smax", "llvm.abs", "llvm.fshl",
                 "llvm.fshr", "llvm.bswap", "llvm.ctpop", "llvm.ctlz", "llvm.cttz", "llvm.usub.sat",
                 "llvm.uadd.sat", "llvm.ssub.sat", "llvm.sadd.sat")
COMMUTATIVE = {"add", "mul", "and", "or", "xor"}


def const_cost(tok, wide=False):
    if tok in ("null", "false", "true", "undef", "poison", "zeroinitializer"):
        return 1
    v = int(tok)
    if wide and not -32768 <= v <= 65535:
        return 5
    if -1 <= v <= 14:
        return 1
    if -128 <= v <= 255:
        return 2
    return 3


class Inst:
    __slots__ = ("op", "dest", "text", "uses", "consts", "globals", "labels", "ty", "callee",
                 "nargs", "block", "idx", "attrs")

    def __init__(self):
        self.uses, self.consts, self.globals, self.labels = [], [], [], []
        self.callee, self.nargs, self.attrs, self.ty = None, 0, {}, ""


def split_top(s):
    """Split at top-level commas (not inside () [] {} <>)."""
    out, depth, cur = [], 0, []
    for ch in s:
        if ch in "([{<":
            depth += 1
        elif ch in ")]}>":
            depth -= 1
        if ch == "," and depth == 0:
            out.append("".join(cur)); cur = []
        else:
            cur.append(ch)
    if cur:
        out.append("".join(cur))
    return [x.strip() for x in out]


def operand(tok_text):
    """Classify one operand ('i16 %5', 'ptr @u', 'i16 3', 'ptr getelementptr (...)')."""
    t = tok_text.strip()
    t = re.sub(r'\b(noundef|signext|zeroext|nonnull|nocapture|readonly|writeonly|align \d+|'
               r'dereferenceable(_or_null)?\(\d+\)|immarg|returned|noalias|inreg)\b', '', t).strip()
    if "getelementptr" in t or "bitcast" in t or "ptrtoint" in t or "inttoptr" in t:
        g = re.search(r'@([-\w.$]+)', t)
        return ("global", g.group(1) if g else "?")
    parts = t.split()
    if not parts:
        return ("none", None)
    last = parts[-1]
    if last.startswith("%"):
        return ("ssa", last)
    if last.startswith("@"):
        return ("global", last[1:])
    if INT.match(last) or last in ("null", "true", "false", "undef", "poison", "zeroinitializer"):
        return ("const", last)
    return ("none", last)


def parse_inst(line):
    ins = Inst()
    body = line.split(", !")[0]
    body = re.sub(r',\s*align \d+', '', body)
    m = re.match(r'(%[-\w.$]+)\s*=\s*(.*)', body)
    if m:
        ins.dest, body = m.group(1), m.group(2)
    else:
        ins.dest = None
    body = re.sub(r'^(tail |musttail |notail )', '', body)
    words = body.split()
    op = words[0]
    if op in ("fneg",):
        op = "fneg"
    ins.op, ins.text = op, body
    rest = body[len(op):].strip()
    def add(kind_val):
        k, v = kind_val
        if k == "ssa":
            ins.uses.append(v)
        elif k == "const":
            ins.consts.append(v)
        elif k == "global":
            ins.globals.append(v)
    if op in ("add", "sub", "mul", "udiv", "sdiv", "urem", "srem", "shl", "lshr", "ashr", "and",
              "or", "xor", "icmp", "fcmp", "fadd", "fsub", "fmul", "fdiv", "frem"):
        rest = re.sub(r'^(nuw |nsw |exact |disjoint |samesign )+', '', rest)
        if op in ("icmp", "fcmp"):
            pred, rest = rest.split(None, 1)
            ins.attrs["pred"] = pred
        ty, rest = rest.split(None, 1)
        ins.ty = ty
        for p in split_top(rest):
            add(operand(ty + " " + p))
    elif op in ("load",):
        ty, rest = [x.strip() for x in rest.split(",", 1)]
        ins.ty = ty.replace("volatile ", "")
        ins.attrs["ptr"] = operand(rest)[0]
        add(operand(rest))
    elif op == "store":
        ps = split_top(rest.replace("volatile ", ""))
        ins.ty = ps[0].split()[0]
        ins.attrs["val"], ins.attrs["ptr"] = operand(ps[0])[0], operand(ps[1])[0]
        add(operand(ps[0])); add(operand(ps[1]))
    elif op == "getelementptr":
        rest = re.sub(r'^(inbounds |nuw |nusw )+', '', rest)
        ps = split_top(rest)
        ins.ty = ps[0]
        base = operand(ps[1])
        add(base)
        consts, dyn = [], 0
        for p in ps[2:]:
            k, v = operand(p)
            if k == "const":
                consts.append(v)
            elif k == "ssa":
                ins.uses.append(v); dyn += 1
        ins.attrs["dyn"] = dyn
        ins.attrs["const_idx"] = consts
    elif op in ("zext", "sext", "trunc", "bitcast", "ptrtoint", "inttoptr", "fptosi", "sitofp",
                "fptoui", "uitofp", "fpext", "fptrunc", "addrspacecast", "freeze"):
        m2 = re.match(r'(.*?)\s+to\s+(\S+)', rest)
        src = m2.group(1) if m2 else rest
        ins.ty = src.split()[0]
        ins.attrs["to"] = m2.group(2) if m2 else ""
        add(operand(src))
    elif op == "select":
        for p in split_top(rest):
            add(operand(p))
        ins.ty = split_top(rest)[1].split()[0]
    elif op == "phi":
        ty, rest = rest.split(None, 1)
        ins.ty = ty
        inc = []
        for grp in split_top(rest):
            grp = grp.strip()
            if grp.startswith("[") and grp.endswith("]"):
                parts = split_top(grp[1:-1])
                if len(parts) == 2:
                    inc.append((operand(ty + " " + parts[0]), parts[1].strip().lstrip("%")))
        ins.attrs["incoming"] = inc
    elif op == "br":
        ps = split_top(rest)
        if len(ps) == 1:
            ins.labels = [ps[0].split()[-1][1:]]
        else:
            add(operand(ps[0]))
            ins.labels = [ps[1].split()[-1][1:], ps[2].split()[-1][1:]]
    elif op == "ret":
        if rest != "void":
            add(operand(rest))
    elif op == "call" or op == "invoke":
        m2 = re.search(r'(@[-\w.$]+|%[-\w.$]+)\((.*)\)', rest)
        if m2:
            ins.callee = m2.group(1)
            args = split_top(m2.group(2)) if m2.group(2).strip() else []
            ins.nargs = len(args)
            for a in args:
                if "metadata" in a:
                    continue
                add(operand(a))
            if ins.callee.startswith("%"):
                ins.uses.append(ins.callee)
        ins.attrs["varargs"] = "..." in rest.split("@")[0] if "@" in rest else False
        ins.attrs["void"] = rest.split()[0] == "void" or rest.startswith("void ")
    elif op == "switch":
        ps = split_top(rest.split("[")[0])
        add(operand(ps[0]))
        ins.labels = [ps[1].split()[-1][1:]]
        cases = re.findall(r'(\S+)\s+(-?\d+),\s*label\s+%([-\w.$]+)', rest.split("[", 1)[1]
                           if "[" in rest else "")
        ins.attrs["cases"] = [(int(v), lab) for _, v, lab in cases]
        ins.labels += [lab for _, _, lab in cases]
    elif op in ("alloca",):
        ins.ty = rest.split(",")[0]
    elif op in ("unreachable",):
        pass
    elif op in ("extractvalue", "insertvalue", "va_arg", "atomicrmw", "cmpxchg", "fence",
                "landingpad", "resume", "indirectbr", "extractelement", "insertelement",
                "shufflevector"):
        for p in split_top(rest):
            add(operand(p))
    return ins


def parse_module(path):
    funcs, cur, pending = {}, None, ""
    with open(path) as f:
        for raw in f:
            line = raw.rstrip("\n")
            if cur is None:
                m = DEF.match(line)
                if m:
                    name = m.group(1)
                    params = [p for p in split_top(m.group(2)) if p and p != "..."]
                    cur = {"name": name, "blocks": [], "args": [], "file": os.path.basename(path)}
                    for p in params:
                        r = re.search(r'(%[-\w.$]+)\s*$', p)
                        cur["args"].append(r.group(1) if r else None)
                    cur["blocks"].append(["%entry", []])
                continue
            if line.startswith("}"):
                if not cur["blocks"][0][1]:
                    cur["blocks"].pop(0)
                funcs[cur["name"]] = cur
                cur = None
                continue
            s = line.strip()
            if not s or s.startswith(";"):
                continue
            if pending:
                s = pending + " " + s
                pending = ""
            if s.startswith("switch") and "]" not in s:
                pending = s
                continue
            lm = LABEL.match(s)
            if lm and not s.startswith("%"):
                if cur["blocks"] and cur["blocks"][-1][0] == "%entry" and not cur["blocks"][-1][1]:
                    cur["blocks"].pop()
                cur["blocks"].append(["%" + lm.group(1), []])
                continue
            cur["blocks"][-1][1].append(parse_inst(s))
    for fn in funcs.values():
        if fn["blocks"] and fn["blocks"][0][0] == "%entry":
            # clang numbers the entry block after the arguments
            fn["blocks"][0][0] = "%" + str(len(fn["args"]))
    return funcs


def wide(ty):
    return ty in ("i32", "i64", "float", "double")


def model_function(fn, hot_callees, optimistic=False, listing=False):
    blocks = fn["blocks"]
    order = [b[0] for b in blocks]
    pos = {lab: i for i, lab in enumerate(order)}
    defblock, uses, defs = {}, collections.Counter(), {}
    for bi, (lab, insts) in enumerate(blocks):
        for ii, ins in enumerate(insts):
            ins.block, ins.idx = bi, ii
            if ins.dest:
                defblock[ins.dest] = bi
                defs[ins.dest] = ins
            for u in ins.uses:
                uses[u] += 1
            if ins.op == "phi":
                for (k, v), _ in ins.attrs["incoming"]:
                    if k == "ssa":
                        uses[v] += 1
    use_block = {}
    for bi, (lab, insts) in enumerate(blocks):
        for ins in insts:
            for u in ins.uses:
                use_block.setdefault(u, set()).add(bi)
            if ins.op == "phi":
                for (k, v), plab in ins.attrs["incoming"]:
                    if k == "ssa":
                        use_block.setdefault(v, set()).add(-1)  # used at a predecessor's end
    allocas = {ins.dest for _, insts in blocks for ins in insts if ins.op == "alloca"}

    # Instructions that cost nothing: casts that are no-ops on a 16-bit cell, and constant-offset
    # GEPs folded into the load or store that uses them (LDF/STF off).  Their users are rewritten
    # to use the underlying value before any stack or slot decision is made.
    zero_br = set()     # compares with zero that become JZ/JNZ
    folded = set()      # compares fused into the branch after them
    alias = {}
    for _, insts in blocks:
        for ii, ins in enumerate(insts):
            if ins.op in ("zext", "trunc", "bitcast", "ptrtoint", "inttoptr", "freeze",
                          "addrspacecast") and len(ins.uses) == 1:
                if not (ins.op == "zext" and wide(ins.attrs.get("to", "")) and not wide(ins.ty)):
                    alias[ins.dest] = ins.uses[0]
            # a sign-extending byte load (LDBS) makes the sext free
            if ins.op == "sext" and len(ins.uses) == 1 and ins.uses[0] in defs \
                    and defs[ins.uses[0]].op == "load" and uses[ins.uses[0]] == 1 \
                    and not wide(ins.attrs.get("to", "")):
                alias[ins.dest] = ins.uses[0]
            if ins.op == "getelementptr" and uses[ins.dest] == 1 and ins.attrs["dyn"] == 0 \
                    and len(ins.uses) == 1 and not ins.globals:
                for j in insts[ii + 1:]:
                    if ins.dest in j.uses:
                        if j.op in ("load", "store") and j.attrs.get("ptr") == "ssa" \
                                and j.uses[-1] == ins.dest and j.uses.count(ins.dest) == 1:
                            alias[ins.dest] = ins.uses[0]
                            j.attrs["field"] = True
                        break
            if ins.op == "icmp" and uses[ins.dest] == 1 and ii + 1 < len(insts):
                nxt = insts[ii + 1]
                if nxt.op == "br" and nxt.uses == [ins.dest]:
                    folded.add(ins.dest)
                    if ins.attrs.get("pred") in ("eq", "ne") and set(ins.consts) & {"0", "null"}:
                        zero_br.add(ins.dest)

    def res(v):
        while v in alias:
            v = alias[v]
        return v
    uses, use_block = collections.Counter(), {}
    for bi, (lab, insts) in enumerate(blocks):
        for ins in insts:
            if ins.dest in alias:
                continue
            ins.uses = [res(u) for u in ins.uses]
            for u in ins.uses:
                uses[u] += 1
                use_block.setdefault(u, set()).add(bi)
            if ins.op == "phi":
                ins.attrs["incoming"] = [((k, res(v) if k == "ssa" else v), pl)
                                         for (k, v), pl in ins.attrs["incoming"]]
                for (k, v), _ in ins.attrs["incoming"]:
                    if k == "ssa":
                        uses[v] += 1
                        use_block.setdefault(v, set()).add(-1)  # used at a predecessor's end

    def stack_ok(v):
        if v in allocas or v in fn["args"] or v not in defs:
            return False
        if defs[v].op == "phi":
            return False
        return uses[v] == 1 and use_block.get(v) == {defblock[v]}

    # Slots: every value that is not stack-carried, phis, arguments.
    slot_refs = collections.Counter()
    cost = 2  # header
    spills = set()

    def push(v):
        nonlocal cost
        if v in allocas:
            cost += 2  # LEA slot
            return
        slot_refs[v] += 1

    def listed(insts):
        for ins in insts:
            c0, s0 = cost, sum(slot_refs.values())
            yield ins
            if listing:
                print(f"    {cost - c0:3d} +{sum(slot_refs.values()) - s0} slot  "
                      f"{(ins.dest + ' = ') if ins.dest else ''}{ins.text[:90]}")

    branch_sites = []  # (block index, target label, bytes so far placeholder)
    block_cost = []
    for bi, (lab, insts) in enumerate(blocks):
        start, slots_at_start = cost, sum(slot_refs.values())
        sim = []  # values on the simulated stack
        if listing:
            print(f"  {lab}:")
        for ins in listed(insts):
            if ins.op == "phi" or ins.op == "alloca":
                continue
            if ins.op == "call" and ins.callee and ins.callee[1:].startswith(FREE_INTRINSICS):
                continue
            if ins.dest in alias:
                continue
            # operands, in order; those on the simulated stack in order are free
            ops = list(ins.uses)
            if ins.op == "store":
                ops = ins.uses[:]  # value then pointer
            on_stack = [u for u in ops if u in sim]
            k = len(on_stack)
            ok = k > 0 and sim[-k:] == on_stack
            if not ok and k == 2 and sim[-2:] == on_stack[::-1]:
                ok = True
                if ins.op not in COMMUTATIVE and not (ins.op == "icmp" and ins.attrs.get("pred") in ("eq", "ne")):
                    cost += 1  # SWAP
            for u in ops:
                if u in sim:
                    if ok or optimistic:
                        sim.remove(u)
                        continue
                    sim.remove(u)
                    spills.add(u)
                    slot_refs[u] += 2  # TEE at the definition, LDL here
                    continue
                if u in defs and defs[u].dest in folded and defs[u].op == "icmp":
                    continue
                push(u)
            consts = ins.consts
            if ins.dest in zero_br:
                consts = list(consts); consts.remove("0" if "0" in consts else "null")
            for c in consts:
                if ins.op == "getelementptr":
                    break
                cost += const_cost(c, wide(ins.ty))
            op = ins.op
            g = ins.globals
            if op in ("load", "store"):
                p = ins.uses[-1] if ins.attrs.get("ptr") == "ssa" and ins.uses else None
                if ins.attrs.get("ptr") == "global":
                    cost += 3                   # LDG/STG addr
                elif p in allocas:
                    cost += 0                   # the LEA already charged; a frame access
                elif ins.attrs.get("field"):
                    cost += 2                   # LDF/STF off
                else:
                    cost += 1
                if op == "store" and ins.attrs.get("val") == "global":
                    cost += 3                   # an address constant stored
            elif op == "getelementptr":
                cost += 3 * len(g)
                cidx = ins.attrs["const_idx"]
                nonzero = [c for c in cidx if c not in ("0",)]
                if nonzero:
                    cost += 2
                cost += 2 * ins.attrs["dyn"]
            elif op in ("add", "sub", "mul", "udiv", "sdiv", "urem", "srem", "shl", "lshr",
                        "ashr", "and", "or", "xor", "icmp", "select", "fadd", "fsub", "fmul",
                        "fdiv", "fcmp", "frem", "fneg"):
                cost += (0 if ins.dest in folded else 1) + 3 * len(g)
            elif op in ("sext", "zext", "fptosi", "sitofp", "fptoui", "uitofp", "fpext", "fptrunc"):
                cost += 1 + 3 * len(g)
            elif op == "call":
                cal = ins.callee or ""
                cost += 3 * len(g) - (3 if cal.startswith("@") and cal[1:] in g else 0)
                if cal[1:].startswith(OP_INTRINSICS):
                    cost += 1
                elif cal.startswith("%"):
                    cost += 2
                else:
                    cost += 2 if cal[1:] in hot_callees else 3
                if ins.attrs.get("varargs"):
                    cost += 1
                if ins.dest and uses[ins.dest] == 0:
                    cost += 1  # DROP
            elif op == "ret":
                cost += 1 + 3 * len(g)
            elif op == "br":
                cost += 3 * len(g)
                if len(ins.labels) == 2:
                    # branch on the condition or its inverse, falling through when one target
                    # is the next block
                    t0, t1 = ins.labels
                    if pos.get("%" + t0, -1) == bi + 1:
                        t0, t1 = t1, t0
                    branch_sites.append((bi, t0, len(block_cost)))
                    cost += 2
                    if pos.get("%" + t1, -1) != bi + 1:
                        branch_sites.append((bi, t1, len(block_cost)))
                        cost += 2
                elif pos.get("%" + ins.labels[0], -1) != bi + 1:
                    branch_sites.append((bi, ins.labels[0], len(block_cost)))
                    cost += 2
            elif op == "switch":
                cost += 3 + 4 * len(ins.attrs["cases"])
            elif op == "unreachable":
                pass
            else:
                cost += 1 + 3 * len(g)
            if ins.dest and ins.dest not in folded:
                if stack_ok(ins.dest):
                    sim.append(ins.dest)
                elif uses[ins.dest] > 0 and not (op == "call" and uses[ins.dest] == 0):
                    slot_refs[ins.dest] += 1  # STL
        # phi moves at the end of this block for each successor's phis
        last = insts[-1] if insts else None
        if last is not None:
            for t in dict.fromkeys(last.labels):
                ti = pos.get("%" + t)
                if ti is None:
                    continue
                for pins in blocks[ti][1]:
                    if pins.op != "phi":
                        break
                    for (k, v), plab in pins.attrs["incoming"][:]:
                        if "%" + plab == lab:
                            if k == "ssa":
                                # a value whose only use is this phi is stored straight into
                                # the phi's slot (coalesced): its own STL already counted
                                if v != pins.dest and uses[v] > 1:
                                    slot_refs[v] += 1
                                    slot_refs[pins.dest] += 1
                            elif k == "const":
                                cost += const_cost(v, wide(pins.ty))
                                slot_refs[pins.dest] += 1
                            elif k == "global":
                                cost += 3
                                slot_refs[pins.dest] += 1
                            break  # repeated switch edges carry the same input once
        # block length for branch distances, slot accesses at a byte each
        block_cost.append(cost - start + sum(slot_refs.values()) - slots_at_start)
    # slot accesses: the 16 busiest at 1 byte, the rest at 2
    busiest = [n for _, n in sorted(((-c, v) for v, c in slot_refs.items()))]
    for i, v in enumerate(busiest):
        cost += slot_refs[v] * (1 if i < 16 else 2)
    # long branches: block offsets from the block costs
    offs, acc = [], 0
    for c in block_cost:
        offs.append(acc); acc += c
    longset = set()
    for _ in range(4):  # widening a branch can push others out of range
        grow = [0] * len(block_cost)
        for n, (bi, t, _) in enumerate(branch_sites):
            if n in longset:
                grow[bi] += 1
        offs, acc = [], 0
        for c, gr in zip(block_cost, grow):
            offs.append(acc); acc += c + gr
        new = {n for n, (bi, t, _) in enumerate(branch_sites)
               if pos.get("%" + t) is not None
               and not -128 <= offs[pos["%" + t]] - (offs[bi] + block_cost[bi] + grow[bi]) <= 127}
        if new <= longset:
            break
        longset |= new
    longb = len(longset)
    cost += longb
    if listing:
        print(f"  slots: {len(slot_refs)}, slot bytes {sum(slot_refs[v] * (1 if i < 16 else 2) for i, v in enumerate(busiest))}, long branches {longb}, total {cost}")
    return cost


def native_sizes(mappath):
    obj = re.compile(r"^(--|[0-9a-f]{2}):([0-9a-f]+) - ([0-9a-f]+) : (.*), NATIVE_CODE:(\S+)$")
    body = re.compile(r"^(\w+?)(?:__b\d+)?$")
    out = collections.Counter()
    with open(mappath) as f:
        for line in f:
            m = obj.match(line.strip())
            if not m:
                continue
            name = m.group(4)
            if re.search(r"__[tx]\d+$", name) or "@" in name or name.endswith("__invoke"):
                continue
            b = body.match(name)
            if not b:
                continue
            out[b.group(1)] += int(m.group(3), 16) - int(m.group(2), 16)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("irdir")
    ap.add_argument("--map", action="append", default=[], help="NAME=path/to/nethack.map")
    ap.add_argument("--optimistic", action="store_true")
    ap.add_argument("--json")
    ap.add_argument("--show", action="append", default=[])
    ap.add_argument("--list", action="append", default=[], help="print a function's costs")
    a = ap.parse_args()

    funcs = {}
    for p in sorted(glob.glob(os.path.join(a.irdir, "*.ll"))):
        for name, fn in parse_module(p).items():
            funcs.setdefault(name, []).append(fn)
    calls = collections.Counter()
    for fl in funcs.values():
        for fn in fl:
            for _, insts in fn["blocks"]:
                for ins in insts:
                    if ins.op == "call" and ins.callee and ins.callee.startswith("@"):
                        calls[ins.callee[1:]] += 1
    hot = {n for n, _ in calls.most_common(256)}
    bc = collections.Counter()
    byfile = collections.Counter()
    for name, fl in funcs.items():
        for fn in fl:
            if name in a.list:
                print(f"{name} ({fn['file']}):")
            c = model_function(fn, hot, a.optimistic, name in a.list)
            bc[name] += c
            byfile[fn["file"]] += c
    res = {"functions": len(bc), "bytecode_total": sum(bc.values()), "maps": {}}
    print(f"functions modelled: {len(bc)}, bytecode total: {sum(bc.values()):,}")
    for spec in a.map:
        label, path = spec.split("=", 1)
        nat = native_sizes(path)
        both = [n for n in bc if n in nat]
        nb, bb = sum(nat[n] for n in both), sum(bc[n] for n in both)
        only_ir = sum(bc[n] for n in bc if n not in nat)
        only_nat_names = [n for n in nat if n not in bc]
        ratios = sorted(bc[n] / nat[n] for n in both if nat[n] >= 64)
        med = ratios[len(ratios) // 2] if ratios else 0
        # Oscar64 inlines small helpers into their callers, so a matched function's native size
        # includes helpers the bytecode counts separately: the whole-game ratio is the fair one.
        whole = sum(bc.values()) / nb
        print(f"[{label}] whole game: bytecode {sum(bc.values()):,} / native {nb:,} = {whole:.3f}")
        print(f"[{label}] matched {len(both)} functions: native {nb:,}, bytecode {bb:,}, "
              f"matched-only ratio {bb / nb:.3f} (median per function >=64 B: {med:.3f}); "
              f"bytecode only (inlined in Oscar64 or renamed): {only_ir:,}; "
              f"native only: {len(only_nat_names)} names, {sum(nat[n] for n in only_nat_names):,}")
        res["maps"][label] = {"whole_game_ratio": round(whole, 4),
                              "matched": len(both), "native": nb, "bytecode": bb,
                              "ratio": round(bb / nb, 4), "median_ratio": round(med, 4),
                              "bytecode_only": only_ir,
                              "native_only": sum(nat[n] for n in only_nat_names),
                              "native_only_names": len(only_nat_names)}
        for n in a.show:
            print(f"  {n}: native {nat.get(n, 0):,} bytecode {bc.get(n, 0):,}")
        big = sorted(both, key=lambda n: -nat[n])[:15]
        res["maps"][label]["largest"] = [(n, nat[n], bc[n]) for n in big]
        for n in big:
            print(f"    {n:24s} native {nat[n]:6,}  bytecode {bc[n]:6,}  {bc[n] / nat[n]:.2f}")
    if a.json:
        res["by_file"] = dict(byfile)
        with open(a.json, "w") as f:
            json.dump(res, f, indent=1)


if __name__ == "__main__":
    main()
