#!/usr/bin/env python3
"""Compare resident and shared string wrappers in VICE (EasyFlash, VICE_PORT or 6502)."""
import argparse
from pathlib import Path
import subprocess
import sys

import run_bankcall as rb

sys.path.insert(0, str(Path(rb.ROOT) / "tools" / "bank"))
import bankgen  # noqa: E402

FUNCS = [
    ("put", "void", 3, ["winid", "int", "const char *"]),
    ("ask", "char", 3, ["const char *", "const char *", "char"]),
    ("outer", "const char *", 16, ["const char *", "char *"]),
    ("menu", "void", 3, ["winid", "int", "const anything *", "char", "char", "int", "const char *", "boolean"]),
    ("scan", "int", 3, ["const char *", "const char *", "FILE *", "va_list"]),
    ("echo_string", "const char *", 3, ["const char *"]),
]
CHECKS = [
    "bank 2 literal copied", "near output buffer unchanged", "nested copies and marks",
    "two arguments in order and char result", "NULL arguments", "interior result survives release",
    "NH_KEEP survives release", "bank 16 result copied", "mixed menu arguments",
    "bank, argument stack and result after timing loops", "va_list and signed int result",
    "full argument stack falls back to the stash", "far address unchanged", "127 characters and NUL",
    "menu preselection cleared (r115)",
]


def run(oscar, shared):
    out = Path(rb.OUT) / ("sharedstr" if shared else "residentstr")
    out.mkdir(parents=True, exist_ok=True)
    lines = []
    for name, ret, bank, types in FUNCS:
        params = [(f"{typ} nh_a{i}", f"nh_a{i}", bool(bankgen.CHAR_PTR.match(typ)))
                  for i, typ in enumerate(types)]
        lines += bankgen.split_trampoline({"name": name, "static": name == "scan"}, (ret, params, False),
                                          bank, [], {"result_wrappers": 0}, shared=shared)
    # Compare entries with identical helpers, including the r113 overflow fix.
    (out / "nhbank.h").write_text(bankgen.header([2, 3, 16], linker_stubs=True, shared=True))
    (out / "sharedstr_w.c").write_text("\n".join(lines) + "\n")
    crt = out / "sharedstr.crt"
    subprocess.run([oscar, "-Os", "-xb", "-g", "-tf=crt", "-i=" + str(out), "-o=" + str(crt),
                    str(Path(__file__).with_name("sharedstr.c"))], check=True)
    passed, ran, put, ask = rb.run(str(crt), "crt", 512)
    print("%s: %d/%d passed, cycles/call including loop: put %.1f, ask %.1f" %
          (out.name, passed.bit_count(), len(CHECKS), put / 32, ask / 32))
    for i, what in enumerate(CHECKS):
        if not passed & (1 << i):
            print("  %-7s %s" % ("FAIL" if ran & (1 << i) else "not run", what))
    return passed == ran == (1 << len(CHECKS)) - 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--oscar64", default="oscar64")
    args = ap.parse_args()
    baseline = run(args.oscar64, False)
    sys.exit(0 if run(args.oscar64, True) and baseline else 1)
