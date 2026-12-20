#!/usr/bin/env python3
"""The C64 game's EasyFlash start: bank 0 loads the resident PRG and runs it.

At power-on an EasyFlash starts in Ultimax mode with bank 0's ROMH at $E000, so
the reset vector is the last bytes of bank 0. The stub there copies `stage1` to
RAM at $0120 and jumps to it. stage1 switches the cartridge off, runs the
KERNAL's own start (IOINIT, RAMTAS, RESTOR, CINT, as the EasyFlash's sample
start code does), switches it to 16 KB mode ($DE02 = $87, as the monitor boot
did), clears $0800-$7FFF and $C000-$CFFF, and copies the PRG's bytes from the
table at $8000 in bank 0: entries of bank, source, destination and length, the
sources in bank 0 and in the free tails of the game's banks. Then it selects
bank 0, sets $01 to $37, enables interrupts and enters the PRG's SYS address,
$080D, where Oscar64's startup clears BSS (its zero page clear covers only the
program's own zero-page section).

RESTORE pressed during RAMTAS, which clears the NMI vector at $0318 before RESTOR
sets it again, jumps to $0000, as in the C64's own reset.

Page 1 below the stack holds stage1 because RAMTAS clears pages 0, 2 and 3
(and $0100-$0101); the copy loop switches banks, so it cannot run from ROM.
See docs/C64-SQUEEZE-PLAN.md, "A self-starting cartridge".
"""

BANK = 0x4000
STAGE1 = 0x0120     # stage1 in RAM
TABLE = 0x8000      # chunk table, bank 0 ROML
STUB = 0xFF00       # bank 0's last page as Ultimax sees it ($BF00 in 16 KB mode)
ENTRY = 0x080D
START, END = 0x0801, 0xD000     # the resident PRG's range
ZERO = ((0x08, 0x80), (0xC0, 0xD0))   # pages cleared before the copy

# opcode table: (mnemonic, mode) -> opcode
OPS = {
    ('sei', 'imp'): 0x78, ('cli', 'imp'): 0x58, ('cld', 'imp'): 0xD8, ('clc', 'imp'): 0x18,
    ('txs', 'imp'): 0x9A, ('tay', 'imp'): 0xA8, ('inx', 'imp'): 0xE8, ('iny', 'imp'): 0xC8,
    ('dex', 'imp'): 0xCA, ('rti', 'imp'): 0x40,
    ('lda', 'imm'): 0xA9, ('lda', 'zp'): 0xA5, ('lda', 'abs,x'): 0xBD, ('lda', '(zp),y'): 0xB1,
    ('ldx', 'imm'): 0xA2, ('ldx', 'zp'): 0xA6, ('ldy', 'imm'): 0xA0,
    ('sta', 'zp'): 0x85, ('sta', 'abs'): 0x8D, ('sta', 'abs,x'): 0x9D, ('sta', '(zp),y'): 0x91,
    ('stx', 'zp'): 0x86, ('stx', 'abs'): 0x8E,
    ('adc', 'imm'): 0x69, ('cpx', 'imm'): 0xE0, ('inc', 'zp'): 0xE6,
    ('bne', 'rel'): 0xD0, ('beq', 'rel'): 0xF0, ('bmi', 'rel'): 0x30, ('bcc', 'rel'): 0x90,
    ('jmp', 'abs'): 0x4C, ('jsr', 'abs'): 0x20,
}
SIZE = {'imp': 1, 'imm': 2, 'zp': 2, '(zp),y': 2, 'rel': 2, 'abs': 3, 'abs,x': 3}


def assemble(org, prog):
    """prog: labels (str) and (mnemonic, mode, operand) tuples; operands may name labels."""
    labels, pc = {}, org
    for item in prog:
        if isinstance(item, str):
            labels[item] = pc
        else:
            pc += SIZE[item[1]]
    out, pc = bytearray(), org
    for item in prog:
        if isinstance(item, str):
            continue
        op, mode = item[0], item[1]
        val = item[2] if len(item) > 2 else None
        if isinstance(val, str):
            val = labels[val]
        out.append(OPS[(op, mode)])
        if mode == 'rel':
            d = val - (pc + 2)
            if not -128 <= d <= 127:
                raise ValueError("branch out of range: %r" % (item,))
            out.append(d & 0xFF)
        elif SIZE[mode] == 2:
            if not 0 <= val <= 0xFF:
                raise ValueError("operand out of range: %r" % (item,))
            out.append(val)
        elif SIZE[mode] == 3:
            out += bytes((val & 0xFF, val >> 8))
        pc += SIZE[mode]
    return bytes(out), labels


