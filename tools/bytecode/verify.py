"""The verifier: reads a function's bytes back through the opcode map alone and checks them.

Checked on every path through the function, from the bytes (not from the encoder's own
structures):
  - every opcode is in the map and every instruction lies inside the function;
  - every branch and switch target is the start of an instruction;
  - the stack: never popped below empty, the kinds popped ('w' one cell, 'l' two, 'q' four)
    are the kinds pushed, the same stack on every edge into an instruction, empty at returns;
  - frame cells: every LDL/STL/TEE names cells inside the frame; LEA inside frame memory;
  - calls: the directory's signature (argument cells, result kind) for CALL and CALLV, and
    the returns of each function match its own directory entry;
  - nothing in the function is unreachable.
"""
from isa import OPS, TERMINATORS, BRANCHES, CELLS
import asm

KINDCH = {0: "", 1: "w", 2: "l", 4: "q"}


class VerifyError(Exception):
    pass


def parse_header(b):
    loc, fr = b[0], b[1]
    if fr == 255:
        return loc, (b[2] | b[3] << 8) * 2, 4
    return loc, fr * 2, 2


def verify(name, b, omap, directory, fnnames):
    """directory: name -> (argument cells, variadic, result kind ''/'w'/'l'/'q')."""
    if name not in directory:
        raise VerifyError("%s: not in the directory" % name)
    nparam, variadic, rk = directory[name]
    loc, frame, hlen = parse_header(b)
    ncells = nparam + loc
    ins = asm.decode(b, omap, hlen)
    # the second half of a two-instruction form has a negative offset: not a branch target
    at = {x[0]: n for n, x in enumerate(ins) if x[0] >= 0}
    if ins and ins[-1][1] != len(b):
        raise VerifyError("%s: decoding ran past the end" % name)
    state = {0: ()}
    work = [0]
    seen = set()
    def flow(n, stack):
        if n >= len(ins):
            raise VerifyError("%s: falls off the end" % name)
        if n in state:
            if state[n] != stack:
                raise VerifyError("%s: stacks differ at %d: %r vs %r" % (name, ins[n][0], state[n], stack))
            return
        state[n] = stack
        work.append(n)
    def target(end, d):
        t = end + d
        if t not in at:
            raise VerifyError("%s: branch to %d is not an instruction" % (name, t))
        return at[t]
    while work:
        n = work.pop()
        if n in seen:
            continue
        seen.add(n)
        off, end, f, vals, extra = ins[n]
        op = f.op
        kinds, pops, pushes = OPS[op]
        stack = list(state[n])
        ops = dict(zip(kinds, vals))
        # stack effect
        if op in ("CALL", "CALLV"):
            idx = vals[0]
            if idx >= len(fnnames):
                raise VerifyError("%s: call to directory entry %d" % (name, idx))
            callee = fnnames[idx]
            if callee not in directory:
                raise VerifyError("%s: %s has no signature" % (name, callee))
            cn, cv, crk = directory[callee]
            if op == "CALLV" and not cv:
                raise VerifyError("%s: variadic call to %s" % (name, callee))
            if op == "CALL" and cv:
                raise VerifyError("%s: plain call to variadic %s" % (name, callee))
            cells = cn + (vals[1] if op == "CALLV" else 0)
            pop_cells(stack, cells, name, off)
            if crk:
                stack.append(crk)
        elif op == "CALLI":
            pop_kind(stack, "w", name, off)
            pop_cells(stack, vals[0], name, off)
            if vals[1] not in KINDCH:
                raise VerifyError("%s: bad result kind" % name)
            if KINDCH[vals[1]]:
                stack.append(KINDCH[vals[1]])
        else:
            for k in reversed(pops):
                pop_kind(stack, k, name, off)
            for k in pushes:
                stack.append(k)
        # operands
        for k, v in zip(kinds, vals):
            if k == "slot":
                width = 4 if op.endswith("4") else 2 if op.endswith("2") else 1
                if v + width > ncells:
                    raise VerifyError("%s: %s %d outside %d cells" % (name, op, v, ncells))
            if k == "sp" and not 0 <= v <= 8:
                raise VerifyError("%s: space %d" % (name, v))
        if op == "LEA" and vals[0] >= max(frame, 1):
            raise VerifyError("%s: LEA %d outside %d bytes" % (name, vals[0], frame))
        if op in ("RET", "RETW", "RET2", "RET4"):
            want = {"RET": "", "RETW": "w", "RET2": "l", "RET4": "q"}[op]
            if want != rk:
                raise VerifyError("%s: %s in a function returning %r" % (name, op, rk))
            if stack:
                raise VerifyError("%s: %d values left at return" % (name, len(stack)))
            continue
        if op == "TRAP":
            continue
        st = tuple(stack)
        if op in BRANCHES:
            flow(target(end, vals[-1]), st)
            if op != "BR":
                flow(n + 1, st)
            continue
        if op in ("SWITCH", "SWITCH2"):
            cases, d = extra
            flow(target(end, d), st)
            for k, t in cases:
                flow(target(end, t), st)
            continue
        flow(n + 1, st)
    if len(seen) != len(ins):
        raise VerifyError("%s: %d of %d instructions unreachable" % (name, len(ins) - len(seen), len(ins)))
    return len(ins)


def pop_kind(stack, k, name, off):
    if not stack:
        raise VerifyError("%s: pop from an empty stack at %d" % (name, off))
    top = stack.pop()
    if top != k:
        raise VerifyError("%s: popped %s, wanted %s at %d" % (name, top, k, off))


def pop_cells(stack, cells, name, off):
    while cells > 0:
        if not stack:
            raise VerifyError("%s: arguments missing at %d" % (name, off))
        cells -= CELLS[stack.pop()]
    if cells < 0:
        raise VerifyError("%s: arguments split a value at %d" % (name, off))
