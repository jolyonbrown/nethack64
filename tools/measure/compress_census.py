#!/usr/bin/env python3
"""compress_census.py - how small the REU RAM disk's files could be (a measurement only).

usage: tools/measure/compress_census.py IMG --zx0 PATH [--json OUT]
       tools/measure/compress_census.py --banks BUILD --zx0 PATH [--json OUT]

Reads the RAM disk image (tools/data/reudisk.py), undoes makedefs' xcrypt() on the rumours,
the oracles and the quest text (so the numbers are for the plain text), and compresses each
file, whole and in independent chunks of 1, 2, 4 and 8 KB, with ZX0 (a format with small,
fast 6502 decompressors; PATH is its compressor, https://github.com/einar-saukas/ZX0) and,
for reference, with LZMA and zlib at their best settings, which a C64 would not use.
Chunks are what random access needs: getrumor() seeks to a random byte offset, and the
quest text is found by stored offsets, so a reader decompresses only the chunk it seeks
into. Also: the 4 KB blocks the files take today, and the special levels as one archive.
--banks BUILD instead compresses each code bank of a whole-game build (nethack_ovN.prg, the
used part), one bank at a time as a loader would, and the cartridge and REU halves whole
with LZMA for reference.
Nothing here changes the game; FOOTPRINT-PANEL.md's experiment 2.
"""
import argparse
import json
import lzma
import os
import re
import subprocess
import sys
import tempfile
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data"))
import reudisk  # noqa: E402

BLK = 4096
CHUNKS = (1024, 2048, 4096, 8192)
CRYPTED = ("rumors", "oracles", "quest.dat")
TEXT = re.compile(rb"^[\x0a\x20-\x7f]*$")
HEXLINE = re.compile(rb"^[0-9a-fA-F ,]*$")


def xcrypt(line):
    """makedefs' xcrypt(): its own inverse, restarted on each line."""
    out, mask = bytearray(), 1
    for c in line:
        if c & (32 | 64):
            c ^= mask
        out.append(c)
        mask <<= 1
        if mask >= 32:
            mask = 1
    return bytes(out)


def plain(name, data):
    """The file with its encrypted lines decrypted. The quest file's binary header (all
    before the last byte that cannot be text), the rumour and oracle files' first line
    (makedefs' "do not edit" comment, written plain) and their hex offset lines are left
    alone. The length is unchanged, so every stored offset holds."""
    if name not in CRYPTED:
        return data
    start = data.index(b"\n") + 1
    if name == "quest.dat":
        bad = [i for i, c in enumerate(data) if not (c in (9, 10) or 32 <= c < 128)]
        start = bad[-1] + 1 if bad else 0
    lines = data[start:].split(b"\n")
    body = b"\n".join(l if HEXLINE.match(l) else xcrypt(l) for l in lines)
    assert len(body) == len(data) - start
    return data[:start] + body


def zx0(path, data, cache={}):
    if not data:
        return 0
    if data in cache:
        return cache[data]
    with tempfile.TemporaryDirectory() as d:
        src, dst = os.path.join(d, "in"), os.path.join(d, "in.zx0")
        open(src, "wb").write(data)
        subprocess.run([path, "-f", src, dst], check=True, capture_output=True)
        n = os.path.getsize(dst)
    cache[data] = n
    return n


def chunked(path, data, size):
    return sum(zx0(path, data[i:i + size]) for i in range(0, len(data), size))


def banks(build, path):
    """The code banks only: the map's nhbank_N sections (the far spaces' data files are
    nethack_ovN.prg too)."""
    code = {int(m.group(1)) for m in re.finditer(r"DATA, nhbank_(\d+)$",
                                                 open(os.path.join(build, "nethack.map")).read(), re.M)}
    rows = []
    for f in os.listdir(build):
        m = re.match(r"^nethack_ov(\d+)\.prg$", f)
        if m and int(m.group(1)) in code:
            data = open(os.path.join(build, f), "rb").read()[2:]
            rows.append({"bank": int(m.group(1)), "size": len(data), "zx0": zx0(path, data)})
    rows.sort(key=lambda r: r["bank"])
    out = {}
    for label, rs in (("cartridge (1-63)", [r for r in rows if r["bank"] <= 63]),
                      ("REU (64-)", [r for r in rows if r["bank"] > 63])):
        whole = b"".join(open(os.path.join(build, "nethack_ov%d.prg" % r["bank"]), "rb").read()[2:]
                         for r in rs)
        n, z = sum(r["size"] for r in rs), sum(r["zx0"] for r in rs)
        lz = len(lzma.compress(whole, preset=9 | lzma.PRESET_EXTREME))
        print("%-18s %3d banks, %8d bytes used; zx0 bank by bank %8d (%.2f); lzma whole %8d (%.2f)"
              % (label, len(rs), n, z, z / n, lz, lz / n))
        out[label] = {"banks": len(rs), "size": n, "zx0": z, "lzma": lz}
    return {"banks": rows, "totals": out}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("img", nargs="?")
    ap.add_argument("--banks")
    ap.add_argument("--zx0", required=True)
    ap.add_argument("--json")
    a = ap.parse_args()
    if a.banks:
        res = banks(a.banks, a.zx0)
        if a.json:
            json.dump(res, open(a.json, "w"), indent=1)
        return
    files = reudisk.read_files(open(a.img, "rb").read())
    rows = []
    for name, data in files:
        if not data:
            continue
        p = plain(name, data)
        row = {"name": name, "size": len(data), "blocks": -(-len(data) // BLK) * BLK,
               "zx0": zx0(a.zx0, p), "lzma": len(lzma.compress(p, preset=9 | lzma.PRESET_EXTREME)),
               "zlib": len(zlib.compress(p, 9)),
               "zx0_as_stored": zx0(a.zx0, data) if name in CRYPTED else None}
        for c in CHUNKS:
            row["zx0_%dk" % (c // 1024)] = chunked(a.zx0, p, c)
        rows.append(row)
    lev = [r for r in rows if r["name"].endswith(".lev")]
    other = [r for r in rows if not r["name"].endswith(".lev")]
    levcat = b"".join(plain(n, d) for n, d in files if n.endswith(".lev"))
    keys = ["size", "blocks", "zx0", "zx0_1k", "zx0_2k", "zx0_4k", "zx0_8k", "lzma", "zlib"]

    def line(label, rs):
        print("%-14s" % label + "".join("%10d" % sum(r[k] for r in rs) for k in keys))
    print("%-14s" % "file" + "".join("%10s" % k for k in keys))
    for r in other:
        print("%-14s" % r["name"] + "".join("%10d" % r[k] for k in keys) +
              ("   (as stored, encrypted: zx0 %d)" % r["zx0_as_stored"] if r["zx0_as_stored"] else ""))
    line("other files", other)
    line("%d levels" % len(lev), lev)
    line("all", rows)
    solid = {"size": len(levcat), "zx0": zx0(a.zx0, levcat),
             "zx0_4k": chunked(a.zx0, levcat, 4096),
             "lzma": len(lzma.compress(levcat, preset=9 | lzma.PRESET_EXTREME))}
    print("levels as one archive: %(size)d bytes; zx0 whole %(zx0)d, in 4 KB chunks %(zx0_4k)d, "
          "lzma %(lzma)d" % solid)
    if a.json:
        json.dump({"files": rows, "levels_solid": solid}, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
