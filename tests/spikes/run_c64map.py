#!/usr/bin/env python3
"""
run_c64map.py - build tests/spikes/c64map.c, run it in headless VICE (EasyFlash) and report
what the C64 maps at $8000, $A000, $D020 and $E000 for each $01 with the cartridge in 16K
mode, whether the RAM under the I/O takes a write, and (from a screenshot) whether the VIC
reads a hires bitmap's colour matrix from the RAM under the I/O (the C64 squeeze, step 1).

usage: tests/spikes/run_c64map.py [--oscar64 PATH] [--shot PNG]   (needs x64sc; VICE_PORT)

Exit status 0 when every check passes.
"""
import argparse
import collections
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_bankcall as rb  # noqa: E402  (label, mem)

SRC = os.path.join(rb.ROOT, "tests", "spikes", "c64map.c")
CHECKS = [
    "16K mode, $01 = $37: ROML, ROMH, I/O, KERNAL",
    "16K mode, $01 = $36: RAM, ROMH, I/O, KERNAL",
    "16K mode, $01 = $35: RAM, RAM, I/O, RAM (no cartridge without HIRAM)",
    "16K mode, $01 = $34: RAM throughout, $D000 too",
    "16K mode, $01 = $33: ROML, ROMH, character ROM, KERNAL",
    "16K mode, $01 = $30: RAM throughout",
    "a write with $01 = $34 reaches the RAM under the I/O, not the VIC",
    "the VIC reads the colour matrix from the RAM under the I/O ($D000), bitmap under the KERNAL",
]
# the colours by VIC index: red and green, the decoy's blue and yellow (the palette is VICE's own)
WANT_IX, DECOY_IX = (2, 5), (6, 7)


def colours(png):
    from PIL import Image
    im = Image.open(png).convert("RGB")
    w, h = im.size
    # the middle of the screen, inside any border
    box = im.crop((w // 4, h // 4, 3 * w // 4, 3 * h // 4))
    return collections.Counter(box.getdata())


def near(c, set_):
    return any(sum(abs(a - b) for a, b in zip(c, s)) < 24 for s in set_)


def palette():
    sys.path.insert(0, os.path.join(rb.ROOT, "tools"))
    import vice
    v = vice.Vice(int(os.environ.get("VICE_PORT", "6502")))
    try:
        return [tuple(c)[:3] for c in v.palette(True)]
    finally:
        v.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__.strip().split("\n")[0])
    ap.add_argument("--oscar64", default="oscar64")
    ap.add_argument("--shot", default=os.path.join(rb.OUT, "c64map.png"))
    a = ap.parse_args()
    os.makedirs(rb.OUT, exist_ok=True)
    crt = os.path.join(rb.OUT, "c64map.crt")
    r = subprocess.run([a.oscar64, "-Os", "-g", "-tf=crt", "-o=" + crt, SRC], capture_output=True, text=True)
    if r.returncode:
        sys.exit("build failed:\n%s" % (r.stdout + r.stderr))
    lbl = crt.rsplit(".", 1)[0] + ".lbl"
    done, result, seen = rb.label(lbl, "spike_done"), rb.label(lbl, "spike_result"), rb.label(lbl, "seen")
    subprocess.run(rb.VICE + ["launch", "--crt", crt, "--headless", "--warp"], check=True, capture_output=True)
    try:
        for _ in range(150):
            if rb.mem(done, 1)[:1] == [1]:
                break
            time.sleep(0.2)
        else:
            sys.exit("%s never set spike_done" % crt)
        b = rb.mem(result, 4)
        passed, ran = b[0] | b[1] << 8, b[2] | b[3] << 8
        s = rb.mem(seen, 32)
        time.sleep(0.5)
        subprocess.run(rb.VICE + ["screenshot", a.shot], check=True, capture_output=True)
        pal = palette()
    finally:
        subprocess.run(rb.VICE + ["quit"], capture_output=True)
    cols = colours(a.shot)
    total = sum(cols.values())
    want = sum(n for c, n in cols.items() if near(c, {pal[i] for i in WANT_IX}))
    decoy = sum(n for c, n in cols.items() if near(c, {pal[i] for i in DECOY_IX}))
    ran |= 128
    if want > 0.9 * total and decoy == 0:
        passed |= 128
    bad = 0
    for i, what in enumerate(CHECKS):
        bit = 1 << i
        state = "pass" if passed & bit else ("FAIL" if ran & bit else "not run")
        bad += state != "pass"
        print("  %-7s %s" % (state, what))
    for k, p1 in enumerate((0x37, 0x36, 0x35, 0x34, 0x33, 0x30)):
        print("  $01 = $%02x: $8000 %02x  $A000 %02x  $D020 %02x  $E000 %02x" % ((p1,) + tuple(s[4 * k:4 * k + 4])))
    print("  under the I/O: wrote a5, read %02x; $D020 with the I/O in %02x" % (s[24], s[25]))
    print("  screenshot %s: %d%% red/green, %d%% blue/yellow; most common %s" % (
        a.shot, 100 * want // total, 100 * decoy // total,
        ", ".join("#%02x%02x%02x" % c for c, _ in cols.most_common(3))))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
