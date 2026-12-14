#!/usr/bin/env python3
"""Make EasyFlash and REU images from a banked C64 PRG's STEM_ovN.prg files.

The resident PRG is loaded separately in VICE. Leave bank 0 empty for a
future cartridge loader. See docs/C64-SQUEEZE-PLAN.md, step 4.
"""
import argparse
from pathlib import Path
import struct

from c128_images import BANK, pack_banks


def easyflash(cart, banks):
    # CRT 1.1, type 32, standard EasyFlash. Each bank has two 8 KB flash chips.
    image = bytearray(struct.pack(">16sIHH8x32s", b"C64 CARTRIDGE   ", 64, 0x0101, 32,
                                  b"NETHACK-C64"))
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
    a = ap.parse_args()
    if a.disk and a.reu_kb < 4096:
        ap.error("the RAM disk needs a 4 MB or larger REU")
    # nh_map subtracts 64 before multiplying by 16 KB. Far bank 66 + 4*n
    # consequently puts address A at n * 64 KB + A, even for A above $BFFF.
    cart, reu, banks_c, banks_r = pack_banks(a.prg, 64, a.reu_kb, a.disk)
    if not banks_c:
        ap.error("no EasyFlash banks found")
    a.crt_out.write_bytes(easyflash(cart, banks_c))
    a.reu_out.write_bytes(reu)
    print(f"{a.crt_out.name}: {len(banks_c)} cartridge bank(s); "
          f"{a.reu_out.name}: {len(banks_r)} REU bank(s)")


if __name__ == "__main__":
    main()
