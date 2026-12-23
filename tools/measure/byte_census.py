#!/usr/bin/env python3
"""byte_census.py - where the bytes of a linked banked build go (a measurement only).

usage: tools/measure/byte_census.py BUILD [--near DIR] [--compare MAP] [--json OUT]

BUILD is a whole-game build directory (tools/bank/build_c64.py: nethack.map, nethack.lbl,
nethack_ovN.prg). Every byte of the code banks (the map's nhbank_N sections) is put in one
class by the map: function bodies, the wrappers bankgen.py makes (caller wrappers f__tN,
result wrappers f__xN, shared-entry adapters f__invoke), Oscar64's proxies (@proxy), the
linker's bank-call stubs (@bankcall), literals (the map's anonymous data), named data and
free space. The bodies are then disassembled, and the far-data translations in them
counted: a call of a far runtime routine with the instruction that loads its argument
before it and the store that pins the page after it.

--near DIR: the per-file measurement with its maps kept (MEASURE_KEEP=1
tools/measure/measure_oscar64.py --config c64, MEASURE_OUT=DIR). Each function's size
there, compiled file by file with near pointers and no banking, is compared with its body
in the build, which says how much the whole-game build itself adds.

--compare MAP: the map of the same generated sources compiled with the far spaces' pragmas
(farspace, farsection, farchars, fardefault) commented out, which may fail to link (the data
does not fit; the map still places every code object): class by class and function by
function, what the far spaces cost.

FOOTPRINT-PANEL.md's experiment 1. Nothing here changes the game.
"""
import argparse
import collections
import glob
import hashlib
import json
import os
import re
import sys

BANK = 0x4000
CART_BANKS = 63          # banks 1-63 are on the EasyFlash, the rest in the REU (ADR-0008)
OBJ = re.compile(r"^(--|[0-9a-f]{2}):([0-9a-f]+) - ([0-9a-f]+) : (.*), ([A-Z_]+):(\S+)$")
WRAP = re.compile(r"^(\w+?)__([tx])(\d+)$")
BODY = re.compile(r"^(\w+?)(?:__b\d+)?$")
FAR = re.compile(r"^(nh_farxz\d|farxo\d|farxl\d|farxzc)$")
STRINGS = {"nh_arg", "nh_keep", "nh_res", "nh_unwind"}

# 6502 opcodes: mnemonic and addressing mode (the legal set; Oscar64 emits no others)
OPS = """00 brk imp 01 ora izx 05 ora zp 06 asl zp 08 php imp 09 ora imm 0a asl acc 0d ora abs
0e asl abs 10 bpl rel 11 ora izy 15 ora zpx 16 asl zpx 18 clc imp 19 ora aby 1d ora abx
1e asl abx 20 jsr abs 21 and izx 24 bit zp 25 and zp 26 rol zp 28 plp imp 29 and imm
2a rol acc 2c bit abs 2d and abs 2e rol abs 30 bmi rel 31 and izy 35 and zpx 36 rol zpx
38 sec imp 39 and aby 3d and abx 3e rol abx 40 rti imp 41 eor izx 45 eor zp 46 lsr zp
48 pha imp 49 eor imm 4a lsr acc 4c jmp abs 4d eor abs 4e lsr abs 50 bvc rel 51 eor izy
55 eor zpx 56 lsr zpx 58 cli imp 59 eor aby 5d eor abx 5e lsr abx 60 rts imp 61 adc izx
65 adc zp 66 ror zp 68 pla imp 69 adc imm 6a ror acc 6c jmp ind 6d adc abs 6e ror abs
70 bvs rel 71 adc izy 75 adc zpx 76 ror zpx 78 sei imp 79 adc aby 7d adc abx 7e ror abx
81 sta izx 84 sty zp 85 sta zp 86 stx zp 88 dey imp 8a txa imp 8c sty abs 8d sta abs
8e stx abs 90 bcc rel 91 sta izy 94 sty zpx 95 sta zpx 96 stx zpy 98 tya imp 99 sta aby
9a txs imp 9d sta abx a0 ldy imm a1 lda izx a2 ldx imm a4 ldy zp a5 lda zp a6 ldx zp
a8 tay imp a9 lda imm aa tax imp ac ldy abs ad lda abs ae ldx abs b0 bcs rel b1 lda izy
b4 ldy zpx b5 lda zpx b6 ldx zpy b8 clv imp b9 lda aby ba tsx imp bc ldy abx bd lda abx
be ldx aby c0 cpy imm c1 cmp izx c4 cpy zp c5 cmp zp c6 dec zp c8 iny imp c9 cmp imm
ca dex imp cc cpy abs cd cmp abs ce dec abs d0 bne rel d1 cmp izy d5 cmp zpx d6 dec zpx
d8 cld imp d9 cmp aby dd cmp abx de dec abx e0 cpx imm e1 sbc izx e4 cpx zp e5 sbc zp
e6 inc zp e8 inx imp e9 sbc imm ea nop imp ec cpx abs ed sbc abs ee inc abs f0 beq rel
f1 sbc izy f5 sbc zpx f6 inc zpx f8 sed imp f9 sbc aby fd sbc abx fe inc abx""".split()
MODES = {int(OPS[i], 16): (OPS[i + 1], OPS[i + 2]) for i in range(0, len(OPS), 3)}
LEN = {"imp": 1, "acc": 1, "imm": 2, "zp": 2, "zpx": 2, "zpy": 2, "izx": 2, "izy": 2,
       "rel": 2, "abs": 3, "abx": 3, "aby": 3, "ind": 3}