# zero page during the copy (Oscar64's startup clears it afterwards)
BNK, LEN, TBL, SRC, DST = 0xF6, 0xF7, 0xF9, 0xFB, 0xFD

STAGE1_PROG = [
    ('lda', 'imm', 0x04), ('sta', 'abs', 0xDE02),       # cartridge off: the KERNAL's map
    ('ldx', 'imm', 0), ('stx', 'abs', 0xD016),
    ('jsr', 'abs', 0xFF84), ('jsr', 'abs', 0xFF87),     # IOINIT, RAMTAS
    ('jsr', 'abs', 0xFF8A), ('jsr', 'abs', 0xFF81),     # RESTOR, CINT
    ('lda', 'imm', 0x0B), ('sta', 'abs', 0xD011),       # screen off while copying
    ('lda', 'imm', 0x87), ('sta', 'abs', 0xDE02),       # 16 KB mode, LED on
    # clear the PRG's range: RAM powers up in a pattern, a loaded PRG's zeros are real
    ('lda', 'imm', 0), ('sta', 'zp', DST), ('tay', 'imp'),
    ('ldx', 'imm', ZERO[0][0]), ('stx', 'zp', DST + 1),
    'z1', ('sta', '(zp),y', DST), ('iny', 'imp'), ('bne', 'rel', 'z1'),
    ('inc', 'zp', DST + 1), ('ldx', 'zp', DST + 1),
    ('cpx', 'imm', ZERO[0][1]), ('bne', 'rel', 'z2'),
    ('ldx', 'imm', ZERO[1][0]), ('stx', 'zp', DST + 1),
    'z2', ('cpx', 'imm', ZERO[1][1]), ('bne', 'rel', 'z1'),
    # walk the table in bank 0
    ('lda', 'imm', TABLE & 0xFF), ('sta', 'zp', TBL),
    ('lda', 'imm', TABLE >> 8), ('sta', 'zp', TBL + 1),
    't0', ('lda', 'imm', 0), ('sta', 'abs', 0xDE00),
    ('ldy', 'imm', 0), ('lda', '(zp),y', TBL), ('bmi', 'rel', 'done'), ('sta', 'zp', BNK),
    ('iny', 'imp'), ('lda', '(zp),y', TBL), ('sta', 'zp', SRC),
    ('iny', 'imp'), ('lda', '(zp),y', TBL), ('sta', 'zp', SRC + 1),
    ('iny', 'imp'), ('lda', '(zp),y', TBL), ('sta', 'zp', DST),
    ('iny', 'imp'), ('lda', '(zp),y', TBL), ('sta', 'zp', DST + 1),
    ('iny', 'imp'), ('lda', '(zp),y', TBL), ('sta', 'zp', LEN),
    ('iny', 'imp'), ('lda', '(zp),y', TBL), ('sta', 'zp', LEN + 1),
    ('clc', 'imp'), ('lda', 'zp', TBL), ('adc', 'imm', 7), ('sta', 'zp', TBL),
    ('bcc', 'rel', 't1'), ('inc', 'zp', TBL + 1),
    't1', ('lda', 'zp', BNK), ('sta', 'abs', 0xDE00),
    ('ldy', 'imm', 0), ('ldx', 'zp', LEN + 1), ('beq', 'rel', 't3'),
    't2', ('lda', '(zp),y', SRC), ('sta', '(zp),y', DST), ('iny', 'imp'), ('bne', 'rel', 't2'),
    ('inc', 'zp', SRC + 1), ('inc', 'zp', DST + 1), ('dex', 'imp'), ('bne', 'rel', 't2'),
    't3', ('ldx', 'zp', LEN), ('beq', 'rel', 't5'),
    't4', ('lda', '(zp),y', SRC), ('sta', '(zp),y', DST), ('iny', 'imp'), ('dex', 'imp'),
    ('bne', 'rel', 't4'),
    't5', ('jmp', 'abs', 't0'),
    'done', ('lda', 'imm', 0), ('sta', 'abs', 0xDE00),
    ('lda', 'imm', 0x37), ('sta', 'zp', 0x01),
    ('cli', 'imp'), ('jmp', 'abs', ENTRY),
]


