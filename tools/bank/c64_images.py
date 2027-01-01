#!/usr/bin/env python3
"""Make EasyFlash and REU images from a banked C64 PRG's STEM_ovN.prg files.

Bank 0 gets the start (tools/bank/c64_boot.py): the cartridge loads the
resident PRG from its own free space and runs it, so the game starts at
power-on. The REU image is still loaded separately (VICE's -reuimage).
--no-boot leaves bank 0 empty. See docs/C64-SQUEEZE-PLAN.md, step 4.
"""
import argparse
from pathlib import Path
import struct
import subprocess
import sys

from c128_images import BANK, pack_banks
import c64_boot


def easyflash(cart, banks):
    # CRT 1.1, type 32, standard EasyFlash: EXROM 1, GAME 0 (Ultimax at reset).
    # Each bank has two 8 KB flash chips.
    image = bytearray(struct.pack(">16sIHHBB6x32s", b"C64 CARTRIDGE   ", 64, 0x0101, 32,
                                  1, 0, b"NETHACK-C64"))
    for bank in sorted(banks):
        for offset in (0, BANK // 2):
            start = bank * BANK + offset
            image += struct.pack(">4sIHHHH", b"CHIP", 16 + BANK // 2, 2, bank,
                                 0x8000 + offset, BANK // 2)
            image += cart[start:start + BANK // 2]
    return image


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("prg")
    ap.add_argument("crt_out", type=Path)
    ap.add_argument("reu_out", type=Path)
    ap.add_argument("--reu-kb", type=int, choices=(2048, 4096, 8192, 16384), default=4096,
                    help="size of VICE's REU in KB (default 4096)")
    ap.add_argument("--disk", help="RAM disk image to place at 2 MB (NH_DISK)")
    ap.add_argument("--no-boot", action="store_true",
                    help="leave bank 0 empty (the monitor boot loads the PRG itself)")
    ap.add_argument("--no-carry-scan", action="store_true",
                    help="skip carryscan.py, the check for compat #138's never-taken BCC")
    a = ap.parse_args()
    if not a.no_carry_scan:
        # compat #138 (repro r129): wrong code that showed only as a panic at start-up
        r = subprocess.run([sys.executable, str(Path(__file__).with_name("carryscan.py")),
                            a.prg])
        if r.returncode == 1:
            sys.exit("c64_images: the link has compat #138's shape (above): not made")
        if r.returncode:
            sys.exit("c64_images: carryscan.py failed (exit %d): not made" % r.returncode)
    if a.disk and a.reu_kb < 4096:
        ap.error("the RAM disk needs a 4 MB or larger REU")
    # nh_map subtracts 64 before multiplying by 16 KB. Far bank 66 + 4*n
    # consequently puts address A at n * 64 KB + A, even for A above $BFFF.
    ends = {}
    cart, reu, banks_c, banks_r = pack_banks(a.prg, 64, a.reu_kb, a.disk, ends)
    if not banks_c:
        ap.error("no EasyFlash banks found")
    if not a.no_boot:
        with open(a.prg, "rb") as f:
            n, size, used = c64_boot.build(cart, f.read(), ends)
        banks_c = sorted(set(banks_c) | {0} | set(used))
        print(f"start: the PRG's {size} bytes in {n} pieces, from bank(s) "
              f"{', '.join(map(str, used))}")
    a.crt_out.write_bytes(easyflash(cart, banks_c))
    a.reu_out.write_bytes(reu)
    print(f"{a.crt_out.name}: {len(banks_c)} cartridge bank(s); "
          f"{a.reu_out.name}: {len(banks_r)} REU bank(s)")


if __name__ == "__main__":
    main()
