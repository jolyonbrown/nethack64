#!/usr/bin/env python3
"""calibrate.py - host instructions against C64 cycles for the same calls: the bytecode
bench's 32 cases (tools/bytecode/vmbench.py), timed natively in VICE
(docs/data/bytecode-vm6502-2026-12-26/results.json), run here on --clang-cg's hacklib.o
under callgrind, each in its own process with only the function under test collected
(--toggle-collect). The host's instructions are put in classes (insclass.py) and a cost per
class fitted to the C64's native cycles (non-negative, least squares in the log of each
case's ratio, so that an over- and an under-estimate by the same factor count alike): that turns
play_trace.py's host counts into C64 estimates (docs/PLAY-TRACE.md).

usage: tools/measure/trace/calibrate.py [--json OUT]
"""
import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "bytecode"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cgparse  # noqa: E402
import insclass  # noqa: E402
from vmbench import CASES, BUFSZ  # noqa: E402

H = os.path.join(ROOT, "build", "host-cg")
RESULTS = os.path.join(ROOT, "docs", "data", "bytecode-vm6502-2026-12-26", "results.json")
EMPTY_CALL = 20     # the bench's native figures include calling an empty function from C
                    # (docs/BYTECODE-VM6502.md); the host's edge cost is the callee's alone
CFLAGS = ["-O", "-g", "-fno-inline", "-fno-optimize-sibling-calls", "-std=gnu89", "-w",
          "-DUNWIDENED_PROTOTYPES", "-Wno-incompatible-function-pointer-types"]


def cstr(s):
    return '"' + "".join(c if 32 <= ord(c) < 127 and c not in '"\\' else "\\%03o" % ord(c)
                         for c in s) + '"'


def harness():
    out = ['#include "hack.h"', "void panic(const char *s, ...) { (void) s; abort(); }"]
    for k, (fn, args, _) in enumerate(CASES):
        decl, actual = [], []
        for j, (kind, v) in enumerate(args):
            if kind == "s":
                decl.append("static char b%d[%d]; strcpy(b%d, %s);" % (j, BUFSZ, j, cstr(v)))
                actual.append("b%d" % j)
            elif kind == "c":
                actual.append("(char) %d" % ord(v))
            elif kind == "l":
                actual.append("%dL" % v)
            else:
                actual.append("%d" % v)
        out.append("void case_%d(void) { %s (void) %s(%s); }" % (k, " ".join(decl), fn, ", ".join(actual)))
    out.append("int main(int argc, char **argv) {\n  switch (atoi(argv[1])) {")
    out += ["  case %d: case_%d(); break;" % (k, k) for k in range(len(CASES))]
    out.append("  }\n  return 0;\n}")
    return "\n".join(out) + "\n"


def fit(rows):
    """per-class cycles, non-negative, minimising the sum of log(fitted / measured) squared"""
    import numpy as np
    from scipy.optimize import least_squares
    A = np.array([[r["classes"][k] for k in insclass.CLASSES] for r in rows], dtype=float)
    y = np.log([r["c64_native"] for r in rows])
    w0 = np.array([5.0] + [100.0] * (len(insclass.CLASSES) - 1))
    sol = least_squares(lambda w: np.log(A @ w) - y, w0, bounds=(1e-6, np.inf))
    return [float(x) for x in sol.x]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--json")
    a = ap.parse_args()
    res = json.load(open(RESULTS))["results"]
    with tempfile.TemporaryDirectory() as tmp:
        c, exe, cg = (os.path.join(tmp, x) for x in ("cal.c", "cal", "cal.cg"))
        open(c, "w").write(harness())
        subprocess.run(["clang"] + CFLAGS + ["-static", "-I", os.path.join(H, "include"), "-o",
                        exe, c, os.path.join(H, "src", "hacklib.o")], check=True)
        cls = insclass.classify(exe)
        rows = []
        for k, (fn, args, _) in enumerate(CASES):
            subprocess.run(["valgrind", "--tool=callgrind", "--callgrind-out-file=" + cg,
                            "--compress-strings=no", "--compress-pos=no", "--dump-instr=yes",
                            "--toggle-collect=" + fn, exe, str(k)], check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            pr = cgparse.parse(cg)
            by = dict.fromkeys(insclass.CLASSES, 0)
            for f, cnt in pr.instr.items():
                for kk, v in insclass.split(cnt, cls).items():
                    by[kk] += v
            ir = sum(by.values())
            assert ir == pr.total, (fn, ir, pr.total)
            r = res[k]
            assert r["case"] == fn, (k, r["case"], fn)
            rows.append({"case": fn, "args": args, "host_ir": ir, "classes": by,
                         "c64_native": r["native"] - EMPTY_CALL, "c64_bytecode": r["bytecode"],
                         "native_per_ir": (r["native"] - EMPTY_CALL) / ir})
    tot_ir = sum(r["host_ir"] for r in rows)
    tot_nat = sum(r["c64_native"] for r in rows)
    tot_bc = sum(r["c64_bytecode"] for r in rows)
    ratios = sorted(r["native_per_ir"] for r in rows)
    summary = {"host_ir": tot_ir, "c64_native": tot_nat, "c64_bytecode": tot_bc,
               "native_per_ir": tot_nat / tot_ir, "bytecode_per_ir": tot_bc / tot_ir,
               "native_per_ir_median": statistics.median(ratios),
               "native_per_ir_min": ratios[0], "native_per_ir_max": ratios[-1]}
    w = fit(rows)
    summary["weights"] = dict(zip(insclass.CLASSES, w))
    for r in rows:
        r["fitted"] = sum(r["classes"][k] * w[i] for i, k in enumerate(insclass.CLASSES))
        print("%-11s host %6d Ir (mulk %d mul %d div %d)  C64 native %7d  fitted %7.0f (%+4.0f%%)"
              "  native/Ir %5.2f" % (r["case"], r["host_ir"], r["classes"]["mulk"], r["classes"]["mul"],
                                     r["classes"]["div"], r["c64_native"], r["fitted"],
                                     100 * (r["fitted"] / r["c64_native"] - 1), r["native_per_ir"]))
    errs = sorted(r["fitted"] / r["c64_native"] for r in rows)
    summary["fit_ratio_median"] = statistics.median(errs)
    summary["fit_ratio_min"], summary["fit_ratio_max"] = errs[0], errs[-1]
    summary["fit_total_ratio"] = sum(r["fitted"] for r in rows) / tot_nat
    print("weights (C64 cycles per host instruction): " +
          ", ".join("%s %.1f" % (k, x) for k, x in zip(insclass.CLASSES, w)))
    print("fitted / measured per case: median %.2f, range %.2f-%.2f; over all cases %.3f"
          % (summary["fit_ratio_median"], errs[0], errs[-1], summary["fit_total_ratio"]))
    print("all: host %d Ir, C64 native %d cycles (%.2f per Ir; median %.2f, range %.2f-%.2f), "
          "bytecode %d (%.1f per Ir)" % (tot_ir, tot_nat, summary["native_per_ir"],
                                         summary["native_per_ir_median"], ratios[0], ratios[-1],
                                         tot_bc, summary["bytecode_per_ir"]))
    if a.json:
        json.dump({"cases": rows, "summary": summary}, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
