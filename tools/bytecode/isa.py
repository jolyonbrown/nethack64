"""The bytecode's abstract instruction set and its byte encoding.

The machine: one evaluation stack of 16-bit cells; a frame of numbered cells (the arguments
first, then the locals) and a frame memory area for address-taken locals (LEA); 16-bit
pointers with an explicit space on every memory access (0 near, 1-8 the far spaces of
docs/HOW-IT-RUNS.md).  Values: 'w' one cell (i1, i8, i16, pointers), 'l' two cells (i32, low
cell pushed first), 'q' four cells (i64, low first).  An i8 in a cell may have any high byte
unless the encoder knows otherwise; i1 is always 0 or 1.

Abstract instructions are tuples (op, operand, ...).  OPS gives each op its operand kinds
and its stack effect; the encoder lowers IR to these, and FORMS (built from the whole game's
counts by build_map) gives each its bytes.  The decoder, the verifier and the VM read the
bytes back through the same map and nothing else.

Operand kinds:  imm (an integer), slot (a frame cell), off (a byte offset), sp (a space
0-8), addr (a 16-bit address), fn (a function directory index), lab (a branch target),
n (a count), tab (a switch table).
"""

# stack effects: a string of pops and a string of pushes; 'A' and 'R' are worked out from the
# call's signature (arguments, result)
OPS = {
    # constants and frame
    "K":      (("imm",), "", "w"),
    "K2":     (("imm32",), "", "l"),
    "K4":     (("imm64",), "", "q"),
    "LDL":    (("slot",), "", "w"),
    "STL":    (("slot",), "w", ""),
    "TEE":    (("slot",), "w", "w"),
    "LDL2":   (("slot",), "", "l"),
    "STL2":   (("slot",), "l", ""),
    "TEE2":   (("slot",), "l", "l"),
    "LDL4":   (("slot",), "", "q"),
    "STL4":   (("slot",), "q", ""),
    "LEA":    (("off",), "", "w"),
    "KA":     (("addr",), "", "w"),          # the address of a global (or a string)
    "DROP":   ((), "w", ""),
    "DROP2":  ((), "l", ""),
    "DROP4":  ((), "q", ""),
    "DUP":    ((), "w", "ww"),
    "SWAP":   ((), "ww", "ww"),
    # memory through a pointer on the stack, at a constant offset
    "LDW":    (("sp", "off"), "w", "w"),
    "LDB":    (("sp", "off"), "w", "w"),     # zero-extends
    "LDSB":   (("sp", "off"), "w", "w"),     # sign-extends
    "LD2":    (("sp", "off"), "w", "l"),
    "LD4":    (("sp", "off"), "w", "q"),
    "TST2":   (("sp", "off"), "w", "w"),     # a 32-bit word in memory is not zero: 0 or 1
    "STW":    (("sp", "off"), "ww", ""),     # pointer, then value
    "STB":    (("sp", "off"), "ww", ""),
    "ST2":    (("sp", "off"), "wl", ""),
    "ST4":    (("sp", "off"), "wq", ""),
    # memory at a constant address
    "LDWA":   (("sp", "addr"), "", "w"),
    "LDBA":   (("sp", "addr"), "", "w"),
    "LDSBA":  (("sp", "addr"), "", "w"),
    "LD2A":   (("sp", "addr"), "", "l"),
    "LD4A":   (("sp", "addr"), "", "q"),
    "TST2A":  (("sp", "addr"), "", "w"),
    "STWA":   (("sp", "addr"), "w", ""),
    "STBA":   (("sp", "addr"), "w", ""),
    "ST2A":   (("sp", "addr"), "l", ""),
    "ST4A":   (("sp", "addr"), "q", ""),
    # read-modify-write of constant bits in a byte
    "BSET":   (("sp", "off", "imm"), "w", ""),
    "BCLR":   (("sp", "off", "imm"), "w", ""),
    "BSETA":  (("sp", "addr", "imm"), "", ""),
    "BCLRA":  (("sp", "addr", "imm"), "", ""),
    # 16-bit arithmetic
    "ADD": ((), "ww", "w"), "SUB": ((), "ww", "w"), "MUL": ((), "ww", "w"),
    "DIVS": ((), "ww", "w"), "DIVU": ((), "ww", "w"), "REMS": ((), "ww", "w"),
    "REMU": ((), "ww", "w"), "SHL": ((), "ww", "w"), "SHRU": ((), "ww", "w"),
    "SHRS": ((), "ww", "w"), "AND": ((), "ww", "w"), "OR": ((), "ww", "w"),
    "XOR": ((), "ww", "w"),
    "NEG": ((), "w", "w"), "NOT": ((), "w", "w"), "ZXB": ((), "w", "w"), "SXB": ((), "w", "w"),
    "ADDI": (("imm",), "w", "w"), "ANDI": (("imm",), "w", "w"), "ORI": (("imm",), "w", "w"),
    "XORI": (("imm",), "w", "w"), "MULI": (("imm",), "w", "w"), "SHLI": (("n",), "w", "w"),
    "SHRUI": (("n",), "w", "w"), "SHRSI": (("n",), "w", "w"),
    "IDX": (("imm",), "ww", "w"),            # base, index -> base + index * imm
    "MINS": ((), "ww", "w"), "MAXS": ((), "ww", "w"), "MINU": ((), "ww", "w"),
    "MAXU": ((), "ww", "w"), "ABS": ((), "w", "w"), "SUBSATU": ((), "ww", "w"),
    "ROTL": ((), "ww", "w"),
    # 16-bit compares: 0 or 1
    "EQ": ((), "ww", "w"), "NE": ((), "ww", "w"), "LTS": ((), "ww", "w"),
    "LES": ((), "ww", "w"), "GTS": ((), "ww", "w"), "GES": ((), "ww", "w"),
    "LTU": ((), "ww", "w"), "LEU": ((), "ww", "w"), "GTU": ((), "ww", "w"),
    "GEU": ((), "ww", "w"), "EQZ": ((), "w", "w"), "NEZ": ((), "w", "w"),
    "EQI": (("imm",), "w", "w"), "NEI": (("imm",), "w", "w"),
    "SEL": ((), "www", "w"),                 # condition, then the true value, then the false
    # 32-bit
    "ADD2": ((), "ll", "l"), "SUB2": ((), "ll", "l"), "MUL2": ((), "ll", "l"),
    "DIVS2": ((), "ll", "l"), "DIVU2": ((), "ll", "l"), "REMS2": ((), "ll", "l"),
    "REMU2": ((), "ll", "l"), "AND2": ((), "ll", "l"), "OR2": ((), "ll", "l"),
    "XOR2": ((), "ll", "l"), "SHL2": ((), "lw", "l"), "SHRU2": ((), "lw", "l"),
    "SHRS2": ((), "lw", "l"), "NEG2": ((), "l", "l"),
    "EQ2": ((), "ll", "w"), "NE2": ((), "ll", "w"), "LTS2": ((), "ll", "w"),
    "LES2": ((), "ll", "w"), "GTS2": ((), "ll", "w"), "GES2": ((), "ll", "w"),
    "LTU2": ((), "ll", "w"), "LEU2": ((), "ll", "w"), "GTU2": ((), "ll", "w"),
    "GEU2": ((), "ll", "w"), "NZ2": ((), "l", "w"),
    "SX2": ((), "w", "l"), "ZX2": ((), "w", "l"), "TR2": ((), "l", "w"),
    "ZX24": ((), "l", "q"), "TR42": ((), "q", "l"),
    "SEL2": ((), "wll", "l"), "MINS2": ((), "ll", "l"), "MAXS2": ((), "ll", "l"),
    "MINU2": ((), "ll", "l"), "MAXU2": ((), "ll", "l"), "ABS2": ((), "l", "l"),
    # 64-bit (bitfield runs the encoder could not narrow)
    "ADD4": ((), "qq", "q"), "AND4": ((), "qq", "q"), "OR4": ((), "qq", "q"),
    "XOR4": ((), "qq", "q"), "SHL4": ((), "qw", "q"), "SHRU4": ((), "qw", "q"),
    "SHRS4": ((), "qw", "q"), "EQ4": ((), "qq", "w"), "NE4": ((), "qq", "w"),
    "ZX4": ((), "w", "q"), "TR4": ((), "q", "w"), "SEL4": ((), "wqq", "q"),
    "NZ4": ((), "q", "w"),
    # calls
    "CALL":   (("fn",), "A", "R"),
    "CALLV":  (("fn", "n"), "A", "R"),       # a variadic call: n cells of arguments
    "CALLI":  (("n", "n"), "Aw", "R"),       # cells of arguments, result kind 0/1/2/4; pointer on top
    "VASTART": ((), "w", ""),
    # control
    "BR":     (("lab",), "", ""),
    "BZ":     (("lab",), "w", ""),
    "BNZ":    (("lab",), "w", ""),
    "BEQ": (("lab",), "ww", ""), "BNE": (("lab",), "ww", ""), "BLTS": (("lab",), "ww", ""),
    "BLES": (("lab",), "ww", ""), "BGTS": (("lab",), "ww", ""), "BGES": (("lab",), "ww", ""),
    "BLTU": (("lab",), "ww", ""), "BLEU": (("lab",), "ww", ""), "BGTU": (("lab",), "ww", ""),
    "BGEU": (("lab",), "ww", ""),
    "BEQI": (("imm", "lab"), "w", ""), "BNEI": (("imm", "lab"), "w", ""),
    "SWITCH": (("tab",), "w", ""),
    "SWITCH2": (("tab",), "l", ""),
    "RET":    ((), "", ""),
    "RETW":   ((), "w", ""),
    "RET2":   ((), "l", ""),
    "RET4":   ((), "q", ""),
    "TRAP":   ((), "", ""),
}

BRANCHES = {"BR", "BZ", "BNZ", "BEQ", "BNE", "BLTS", "BLES", "BGTS", "BGES", "BLTU", "BLEU",
            "BGTU", "BGEU", "BEQI", "BNEI"}
TERMINATORS = {"BR", "SWITCH", "SWITCH2", "RET", "RETW", "RET2", "RET4", "TRAP"}
INVERT = {"BZ": "BNZ", "BNZ": "BZ", "BEQ": "BNE", "BNE": "BEQ", "BLTS": "BGES", "BGES": "BLTS",
          "BLES": "BGTS", "BGTS": "BLES", "BLTU": "BGEU", "BGEU": "BLTU", "BLEU": "BGTU",
          "BGTU": "BLEU", "BEQI": "BNEI", "BNEI": "BEQI"}
CELLS = {"w": 1, "l": 2, "q": 4}