def stub_prog(stage1_len):
    return [
        'reset', ('sei', 'imp'), ('ldx', 'imm', 0xFF), ('txs', 'imp'), ('cld', 'imp'),
        ('ldx', 'imm', 0),
        'c', ('lda', 'abs,x', 'stage1'), ('sta', 'abs,x', STAGE1), ('inx', 'imp'),
        ('cpx', 'imm', stage1_len), ('bne', 'rel', 'c'),
        ('jmp', 'abs', STAGE1),
        'nmi', ('rti', 'imp'),
        'stage1',
    ]


def chunks(prg):
    """The PRG's nonzero runs as (address, bytes); zero gaps of 16 or more split a run."""
    load, body = prg[0] | prg[1] << 8, prg[2:]
    if load != START or load + len(body) > END or load + len(body) <= ENTRY + 2:
        raise SystemExit("resident PRG at $%04x-$%04x, not inside $%04x-$%04x"
                         % (load, load + len(body), START, END))
    runs, i, n = [], 0, len(body)
    while i < n:
        if body[i] == 0:
            i += 1
            continue
        j = last = i
        while j < n and j - last <= 16:
            if body[j]:
                last = j
            j += 1
        runs.append((load + i, body[i:last + 1]))
        i = last + 1
    for a, data in runs:
        if not (a + len(data) <= 0x8000 or a >= 0xC000):
            raise SystemExit("resident bytes at $%04x in the bank window" % a)
    return runs


def build(cart, prg, ends):
    """Write the start into cart's bank 0 and the PRG's bytes into free space: bank 0
    between the table and the stub, and the tail of each game bank after its overlay
    (ends: bank -> the overlay's end address). Return (entries, bytes, banks used)."""
    stage1, _ = assemble(STAGE1, STAGE1_PROG)
    if STAGE1 + len(stage1) > 0x01E0:
        raise SystemExit("stage1 reaches the stack")
    stub, labels = assemble(STUB, stub_prog(len(stage1)))
    stub += stage1
    if len(stub) > 0xFA:   # the vectors take the last six bytes
        raise SystemExit("the start does not fit bank 0's last page")
    if 0 in ends or any(cart[0:BANK]):
        raise SystemExit("bank 0 holds an overlay; the start needs it")
    runs = chunks(prg)
    tails = [(b, ends[b], 0xC000) for b in sorted(ends) if 0 < b < 64 and ends[b] < 0xC000]
    table_len = 7 * (len(runs) + len(tails) + 1) + 1    # each space can split one run
    spaces = [(0, TABLE + table_len, 0xBF00)] + tails
    entries, si = [], 0
    for addr, data in runs:
        while data:
            b, lo, hi = spaces[si]
            if hi - lo < 16:
                si += 1
                if si == len(spaces):
                    raise SystemExit("the resident PRG does not fit the cartridge's free space")
                continue
            n = min(hi - lo, len(data))
            o = b * BANK + lo - 0x8000
            if any(cart[o:o + n]):
                raise SystemExit("bank %d $%04x is not free" % (b, lo))
            cart[o:o + n] = data[:n]
            entries.append((b, lo, addr, n))
            spaces[si] = (b, lo + n, hi)
            addr, data = addr + n, data[n:]
    table = bytearray()
    for b, src, dst, n in entries:
        table += bytes((b, src & 0xFF, src >> 8, dst & 0xFF, dst >> 8, n & 0xFF, n >> 8))
    table.append(0xFF)
    if len(table) > table_len:
        raise SystemExit("chunk table overflow")
    cart[TABLE - 0x8000:TABLE - 0x8000 + len(table)] = table
    o = STUB - 0xC000           # ROMH: $E000 in Ultimax is bank offset $2000
    cart[o:o + len(stub)] = stub
    nmi, reset = labels['nmi'], labels['reset']
    cart[0x3FFA:0x4000] = bytes((nmi & 0xFF, nmi >> 8, reset & 0xFF, reset >> 8,
                                 nmi & 0xFF, nmi >> 8))
    return len(entries), sum(e[3] for e in entries), sorted({e[0] for e in entries})
