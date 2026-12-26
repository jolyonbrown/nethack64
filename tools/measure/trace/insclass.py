"""insclass.py - x86-64 instructions put in the classes whose C64 cost differs most: a host
multiply or divide is one instruction, the 6502's a runtime routine (calibrate.py fits a
cost to each class).

  base  everything else
  mulk  imul by an immediate: array-of-struct indexing (in play nearly all the map's column
        stride, 168, which the C64 build replaced with a table of column addresses) and
        x86's divide or remainder by a constant (a multiply by a reciprocal)
  mul   other multiplies
  div   divides and remainders
  call  calls (Oscar64's call and frame setup cost far more than x86's call)
"""
import re
import subprocess

CLASSES = ("base", "mulk", "mul", "div", "call")
_LINE = re.compile(r"^\s*([0-9a-f]+):\s+(\S+)\s*(.*)$")


def classify(exe):
    """{address: class} for every instruction objdump finds in exe that is not base"""
    out = subprocess.run(["objdump", "-d", "--no-show-raw-insn", exe], check=True,
                         capture_output=True, text=True).stdout
    cls = {}
    for line in out.split("\n"):
        m = _LINE.match(line)
        if not m:
            continue
        mn, ops = m.group(2), m.group(3)
        if mn.startswith(("imul", "mul")):
            cls[int(m.group(1), 16)] = "mulk" if ops.startswith("$") and mn.startswith("imul") else "mul"
        elif mn.startswith(("idiv", "div")):
            cls[int(m.group(1), 16)] = "div"
        elif mn.startswith("call"):
            cls[int(m.group(1), 16)] = "call"
    return cls


def split(counter, cls, offset=0):
    """an address -> Ir Counter's Ir by class (offset: valgrind's load address less the file's)"""
    r = dict.fromkeys(CLASSES, 0)
    for addr, n in counter.items():
        r[cls.get(addr - offset, "base")] += n
    return r
