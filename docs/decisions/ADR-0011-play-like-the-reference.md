# ADR-0011: Where a 16-bit `int` changes the game, play like the reference

- Status: accepted (2026-12-02; Jolyon: "keep going - happy with your recommendations")
- Date: 2026-12-01
- Deciders: Jolyon (+ Claude, who proposed it)

## Context
The C128 game and the host build (`tools/host-build.sh`, Unix NetHack 3.4.3 from the same
`port/` tree) use the same generator (`lrand48`, seeded by `srand48(time)`, ADR-0006) and
the same fixed clock on the C128 (`NH_FIXED_TIME`). With the host's clock pinned to that
time, both should play the same game for the same keys. On 2026-12-01 this was tried with a
bot game on the host and the same keys typed into fc64 in x128 (`tools/parity/`), comparing
the screen and the generator's 48-bit state after every command.

Two kinds of difference turned up.

1. **The order of a call's arguments.** C leaves it unspecified. gcc on x86-64 evaluates
   right to left; Oscar64 and clang go left to right. `mkstairs(somex(croom), somey(croom),
   ...)` draws two random numbers, and the down stairs of the first level landed elsewhere
   in the same room. Both orders are 3.4.3. The host build used for comparison is built with
   clang (`tools/host-build.sh --clang`). With it the first level is identical, character
   for character.
2. **A 16-bit `int`.** Oscar64's `int` is 16 bits. In `trap.c`, a monster that triggers a
   trap learns its type: `mtmp->mtrapseen |= (1 << (tt-1))` (lines 1687 and 1692; line 623 for
   a steed), with an `int` 1. Trap types run to 22, so for types 17 to 22 the shift is past the
   width of `int`, which is undefined in C: on the C128 the bit is never set. Type 16 (a level
   teleporter) gives `1 << 15`, -32768 as a 16-bit `int`, which widens to the `long` with bits
   15 to 31 set: one level teleporter teaches a monster every type from 16 up. `mfndpos()` (`mon.c`)
   tests the same bit with `1L <<`. On Unix a fox that has set off a magic trap (type 20) avoids
   the square afterwards; on the C128 it walks back onto it. Found by the comparison on
   command 70 of a bot game (Dlvl 2): the fox's `m_move()` drew an extra `rn2(12)` from its
   track check, and from then on the two games were one draw apart.

`mtrapseen` is a `long`: the code means a 32-bit bitmap and works on any `int` of 32 bits.
The game's behaviour should be 3.4.3's (ADR-0001: game logic stays NetHack's code), and this
is a case where the C64's `int` stops the code from doing what it says.

## Decision
1. Where NetHack's code depends on `int` being wider than 16 bits, and so plays differently
   on the C64 from the reference (the host build of the same `port/` tree with clang), change
   the source to give the reference's behaviour. Make the smallest change, here `1L` for `1`,
   with a comment pointing to this ADR. Each such fix is checked by the comparison: the replay
   matches past the point where it parted before.
2. The first fix: `trap.c` lines 623, 1687 and 1692. The other `1 << variable` uses in
   `port/` stay below bit 15 (checked 2026-12-01: artifact.c, mkmaze.c, muse.c, pickup.c,
   sp_lev.c and worn.c).
3. Differences the C standard leaves open, such as argument order, are not fixed. The
   reference is built so that it makes the C64's choice.

## Consequences
- Monsters on the C64 learn trap types 16-22 one by one as on Unix (level teleporters, magic
  portals, webs, statue traps, magic traps, anti-magic fields, polymorph traps), instead of
  never (17-22) or all at once (16).
- The C64's games are the reference's games for the same keys, as far as the comparison
  reaches. A difference it finds is a bug: of the compiler, of the port, or a 16-bit
  assumption like this one.
- Other 16-bit assumptions are hard to find by reading (a product that overflows `int`
  before it is widened, a `long` built from `int` parts). The comparison finds those that
  show up in play, given long enough games.
- Each fix changes a C64 game from that point on, so recorded C64 key sequences (the speed
  replays) are replayed against a new reference.

## Evidence / how to re-check
- `tools/host-build.sh --clang`, then `tools/parity/host.py OUT.json --cmds N --seed S`
  (a bot game on the host, the clock pinned, every key and screen logged, the generator's
  state from `tools/parity/rngtrace.c`); `tools/parity/replay.py OUT.json BUILD` (the same
  keys in x128; stops at the first command whose screen or generator state differs).
- 2026-12-01, fc64: seed 1, 222 commands, every screen the same (the game ends in a death
  on Dlvl 1). Seed 2: screens and state the same to command 69; at command 70 the C128 made
  11 draws to the host's 10. Single steps put it in step two; a checkpoint on `lrand48`'s
  stub showed the extra draw, `rn2(12)` from `m_move()` (bank 2, $a5eb); gdb on the host
  showed the fox's candidates (two, without the trapped square) and `mtrapseen` = 0x80000.

## Done
- 2026-12-02: `trap.c` lines 623, 1687 and 1692 (now 625, 1690, 1695) use `1L`, with a comment
  pointing here. `check_ansi.sh`, `host-build.sh` (gcc and `--clang`) and `host_smoke.py` pass.
- 2026-12-06: `monmove.c`'s two `pctload = (curr_mon_load(mtmp) * 100) / max_mon_load(mtmp)`
  (lines 753 and 1142) multiply by `100L`: a monster carrying more than 327 weight units made
  the product overflow, so its load came out negative and it went after objects it was too
  laden to want. Found by the comparison game r2 at command 2,519 (Dlvl 25): a horned devil,
  `likes_objs()` for its weapon attack, headed for an object at (25,17) on the C128 and for
  the hero at (6,11) on the host; the hero's track and `gettrack()` were the same on both,
  and gdb on the host showed the object search never entered. The other `* 100` products in
  `port/src` stay below 32,768 (`role.c`, `timeout.c`, `minion.c`, `objects.c`).
- 2026-12-12: the game's start time, `u.ubirthday`, cut to 16 bits in three places. With the
  fixed clock (1,795,348,800): `shknam.c`'s `nseed = (int)(u.ubirthday / 257)` is 6,985,792
  on the host and -26,560 on the C128, so a shopkeeper's name (and sex) came from a different
  place in the list; `shk.c`'s guess at an unidentified glass gem's price, `(int)u.ubirthday %
  otyp`, priced white, red, orange and yellow glass as the other gem; `read.c`'s worn T-shirt
  text took its seed from 16 bits of the clock. Now `long`, `long` and `unsigned long`
  (`wipeout_text()`'s seed too; its other caller passes 0). For any clock before 2038 the
  host computes the same values as before. Found by BotHack's game b1 at command 2,992 (Dlvl
  3): "Welcome to Massis' jewelers!" on the host, "Gheel's" on the C128, with the
  generator's state the same; the other two by reading every use of `u.ubirthday` (the rest
  are `long` already).
