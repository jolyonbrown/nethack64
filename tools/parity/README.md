# Comparing the C128 and C64 with the host game

ADR-0011. With the clock fixed, NetHack's game is a function of the keys typed. The
reference is the host build of the same `port/` tree compiled with clang
(`tools/host-build.sh --clang`). clang evaluates a call's arguments left to right, as
Oscar64 does, so for the same keys the reference and both ports should show the same screens
and draw the same random numbers. A difference is a bug: in the compiler, in the port, or
a place where NetHack's code assumes an `int` wider than the C64's 16 bits.

```sh
tools/host-build.sh --clang
tools/parity/host.py build/parity/g.json --cmds 1000 --seed 2      # a bot game on the host
tools/parity/replay.py build/parity/g.json build/bank-c128-fc64    # the same keys in x128
```

A build with `nethack.crt` selects the C64. Put the matching `nethack.prg`,
`nethack.reu`, `nethack.lbl` and `nethack.map` alongside it. Use a free
monitor port. The replay leaves x64sc running for inspection.

```sh
export VICE_PORT=6510
tools/parity/replay.py build/parity/s1.json build/bank-c64-sq7d
tools/vice.py screen
tools/vice.py quit
```

The [C64 boot sequence](../../docs/C64-SQUEEZE-PLAN.md#boot-a-linked-build)
uses the monitor to load the PRG. The C64 reads its 80×25 shadow from
RAM under I/O. It stops at a checkpoint on entry to `sys_waitkey` with
an empty keyboard buffer. The C128 keeps its VDC read and polling loop.
Wizard-mode Ctrl-T needs a binding in the C64 port. On sq7d the INST
code used by the C128 gives an unknown command.

`replay.py` stops at the first command whose screen or generator state differs from the
host's. To narrow that down:

- `replay.py LOG BUILD --stop N --extra k k` and `host_at.py LOG N k k` play the game to
  just before command N on each side, then single keys, printing screen and generator state.
- The host's draws are logged one per line in `build/parity/<tag>/draws.txt`: number, state,
  value, return addresses (offsets into the binary for `addr2line -f -e
  build/host-clang-install/nethackdir/nethack`).
- `brk.py BUILD KEYS ADDR` stops the C128 at ADDR (say, `lrand48@bankcall` in the map) for
  each draw while KEYS are typed and prints the caller's return address and bank.
- `host_at.py --gdb SCRIPT` runs the host game under gdb, for its locals.

`--role` gives the menu letters for role, race, gender and alignment, in that order and as
far as the game asks (default `vhn`, a human neutral Valkyrie; `wgm`, a gnome Wizard, male).
The keys are in the log's first entry, so `replay.py` types the same.

`--wizard` plays both sides in wizard mode (on the C128 by poking `flags.debug` at "Who are
you?"), where a death asks "Die?" and the bot says no.

Pieces: `vt.py` is the little of a VT100 the tty port uses; `rngtrace.c` replaces glibc's
`srand48`/`lrand48` (the same arithmetic) to log each draw; `wizpw.c` makes every passwd
lookup say "wizard" for `-D`. Work files go in `build/parity/`.

Scripted games: `--script 'K1|K2|...'` types commands (escapes allowed, '|' between
commands) and stops; `--bot-after` hands over to the bot for `--cmds` more. `--shop` makes
the bot a shopper (doors, pick up, pay, drop and sell), and `--yes-after REGEX` answers a
`--More--` whose message matches with a space and `y`, for a prompt that takes any key
(wizard mode's "You are currently 0 and require 20." before "adjust?"). On the C128, ^T is
typed as INST (`tools/vice.py`; PETSCII 20 is DEL in the key buffer, `src/hal/sys128.c`).
The two games of 2026-12-09 (the fixed clock makes the dungeon the same each time: Minetown
is Dlvl 8, "Lahinch's rare books" 3 left and 4 up of its first fountain):

```sh
# s1: a Tourist teleported to Minetown, then into the book shop: buys a scroll, pays, sells
tools/parity/host.py build/parity/s1.json --wizard --role tf --seed 11 --cmds 1000 \
    --script '\x16?\r>w|\x06|\x14 {hhhkkkk.|,|p|dm' --bot-after --shop
# q1: a Tourist at experience level 14 teleported to the quest's home, next to the leader,
# who gives her the quest; then the bot (down to Home 2)
tools/parity/host.py build/parity/q1.json --wizard --role tf --seed 12 --cmds 1500 \
    --script '#levelchange\r14\r|\x16?\r>y|\x06|\x14 \\h.|s' --yes-after 'require \d+' --bot-after
```

## A video of a game on the C128

`record.py` plays a `host.py` game's keys into x128 at real speed (no warp) and writes the VDC
display to an MP4, stamped with emulated time so the video shows the C128's own speed. It leaves
out the `v` sync keys (so the version line stays off the screen) and prints the generator's
state at the end beside the host's, to show the game was the same. Its docstring has the
command used for the n5 video of 2026-12-10 (fc90).

## A BotHack game (2026-12-12)

BotHack (github.com/krajj7/BotHack, the bot that ascended 3.4.3) plays the host build through
a bridge that logs, at every point where the game waits for a key, the keys it read since the
last one, the screen and the generator's state: the same log `host.py` writes. The bot, the
bridge (an LD_PRELOAD hooking `getc(stdin)`) and their patches live outside the repo. Two
things differ from a `host.py` game:

- BotHack needs options. The bridge makes the character and types them as `O` commands, so
  the C128 gets them as keys too; but fc90's options menu has a fourth page (17 window-port
  options the host's tty does not list: `is_wc_option()` misses them, through a far-fork
  compiler bug in `strcmp()`'s parameters, see docs/OSCAR64-COMPAT.md), so its letters
  differ. The log's options entry carries `c128_keys`, which `replay.py` types instead
  (needed only until a build with the fix).
- BotHack also remaps symbols (closed doors `]`, sinks `{`, ghosts `X`...), which only an
  options file can do. `symbols.py RC OUT.json` lists, for each glyph the file changes, the
  defaults it stands for; `replay.py --symbols OUT.json` lets a host glyph match those in the
  top line and the map (`bothack-symbols.json` is BotHack's).

```sh
tools/parity/replay.py b1.json build/bank-c128-fc90 --symbols tools/parity/bothack-symbols.json
```
