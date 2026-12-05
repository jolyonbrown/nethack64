# tools/parity: does the C128 play the reference's game?

ADR-0011. With the clock fixed, NetHack's game is a function of the keys typed. The
reference is the host build of the same `port/` tree compiled with clang
(`tools/host-build.sh --clang`). clang evaluates a call's arguments left to right, as
Oscar64 does, so for the same keys the reference and the C128 should show the same screens
and draw the same random numbers. A difference is a bug: in the compiler, in the port, or
a place where NetHack's code assumes an `int` wider than the C64's 16 bits.

```sh
tools/host-build.sh --clang
tools/parity/host.py build/parity/g.json --cmds 1000 --seed 2      # a bot game on the host
tools/parity/replay.py build/parity/g.json build/bank-c128-fc64    # the same keys in x128
```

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
