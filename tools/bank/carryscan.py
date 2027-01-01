#!/usr/bin/env python3
"""carryscan.py BUILD|PRG: look in a linked build's code for compat #138's shape (repro r129).

Oscar64 at -Os can join two blocks with a BCC that counts on a carry left clear by an earlier
compare, though a loop between has set it: the loop exits through CPY/CPX/CMP #imm and BNE (or
BCC), so the carry is always set there, and a BCC reached from it with only carry-keeping
instructions between can never be taken. In sq27 that sent tty_create_nhwindow's menu case into
its default: a start-up panic. A compiler that meant it would not emit a branch that is never
taken, so every hit is the bug.

Reads PRG (BUILD/nethack.prg for a directory) and each STEM_ovN.prg beside it, byte by byte
(scan()). Exit 0 with no hits, 1 with any, 2 if PRG is missing.
"""
import glob
import os
import re
import sys

# opcode: length, for the instructions that leave the carry alone
KEEPS_CARRY = {}
for n, ops in ((1, (0xaa, 0xa8, 0x8a, 0x98, 0xe8, 0xc8, 0xca, 0x88, 0xba, 0x9a, 0x48, 0x68, 0xea)),
               (2, (0xa9, 0xa5, 0xb5, 0xa1, 0xb1,		# lda
                    0xa2, 0xa6, 0xb6, 0xa0, 0xa4, 0xb4,		# ldx, ldy
                    0x85, 0x95, 0x81, 0x91, 0x86, 0x96, 0x84, 0x94,	# sta, stx, sty
                    0xe6, 0xf6, 0xc6, 0xd6,			# inc, dec
                    0x29, 0x25, 0x35, 0x21, 0x31, 0x09, 0x05, 0x15, 0x01, 0x11,
                    0x49, 0x45, 0x55, 0x41, 0x51, 0x24)),	# and, ora, eor, bit
               (3, (0xad, 0xbd, 0xb9, 0xae, 0xbe, 0xac, 0xbc, 0x8d, 0x9d, 0x99, 0x8e, 0x8c,
                    0xee, 0xfe, 0xce, 0xde, 0x2d, 0x3d, 0x39, 0x0d, 0x1d, 0x19, 0x4d, 0x5d, 0x59,
                    0x2c))):
    for op in ops:
        KEEPS_CARRY[op] = n
COMPARE_IMM = (0xc0, 0xe0, 0xc9)		# cpy, cpx, cmp #imm
LOOP_BRANCH = (0xd0, 0x90)			# bne, bcc
NAMES = {0xc0: "cpy", 0xe0: "cpx", 0xc9: "cmp", 0xd0: "bne", 0x90: "bcc"}


def scan(path):
    """byte-level, so data in front of code cannot put a disassembly out of step and hide a
    site (the VIC-II demo lab's point, 2026-12-31): each CPx/CMP #imm followed by a backward
    BNE/BCC is decoded forward from its exit, through carry-keeping instructions and JMPs
    within the file, to the first BCC. Data can give false hits; nethack.map places them."""
    data = open(path, "rb").read()
    if len(data) < 3:
        return []
    base = (data[0] | data[1] << 8) - 2
    hits = []
    for i in range(2, len(data) - 3):
        if data[i] not in COMPARE_IMM or data[i + 2] not in LOOP_BRANCH or data[i + 3] < 0x80:
            continue
        j, jumps, seen = i + 4, 0, set()
        while 2 <= j < len(data) and j not in seen:
            seen.add(j)
            op = data[j]
            if op in KEEPS_CARRY:
                j += KEEPS_CARRY[op]
            elif op == 0x4c and j + 2 < len(data) and jumps < 4:	# jmp abs, within the file
                j, jumps = (data[j + 1] | data[j + 2] << 8) - base, jumps + 1
            else:
                break
        if 2 <= j < len(data) - 1 and data[j] == 0x90:
            target = base + j + 2 + (data[j + 1] - 256 if data[j + 1] > 127 else data[j + 1])
            hits.append((base + i, "%s #$%02x, %s" % (NAMES[data[i]], data[i + 1], NAMES[data[i + 2]]),
                         base + j, "$%04x" % target))
    return hits


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    prg = sys.argv[1]
    if os.path.isdir(prg):
        prg = os.path.join(prg, "nethack.prg")
    if not os.path.isfile(prg):
        print("carryscan: no such program: %s" % prg, file=sys.stderr)
        sys.exit(2)
    stem = prg[:-4] if prg.endswith(".prg") else prg
    files = [prg] + sorted(glob.glob(glob.escape(stem) + "_ov*.prg"),
                           key=lambda f: int(re.search(r"_ov(\d+)\.prg$", f).group(1)))
    total = 0
    for f in files:
        for loop, cmp, at, target in scan(f):
            total += 1
            print("%s: loop ends $%04x %s, never-taken bcc at $%04x to %s (compat #138)"
                  % (os.path.basename(f), loop, cmp, at, target))
    print("carryscan: %d hit%s in %d files" % (total, "" if total == 1 else "s", len(files)))
    sys.exit(1 if total else 0)


if __name__ == "__main__":
    main()