def decode(mem, org, start, end):
    """(address, mnemonic, mode, operand, length) for each instruction in [start, end)."""
    a = start
    while a < end:
        op = mem[a - org]
        mn, mode = MODES.get(op, ("???", "imp"))
        n = LEN[mode]
        v = None
        if n == 2:
            v = mem[a - org + 1]
        elif n == 3:
            v = mem[a - org + 1] | mem[a - org + 2] << 8
        yield a, mn, mode, v, n
        a += n


def classify(name, kind):
    if kind != "NATIVE_CODE":
        return "literals" if name == "*" else "named data"
    if "@bankcall" in name:
        return "bank-call stubs"
    if "@proxy" in name:
        return "proxies"
    if name.endswith("__invoke"):
        return "shared-entry adapters"
    m = WRAP.match(name)
    if m:
        return "caller wrappers" if m.group(2) == "t" else "result wrappers"
    return "function bodies"


def near_sizes(d):
    """Function sizes from the per-file measurement: each file's own functions only."""
    out = {}
    for defs in glob.glob(os.path.join(d, "h_*.defs")):
        f = os.path.basename(defs)[2:-5]
        names = set(open(defs).read().split())
        maps = [p for p in (os.path.join(d, "m_%s.map" % f), os.path.join(d, "m_%s.error.map" % f))
                if os.path.exists(p)]
        if not maps:
            continue
        for line in open(maps[0], errors="replace"):
            line = re.sub(r"^(?:--|[0-9a-f]{2}):", "", line.rstrip())
            m = re.match(r"^([0-9a-f]{4}) - ([0-9a-f]{4}) : (\w+), NATIVE_CODE:", line)
            if m and m.group(3) in names and int(m.group(2), 16) >= int(m.group(1), 16):
                out.setdefault(m.group(3), (int(m.group(2), 16) - int(m.group(1), 16), f))
    return out


