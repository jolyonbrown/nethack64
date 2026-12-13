#!/usr/bin/env python3
"""Exercise the sq7 bank plan's numeric converters, character range and dungeon records.
Run after build_c64.py --generate-only, with the far compiler under ulimit -v 3000000.
"""
import argparse
import re
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("--oscar64", required=True)
ap.add_argument("--tree", type=Path, default=ROOT / "build/bank-c64-sq7")
a = ap.parse_args()
out = ROOT / "build/spikes/sq7"
out.mkdir(parents=True, exist_ok=True)
# The desktop link writes overlays. For this cartridge put all the reduced
# resident code below the window and let crt_split move the high banks.
h = (a.tree / "src/nhbank.h").read_text()
h = h[:h.index("/* C64: the resident regions")] + """
#pragma section( nh_c128_low, 0, , , bss )
#pragma section( nh_c128_glue, 0, , , bss )
#pragma region(main, 0x0900, 0x8000, , , {code, data, bss, nh_c128_glue, nh_c128_low, heap, stack})
""" + h[h.index("/* the cartridge's bank register"):]
(out / "nhbank.h").write_text(h)
sources = ("decl.c", "dungeon.c", "screen80.c", "rect.c", "drawing.c", "zap.c")
for name in sources:
    (out / name).write_bytes((a.tree / "src" / name).read_bytes())
args = [s for s in (a.tree / "compile.args").read_text().splitlines() if s.startswith("-d")]
subprocess.run([a.oscar64, "-Os", "-xb", "-g", "-tf=crt", "-i=" + str(out),
                "-i=" + str(a.tree / "inc"), "-i=" + str(a.tree / "stub"), *args,
                "-o=" + str(out / "all.crt"), str(Path(__file__).with_name("sq7.c")),
                *[str(out / f) for f in sources],
                str(a.tree / "nh_farrt.c")], check=True)
# A near-only fixture can pass by accident. Check the linked sections too.
layout = (out / "all.map").read_text()
for section, names in {"nhbank_54": ["nformi", "nforml"], "farchars": ["nh_hname_ring"],
                       "farmisc": ["dungeons", "rect", "extcmdlist", "monexplain", "objexplain",
                                   "oclass_names", "flash_types"]}.items():
    for name in names:
        if not re.search(rf": {name}, (DATA|NATIVE_CODE):{section}$", layout, re.M):
            sys.exit(f"expected {name} in {section}")
subprocess.run([sys.executable, str(ROOT / "tools/bank/crt_split.py"),
                "all.crt", "test.crt", "test.reu"], cwd=out, check=True)
with (out / "vice.log").open("w") as log:
    r = subprocess.run(["xvfb-run", "-a", "x64sc", "-default", "-warp", "+sound", "-debugcart",
                        "-limitcycles", "10000000", "-reu", "-reusize", "2048", "-reuimage",
                        "test.reu", "+reuimagerw", "-cartcrt", "test.crt"],
                       cwd=out, stdout=log, stderr=subprocess.STDOUT, timeout=90)
if "DBGCART: exit(0)" not in (out / "vice.log").read_text() and not r.returncode:
    sys.exit("missing debug cartridge result")
print("sq7: VICE exit", r.returncode)
sys.exit(r.returncode)
