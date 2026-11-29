#!/usr/bin/env python3
"""play_c128.py - play the whole game in a VICE window: x128, the Magic Desk 128 cartridge, a 4 MB REU.

usage: tools/play_c128.py [BUILD_DIR] [--fresh] [--port N]

BUILD_DIR is a linked whole-game build (nethack.prg, nethack.md128, nethack.reu; default: the
newest build/bank-c128-* that has all three). The game runs at real speed; VICE's Alt+W
toggles warp. Keys: RUN/STOP is ESC, the left arrow is `_`.

Saves, bones, the high-score list and the log live on the REU RAM disk (port/sys/c64/c64sys.c).
VICE writes the REU back to build/play-c128/player.reu when it exits; the next launch starts
from the build's own REU image (its code banks and far data as linked) and carries over only
the player's files from the last one, so a save outlives VICE and a new build. --fresh drops
them. A binary monitor listens on --port (6510), away from the self-tests' 6502, so a stuck
game can be looked at with `VICE_PORT=6510 tools/vice.py screen --vdc`.
"""
import argparse
import glob
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools", "data"))
sys.path.insert(0, os.path.join(ROOT, "tests", "spikes"))
import reudisk  # noqa: E402
import run_c128  # noqa: E402

DISK = 0x200000         # the RAM disk's place in the REU (c64sys.c NH_DISK)
STATE = os.path.join(ROOT, "build", "play-c128")
NEED = ("nethack.prg", "nethack.md128", "nethack.reu")


def newest_build():
    dirs = [d for d in glob.glob(os.path.join(ROOT, "build", "bank-c128-*"))
            if all(os.path.exists(os.path.join(d, f)) for f in NEED)]
    if not dirs:
        sys.exit("no linked whole-game build in build/ (tools/bank/build_c64.py --target c128)")
    return max(dirs, key=lambda d: os.path.getmtime(os.path.join(d, "nethack.prg")))


def players_files(img):
    """The files the player made: saves, bones, the scores and the log. A level file
    (NAME.N, left by a game that did not end cleanly) belongs to no game that can resume."""
    keep = []
    for name, data in reudisk.read_files(img[DISK:]):
        if re.search(r"\.\d+$", name) and not name.startswith("bon"):
            continue
        keep.append((name, data))
    return keep


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("build", nargs="?")
    ap.add_argument("--fresh", action="store_true", help="forget the saves and scores kept so far")
    ap.add_argument("--port", type=int, default=6510)
    a = ap.parse_args()
    d = os.path.abspath(a.build) if a.build else newest_build()
    for f in NEED:
        if not os.path.exists(os.path.join(d, f)):
            sys.exit("%s: no %s" % (d, f))

    base = bytearray(open(os.path.join(d, "nethack.reu"), "rb").read())
    shipped = reudisk.read_files(base[DISK:])
    os.makedirs(STATE, exist_ok=True)
    player = os.path.join(STATE, "player.reu")
    mine = []
    if os.path.exists(player) and not a.fresh:
        shutil.copyfile(player, player + ".prev")
        mine = players_files(open(player, "rb").read())
    names = {n for n, _ in shipped}
    theirs = dict(mine)
    # the build's files, the player's scores and log in place of the empty ones, then the rest
    files = [(n, theirs.get(n, data) if n in ("record", "logfile") else data) for n, data in shipped]
    files += [(n, data) for n, data in mine if n not in names]
    disk, _ = reudisk.build(files)
    base[DISK:DISK + len(disk)] = disk
    open(player, "wb").write(base)
    carried = [n for n, _ in mine if n not in names] + [n for n in ("record", "logfile") if theirs.get(n)]
    print("build: %s" % os.path.relpath(d, ROOT), flush=True)
    print("kept from last time: %s" % (", ".join(carried) or "nothing"), flush=True)

    args = ["x128", "-binarymonitor", "-binarymonitoraddress", "ip4://127.0.0.1:%d" % a.port,
            "-reu", "-reusize", "4096", "-reuimage", player, "-reuimagerw"]
    args += run_c128.rom_args()
    args += ["-cartmd128", os.path.join(d, "nethack.md128"),
             "-autostartprgmode", "1", "-autostart", os.path.join(d, "nethack.prg")]
    print("starting x128: the game is in the 80-column (VDC) window; the first level takes "
          "about half a minute", flush=True)
    return subprocess.call(args)


if __name__ == "__main__":
    sys.exit(main())
