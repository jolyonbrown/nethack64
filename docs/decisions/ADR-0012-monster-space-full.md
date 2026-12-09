# ADR-0012: When the monsters' far space is full, no new monster

- Status: accepted (2026-12-08); option 1 built; option 5 deferred (2026-12-09)
- Date: 2026-12-06
- Deciders: Jolyon (+ Claude, who proposes it)

## Context
On the C128 a level's monsters, with their extensions and the level's engravings, live in far
space 7 (ADR-0009 point 7, T2.14; `port/sys/c64/c64heap.c`): the pages $81-$FF of a 16-bit
space whose lower half is near RAM (ADR-0009 point 2, the identity window). That is 127 pages
of 256 bytes. A plain monster is 80 bytes (`struct monst_s` on the C128) and takes a block of
the 80-byte class, three to a page, so the space holds at most 381 monsters, fewer when some
have extensions (a shopkeeper's 2,378 bytes take ten whole pages) or the level has engravings.
3.4.3 itself has no such limit: `makemon()` gives up only when no square is free.

The comparison game w5 (a wizard-mode bot, `tools/parity/`) reached it. On Dlvl 47 the hero
stood at 1 hit point, answering "Die?" with no, while spellcasters summoned nasties turn after
turn. At command 2,611 the C128 stopped with `panic("Monster space full; cannot get 80 bytes")`
and the machine reset. The host, under gdb (`makemon` counting `fmon`), had 344 monsters on that
level by the end of that command and 353 by turn 7,296, and was still summoning. The C128 at the panic (turn 7,295, held at `panic()`'s
entry, its RAM and REU saved): all 127 pages of space 7 were slab pages with blocks in use,
362 blocks in all (113 pages holding three each), no free block of the 80-byte class, and the
free blocks of other classes (24-88 bytes) in pages that also hold live ones. So it is the
space, not a leak or fragmentation: the host's level outgrows it too.

Ordinary play is far below the limit: the bot games measured on 2026-11-22 peaked at 201
monsters alive at once (`docs/data/heap-peak-2026-11-22.txt`), and no other comparison game
has come near it. But nothing in 3.4.3 stops a level from filling (a summoner, a cursed
bell, a scroll of create monster read confused), and a panic ends the game.

Options:
1. **No new monster when the space is full.** `makemon()` returns no monster, as it does when
   the level has no free square, and the callers already handle that (summoning, the random
   generation in `moveloop()`, `clone_mon()`, `m_initgrp()`). An engraving that finds no room
   is not made. The game differs from 3.4.3 only on a level holding about 370 monsters or more.
2. **A larger space.** Monsters reach only $8000-$FFFF because a far pointer below $8000 is near
   (the identity window). A space whose window were smaller (say $0000-$3FFF) would hold 48 KB,
   about 570 monsters; that is a change to the far runtime and the compiler (a per-space
   window), and every near object of a far type (`youmonst`, a local copy) would have to be
   placed below the window's end. It moves the limit; it does not remove it.
3. **Less per monster.** 80-byte blocks leave 16 bytes of each page unused (6%); a 64-byte
   `struct monst_s` would fit four to a page (508). Shrinking it means moving fields elsewhere:
   a large change for a quarter more room.
4. **Leave the panic.** The game ends where 3.4.3 would go on.
5. **Monsters only in space 7.** Engravings and the large extensions (a shopkeeper's 2,378 bytes,
   ten pages; a priest's; a vault guard's) go to a far space of their own, so the levels with
   shops and temples, where the limit is lowest, keep the 381. Cheaper than 2 or 3: a far
   space per kind of object is how the far runtime already works (ADR-0009).

3.4.3 has a limit too: its `alloc()` panics "Memory allocation failure; cannot get %u bytes" when
`malloc()` fails (`alloc.c`), which on the small machines of its day ended an endless summoning
the same way. The C128's limit is not the REU's size but the 16-bit far pointer: one space is
32 KB. A 24-bit pointer for monsters would remove it, at a cost in size and speed at every
monster access in the game; it is not proposed. Jolyon, 2026-12-08: "we should avoid a panic,
sure but do we have no options here? I assume the original game doesn't have this limit".

The C64 squeeze (ADR-0003) will have less memory, not more, so whatever is chosen there needs a
limit that fails gently.

## Decision
Option 1 now, option 5 as a follow-up; option 2 stays open if real games come near the limit.
Jolyon, 2026-12-08: "I think your recommendations all sound good to me".

When space 7 has no room, `makemon()` (and the other places that make a new monster:
`clone_mon()`, a renamed monster's copy in `do_name.c`, a tamed monster's in `dog.c`, a revived
corpse's in `mkobj.c`) behave as when no square is free, and `make_engr_at()` makes no
engraving. Restoring a level keeps the panic: a level that was saved fitted.

As built (2026-12-08): `nh_montry()` in `c64heap.c` returns 0 where `nh_monalloc()` panics;
`newmonst_try()` and `newengr_try()` use it on the C128 and are `newmonst()` and `newengr()` on
the host, whose `alloc()` never returns 0, so the host game is 3.4.3's. Each place:
- `makemon()`: no monster, and the allocation now comes before `propagate()`, so no birth is
  counted for a monster not made (`propagate()` draws no random numbers).
- `clone_mon()`: no clone; a tame minion's clone that finds no room for its copy with the
  priest extension stays untamed, as a clone does when the dice say so.
- `tamedog()`: not tamed (it returns 0, as for a shopkeeper or a quest leader).
- `christen_monst()`: the name is not given; the monster is returned unchanged.
- `get_mtraits()`: no copy, so `montraits()` makes no monster from a corpse or a statue; and
  when the copy was made but `makemon()` then finds no room, the copy is freed (3.4.3 leaves it,
  which a full space would keep).
- `make_engr_at()`: no engraving (any old one on the square is already gone, as in 3.4.3).

The ADR's first draft said the callers already handle "no monster". Two do not, because in
3.4.3 a `makemon()` at a square already found free cannot fail: `m_initgrp()` (a group's other
members) and `cloneu()` (the hero's clone). Both now stop there when `makemon()` returns 0.
`sp_lev.c`'s statues on Medusa's level also use `makemon()`'s result unchecked, at level
creation (a new level, with the space far from full); it is left as 3.4.3 has it.

Option 5 deferred (2026-12-09). Scoped before it was started, it costs more than the options
above said: the far-spaces compiler takes spaces 1-8 only (`#pragma farspace`), and all eight
are in use, so a space for engravings and extensions needs the compiler fork changed, 128 more
bytes of page table near (`nh_c128_low` is full: one cache frame fewer) and the translation
routines resident, and the extensions moved out of the monster's block (ESHK, EPRI, EGD, save
and restore, the copies in `clone_mon()`, `tamedog()`, `christen_monst()` and
`get_mtraits()`/`montraits()`). What it buys is mostly the shopkeepers' ten pages each (about
30 monsters per shop); a priest's or a vault guard's extension is a page or two, and w5's level
had none of them. Option 1 already keeps the game going. Jolyon chose "Defer it": it stays open,
to be looked at again in the C64 squeeze, which lays the memory out again anyway.

## Consequences
- A level on the C128 holds about 370 monsters at most (fewer with shopkeepers, priests,
  vault guards or many engravings); past that, summoning and random generation make nothing,
  quietly, instead of ending the game.
- Below the limit nothing changes. The comparison games match the host only up to the
  point where the host's level outgrows the space: w5 to command 2,610.
- `nh_monalloc()` gets a variant that may fail; the callers listed above test it.
- The C64 squeeze inherits the gentle failure.

## Evidence / how to re-check
- `tools/parity/replay.py build/parity/w5.json build/bank-c128-fc82 --stop 2611` with the
  command's keys in eight chunks (`--extra`); the eighth ends in the panic. The message is in
  RAM at $1A00 after the reset ("3.4.3 20261122: panic Monster space full; cannot get 80 bytes").
- `tools/parity/host_at.py --gdb SCRIPT build/parity/w5.json 2611 KEYS...` with a breakpoint on
  `makemon` that walks `level.monlist`: 344 monsters at the end of command 2,611, 353 at
  turn 7,296.
- The same replay with `REU_WRITE=1` and `BRK_HOLD=panic tools/parity/brk.py ... c016:panic`
  (fc82's `panic`), then the RAM saved through the monitor and x128 quit: `nh_heaps` at $477A
  (space 7: `lo` = `hi` = $100, no unused page) and space 7's table of pages (its page $80,
  through the page table at $0D80 or the REU at $130000 + address).
- As built (fc88, then fc89 with `clone_mon()` restructured): the same replay of w5 with
  `--stop 2611` and the host's keys for commands 2,611-2,664 in 434 chunks (`--extra`, passed
  through a Python `subprocess` so that spaces and escapes survive): no panic and no
  `impossible()`; the game plays every command, on Dlvl 47 and then, after the hero's confused
  level teleport at 2,641, on Dlvl 2 (the host's went to Dlvl 38: from 2,611 the C128 makes no
  monster where the host made one, so the random numbers part). fc88 and fc89 give the same
  screens and generator states throughout. r1 on fc89 still matches the host for all 3,001
  commands.