def map_classes(path):
    cls, bodies = collections.Counter(), collections.Counter()
    for line in open(path, errors="replace"):
        m = OBJ.match(line.rstrip())
        if not m or not m.group(6).startswith("nhbank_"):
            continue
        s, e = int(m.group(2), 16), int(m.group(3), 16)
        if e < s:
            continue
        c = classify(m.group(4), m.group(5))
        cls[c] += e - s
        if c == "function bodies":
            bodies[BODY.match(m.group(4)).group(1)] += e - s
    return cls, bodies


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("build")
    ap.add_argument("--near")
    ap.add_argument("--compare")
    ap.add_argument("--json")
    a = ap.parse_args()
    lbl = {}
    for line in open(os.path.join(a.build, "nethack.lbl")):
        p = line.split()
        if len(p) == 3:
            lbl.setdefault(int(p[1], 16), p[2].lstrip(".").replace("?40", "@"))

    objs = collections.defaultdict(list)
    for line in open(os.path.join(a.build, "nethack.map"), errors="replace"):
        m = OBJ.match(line.rstrip())
        if m and m.group(6).startswith("nhbank_"):
            objs[int(m.group(6)[7:])].append(
                (int(m.group(2), 16), int(m.group(3), 16), m.group(4), m.group(5)))

    where = lambda b: "cart" if b <= CART_BANKS else "reu"
    cls = collections.defaultdict(collections.Counter)      # class -> {cart, reu}: bytes
    cnt = collections.Counter()
    far = collections.Counter()                              # cart/reu: translation bytes
    far_calls = collections.Counter()
    calls = collections.Counter()                            # callee -> calls from bodies
    bodies = collections.Counter()                           # function -> body bytes
    body_far = collections.Counter()                         # function -> translation bytes
    lits = collections.defaultdict(set)                      # literal hash -> banks
    litlen = {}
    strbytes = 0
    for b, ol in sorted(objs.items()):
        p = open(os.path.join(a.build, "nethack_ov%d.prg" % b), "rb").read()
        org, mem = p[0] | p[1] << 8, p[2:]
        used = 0
        for s, e, name, kind in ol:
            c = classify(name, kind)
            cls[c][where(b)] += e - s
            cnt[c] += 1
            used += e - s
            if c == "literals":
                data = bytes(mem[s - org:e - org])
                h = hashlib.sha1(data).digest()
                lits[h].add(b)
                litlen[h] = e - s
                if data.endswith(b"\0") and all(32 <= x < 127 or x in (9, 10) for x in data[:-1]):
                    strbytes += e - s
            if c != "function bodies":
                continue
            fn = BODY.match(name).group(1)
            bodies[fn] += e - s
            ins = list(decode(mem, org, s, e))
            for k, (ad, mn, mode, v, n) in enumerate(ins):
                if mn != "jsr":
                    continue
                t = lbl.get(v, "")
                if 0x8000 <= v < 0xC000 and not t:
                    t = "(in bank)"
                calls[t.split("@")[0] if "@bankcall" in t or "@proxy" in t else t] += 1
                if FAR.match(t):
                    z = 3
                    if k and ins[k - 1][1] in ("ldx", "lda") and ins[k - 1][2] in ("imm", "zp"):
                        z += 2
                    if k + 1 < len(ins) and ins[k + 1][1] == "sta" and lbl.get(ins[k + 1][3]) == "farpins":
                        z += 3
                    far[where(b)] += z
                    far_calls[t] += 1
                    body_far[fn] += z
        cls["free"][where(b)] += BANK - used

    total = sum(sum(v.values()) for v in cls.values())
    order = ["function bodies", "caller wrappers", "result wrappers", "shared-entry adapters",
             "proxies", "bank-call stubs", "literals", "named data", "free"]
    print("%d code banks (%d on the cartridge), %d bytes, %d of them used\n" % (
        len(objs), sum(1 for b in objs if b <= CART_BANKS), total, total - sum(cls["free"].values())))
    print("%-24s %9s %9s %9s %7s" % ("class", "cartridge", "REU", "total", "objects"))
    for c in order:
        v = cls[c]
        print("%-24s %9d %9d %9d %7s" % (c, v["cart"], v["reu"], v["cart"] + v["reu"],
                                         cnt[c] if c != "free" else ""))
    nfar = sum(far_calls.values())
    print("\nin the bodies, far translations: %d calls, %d bytes (cartridge %d, REU %d)" % (
        nfar, sum(far.values()), far["cart"], far["reu"]))
    dup = sum(litlen[h] * (len(bs) - 1) for h, bs in lits.items())
    print("literals: %d bytes, %d of them NUL-terminated text; %d bytes are copies of a literal "
          "in another bank" % (sum(cls["literals"].values()), strbytes, dup))
    print("\nmost-called from bodies:")
    for t, n in calls.most_common(25):
        print("  %6d  %s" % (n, t))

    res = {"classes": {c: dict(cls[c]) for c in order}, "objects": dict(cnt),
           "far_translation_bytes": dict(far), "far_calls": dict(far_calls),
           "literal_text_bytes": strbytes, "literal_copies_bytes": dup,
           "calls": dict(calls.most_common(200))}
    if a.near:
        near = near_sizes(a.near)
        both = [f for f in bodies if f in near]
        nb = sum(near[f][0] for f in both)
        lb = sum(bodies[f] for f in both)
        lf = sum(body_far[f] for f in both)
        print("\nagainst the per-file measurement (%s): %d functions in both" % (a.near, len(both)))
        print("  per file, near: %d bytes; linked bodies: %d (x%.2f); far translations in them %d;"
              " the rest of the growth %d" % (nb, lb, lb / nb, lf, lb - nb - lf))
        only_near = sum(z for f, (z, _) in near.items() if f not in bodies)
        only_link = sum(z for f, z in bodies.items() if f not in near)
        print("  only per file (inlined, resident or not built): %d bytes in %d functions; only "
              "linked: %d bytes in %d" % (only_near, sum(1 for f in near if f not in bodies),
                                          only_link, sum(1 for f in bodies if f not in near)))
        byfile = collections.defaultdict(lambda: [0, 0, 0])
        for f in both:
            r = byfile[near[f][1]]
            r[0] += near[f][0]
            r[1] += bodies[f]
            r[2] += body_far[f]
        grow = sorted(((v[1] - v[0] - v[2], k, v) for k, v in byfile.items()), reverse=True)
        print("  growth beyond the far translations, by file (top 15):")
        for g, k, v in grow[:15]:
            print("    %-12s near %7d  linked %7d  far %6d  rest %+7d" % (k, v[0], v[1], v[2], g))
        fgrow = sorted(((bodies[f] - near[f][0] - body_far[f], f) for f in both), reverse=True)
        print("  by function (top 15): " + ", ".join("%s %+d" % (f, g) for g, f in fgrow[:15]))
        res["near"] = {"functions": len(both), "near_bytes": nb, "linked_bytes": lb,
                       "far_bytes": lf, "only_near": only_near, "only_linked": only_link,
                       "by_file": {k: v for k, v in byfile.items()}}
    if a.compare:
        fc, fb = map_classes(os.path.join(a.build, "nethack.map"))
        nc, nb = map_classes(a.compare)
        print("\nagainst %s (the far spaces off):" % a.compare)
        for c in order[:-1]:
            print("  %-24s far %9d  off %9d  %+8d" % (c, fc[c], nc[c], fc[c] - nc[c]))
        both = [f for f in fb if f in nb]
        grow = sorted(((fb[f] - nb[f], f) for f in both), reverse=True)
        print("  bodies in both: %d; most grown: %s" % (
            len(both), ", ".join("%s %+d" % (f, g) for g, f in grow[:12])))
        res["compare"] = {"far": dict(fc), "off": dict(nc),
                          "bodies_far": sum(fb[f] for f in both),
                          "bodies_off": sum(nb[f] for f in both)}
    if a.json:
        json.dump(res, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
