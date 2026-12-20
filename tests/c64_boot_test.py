#!/usr/bin/env python3
"""c64_boot_test.py - the C64 cartridge's start (tools/bank/c64_boot.py) in x64sc.

A synthetic banked program: a resident PRG at $0801-$CFFF whose entry, $080D, is
`jmp $080D`; nonzero runs of 1, 255, 256, 257 and 512 bytes and random ones with
zero gaps, more than bank 0 and the first banks' tails hold, so the copy spills
into bank 63; and five bank overlays. tools/bank/c64_images.py makes the
cartridge and x64sc starts it with the EasyFlash's boot jumper. At the entry:
RAM at $0801-$7FFF and $C000-$CFFF equals the PRG, zeros included; $8000-$BFFF
shows bank 0; $00 = $2F, $01 = $37; the interrupt flag is clear. The overlays
must be intact in the image. Exit 0 pass, 1 fail.

usage: tests/c64_boot_test.py   (VICE_PORT picks the monitor port, default 6502)
"""
import os
import random
import socket
import struct
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import vice as vm  # noqa: E402

FIXED = ((0x0900, 1), (0x0A00, 255), (0x0C00, 256), (0x0E00, 257), (0x1000, 512))


def program(rng):
    mem = bytearray(0xD000 - 0x0801)
    stub = bytes.fromhex("0b080a009e32303631000000")      # 10 SYS2061
    mem[:len(stub)] = stub
    mem[0x080D - 0x0801:0x0810 - 0x0801] = bytes((0x4C, 0x0D, 0x08))   # jmp $080D
    for a, n in FIXED:          # pieces whose lengths sit on page boundaries
        mem[a - 0x0801:a - 0x0801 + n] = bytes(rng.randrange(1, 256) for _ in range(n))
    for lo, hi in ((0x1300, 0x8000), (0xC000, 0xD000)):
        a = lo
        while a < hi:
            n = min(rng.randrange(1, 600), hi - a)
            if rng.random() < 0.6:
                mem[a - 0x0801:a - 0x0801 + n] = bytes(rng.randrange(1, 256) for _ in range(n))
            a += n
    return struct.pack("<H", 0x0801) + bytes(mem)


def chips(crt):
    image, out, p = open(crt, "rb").read(), {}, 64
    while p < len(image):
        _, plen, _, bank, addr, size = struct.unpack(">4sIHHHH", image[p:p + 16])
        out[(bank, addr)] = image[p + 16:p + 16 + size]
        p += plen
    return out


def main():
    rng = random.Random(1987)
    port = int(os.environ.get("VICE_PORT", vm.DEFAULT_PORT))
    with socket.socket() as s:      # never quit an emulator someone else started
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((vm.HOST, port))
        except OSError as err:
            print("FAIL: choose a free VICE_PORT: %s" % err)
            return 1
    with tempfile.TemporaryDirectory() as d:
        prg = program(rng)
        open(os.path.join(d, "t.prg"), "wb").write(prg)
        overlays = {}
        for b, n in ((1, 0x3E00), (2, 0x3E80), (3, 0x3F00), (7, 0x3F80), (63, 0x1000)):
            body = bytes(rng.randrange(256) for _ in range(n - 16)) + bytes(16)   # trailing zeros
            overlays[b] = body
            open(os.path.join(d, "t_ov%d.prg" % b), "wb").write(struct.pack("<H", 0x8000) + body)
        crt, reu = os.path.join(d, "t.crt"), os.path.join(d, "t.reu")
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools/bank/c64_images.py"),
                            os.path.join(d, "t.prg"), crt, reu, "--reu-kb", "2048"],
                           check=True, capture_output=True, text=True)
        print(r.stdout.strip())
        if "63" not in r.stdout.split("bank(s)")[1].split("\n")[0]:
            print("FAIL: the copy did not reach bank 63")
            return 1
        c = chips(crt)
        for b, body in overlays.items():
            if (c[(b, 0x8000)] + c[(b, 0xA000)])[:len(body)] != body:
                print("FAIL: bank %d's overlay changed" % b)
                return 1
        subprocess.run([sys.executable, os.path.join(ROOT, "tools/vice.py"), "--port", str(port),
                        "launch", "--vice", "x64sc", "--crt", crt, "--headless", "--warp", "--",
                        "+easyflashjumper", "+easyflashcrtwrite"], check=True,
                       stdout=subprocess.DEVNULL)
        v = vm.Vice(port)
        try:
            deadline = time.time() + 60
            while True:
                regs = v.registers()
                if 0x080D <= regs.get("PC", 0) <= 0x080F:
                    break
                v.resume()
                if time.time() > deadline:
                    print("FAIL: never reached $080D (PC $%04X)" % regs.get("PC", 0))
                    return 1
                time.sleep(0.5)
            fails = []
            want = prg[2:]
            for lo, hi in ((0x0801, 0x8000), (0xC000, 0xD000)):
                got = v.mem_get(lo, hi - lo)
                bad = [lo + i for i in range(hi - lo) if got[i] != want[lo - 0x0801 + i]]
                if bad:
                    fails.append("%d bytes differ from $%04X" % (len(bad), bad[0]))
            if v.mem_get(0x8000, 0x4000) != c[(0, 0x8000)] + c[(0, 0xA000)]:
                fails.append("$8000-$BFFF is not bank 0 in 16 KB mode")
            zp = v.mem_get(0, 2)
            if zp != b"\x2f\x37":
                fails.append("$00/$01 = $%02X/$%02X" % (zp[0], zp[1]))
            flags = regs.get("FL", regs.get("P", 0))
            if flags & 0x04:
                fails.append("interrupts disabled (flags $%02X)" % flags)
            if fails:
                print("FAIL: " + "; ".join(fails))
                return 1
            print("c64 boot: PRG in RAM at $080D, bank 0, $01 = $37, IRQs on: pass")
            return 0
        finally:
            v.quit()


if __name__ == "__main__":
    sys.exit(main())
