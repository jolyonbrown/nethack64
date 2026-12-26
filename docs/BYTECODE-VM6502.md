# The bytecode interpreter in 6502: first timings (2026-12-26)

The bytecode encoder (`docs/BYTECODE-ENCODER.md`) says NetHack's code would take 542,260
bytes as bytecode, 0.357 of native. This is the next question: how slow is it? A 6502
interpreter for that bytecode, generated from the game's own opcode map, runs 23 real
functions from `hacklib.c` (32 cases) in VICE. They are timed with the CIA against Oscar64's
native code for the same source, and against Oscar64's own byte code (`-bc`).

**Answer: 16.2 times slower than native across the bench; Oscar64's own byte code is 9.7
times slower. Every case gives native's result.** Our code for these functions is 0.55 of
native. Oscar64's byte code is 1.02 of native, so it saves nothing here.

## How it is measured

- `tools/bytecode/vm6502.py` generates the interpreter from the game's opcode map
  (`docs/data/bytecode-encoder-2026-12-26/opmap.json`, 393 forms). There is one
  specialised handler per form, with its fixed operands baked in; a super runs its parts
  back to back. `tools/bytecode/vm6502_rt.s` is the hand-written runtime:
  - entry from C, dispatch, calls and returns;
  - switch tables;
  - multiply, divide and shift routines;
  - native adapters for `strcpy` and `strchr`.

  360 of the 393 forms are implemented. The other 33, and the 32-bit min/max routines,
  trap.
- `tools/bytecode/vmbench.py --run` does the whole run:
  - encodes the 23 functions (and what they call) from the game's IR, with the game's
    opcode map;
  - links the interpreter, bytecode and data with ca65/ld65 at `$8000`;
  - generates a C harness and builds it with Oscar64 (`-Os -xb`, pin 132) together with
    `port/src/hacklib.c`;
  - boots it in headless VICE and reads the results.

  `--oscar-bc` builds the comparison side with `-bc` instead (the harness, case wrappers
  included, stays native; only the functions measured become byte code). `--count`
  counts the instructions executed instead of cycles.
- Each case puts its inputs into buffers and times the native call. It then times the
  bytecode call and compares the results: the return value, a returned pointer as an
  offset into its buffer (or NULL), and the whole of every buffer.
- Timing:
  - CIA 1 timers A and B chained, interrupts off, the screen blanked so there are no
    badlines, and the empty measurement subtracted.
  - Each column also subtracts its own cost of calling, from C, a function that returns 0:
    20 cycles native, 356 for Oscar64's byte code, 517 for ours (entry, two instructions,
    exit). The row "calls included" leaves that in.
  - A rebuild of the same code gives the same cycle counts. Moving code (page crossings)
    shifts them by about 1%.
- Both sides use near memory only. The encoder gives `char` loads through a pointer far
  space 6 (`farchars`, `$C100-$FFFF`). The bench reads those directly, where a real build
  would bank `$01` around them (as the native build does). Other far spaces trap.
- The cases include failures (`pmatch` and `strstri` that do not match, `strncmpi` of
  unequal strings) and `rounddiv`'s sign and rounding boundaries. The expected results are
  native's own, not independent ones.

## Speed

| Case | Instructions | Native | Ours | × native | Oscar64 `-bc` | × native |
|---|---:|---:|---:|---:|---:|---:|
| `digit('5')` | 5 | 12 | 342 | 28.5 | 371 | 30.9 |
| `letter('#')` | 10 | 6 | 723 | 120.5 | 466 | 77.7 |
| `highc('m')` | 9 | 9 | 619 | 68.8 | 480 | 53.3 |
| `lowc('M')` | 9 | 9 | 640 | 71.1 | 465 | 51.7 |
| `lcase("Hello World, THE QUICK…")` | 448 | 947 | 32866 | 34.7 | 18773 | 19.8 |
| `upstart("valkyrie")` | 18 | 22 | 1507 | 68.5 | 986 | 44.8 |
| `mungspaces("  a  long\tstring   wi…")` | 858 | 2095 | 61331 | 29.3 | 31410 | 15.0 |
| `eos("the quick brown fox ju…")` | 352 | 602 | 25321 | 42.1 | 9904 | 16.5 |
| `strkitten("abc", 'd')` | 41 | 110 | 3212 | 29.2 | 1544 | 14.0 |
| `xcrypt("Hello, adventurer! Wel…", "xxxxxxxxxxxxxxxxxxxxxx…")` | 1153 | 3732 | 84696 | 22.7 | 47468 | 12.7 |
| `onlyspace(" \t   \t  x")` | 54 | 377 | 6785 | 18.0 | 5931 | 15.7 |
| `tabexpand("a\tbc\tdef\tghij\tk")` | 593 | 6433 | 47037 | 7.3 | 24606 | 3.8 |
| `visctrl(3)` | 17 | 42 | 1258 | 30.0 | 834 | 19.9 |
| `ordin(23)` | 32 | 675 | 4217 | 6.2 | 1667 | 2.5 |
| `sgn(-5)` | 8 | 24 | 509 | 21.2 | 249 | 10.4 |
| `rounddiv(100000L, 7)` | 44 | 1547 | 10543 | 6.8 | 4832 | 3.1 |
| `rounddiv(-100000L, 7)` | 44 | 2183 | 10952 | 5.0 | 5410 | 2.5 |
| `rounddiv(21L, -6)` | 44 | 1125 | 10617 | 9.4 | 3159 | 2.8 |
| `rounddiv(20L, 6)` | 44 | 544 | 10238 | 18.8 | 2762 | 5.1 |
| `distmin(3, 4, 10, 20)` | 10 | 172 | 953 | 5.5 | 1082 | 6.3 |
| `dist2(3, 4, 10, 20)` | 26 | 219 | 2336 | 10.7 | 1661 | 7.6 |
| `dist2(0, 0, 150, 5)` | 25 | 1383 | 3930 | 2.8 | 2485 | 1.8 |
| `online2(1, 1, 5, 5)` | 23 | 117 | 1780 | 15.2 | 819 | 7.0 |
| `pmatch("*.c", "hacklib.c")` | 471 | 6284 | 40331 | 6.4 | 32696 | 5.2 |
| `pmatch("a*b*c?", "aXXbYYcZ")` | 395 | 4610 | 33573 | 7.3 | 25298 | 5.5 |
| `pmatch("*.c", "hacklib.h")` | 563 | 7719 | 48237 | 6.2 | 39642 | 5.1 |
| `strncmpi("Hello", "hELLo world", 5)` | 274 | 594 | 22526 | 37.9 | 15020 | 25.3 |
| `strncmpi("Hello", "help", 4)` | 223 | 478 | 18233 | 38.1 | 11958 | 25.0 |
| `strstri("The Gnomish Mines", "mines")` | 2623 | 3973 | 196573 | 49.5 | 99380 | 25.0 |
| `strstri("The Gnomish Mines", "sokoban")` | 1328 | 1457 | 92725 | 63.6 | 40640 | 27.9 |
| `fuzzymatch("long sword", "LongSword", " -", 1)` | 581 | 3322 | 48685 | 14.7 | 60386 | 18.2 |
| `fuzzymatch("long sword", "LongSword", " -", 0)` | 53 | 335 | 3994 | 11.9 | 5007 | 14.9 |
| **All 32** | 10378 | 51157 | 827289 | **16.2** | 497391 | **9.7** |
| All 32, calls included | | 51797 | 843833 | 16.3 | 508783 | 9.8 |

The tiny functions (`letter`, `lowc`) are mostly the call itself, which native does in a few
cycles; their ratios mean little. The weight is in the loops: `strstri` alone is a third of
our cycles.

## Size

The bench functions' code, in bytes. Native and Oscar64 `-bc` come from Oscar64's map, ours
from the encoder. Small functions favour native; the whole game's ratio is 0.357. The bench
numbers its functions and addresses locally. In the whole-game encoding, the same 23
functions take 1,025 bytes (Codex's count).

| Function | Native | Oscar64 `-bc` | Ours |
|---|---:|---:|---:|
| `digit` | 15 | 32 | 9 |
| `dist2` | 162 | 98 | 48 |
| `distmin` | 80 | 55 | 15 |
| `eos` | 30 | 32 | 14 |
| `fuzzymatch` | 105 | 128 | 70 |
| `highc` | 11 | 34 | 14 |
| `lcase` | 39 | 52 | 30 |
| `letter` | 26 | 44 | 16 |
| `lowc` | 11 | 33 | 16 |
| `mungspaces` | 126 | 121 | 56 |
| `online2` | 61 | 54 | 25 |
| `onlyspace` | 43 | 61 | 28 |
| `ordin` | 126 | 81 | 51 |
| `pmatch` | 194 | 140 | 76 |
| `rounddiv` | 190 | 128 | 82 |
| `sgn` | 25 | 33 | 11 |
| `strkitten` | 14 | 32 | 14 |
| `strncmpi` | 71 | 125 | 64 |
| `strstri` | 220 | 292 | 177 |
| `tabexpand` | 137 | 116 | 83 |
| `upstart` | 10 | 25 | 14 |
| `visctrl` | 49 | 88 | 47 |
| `xcrypt` | 99 | 99 | 50 |
| **All 23** | 1844 | 1903 (1.03) | 1010 (0.55) |

The interpreter itself is 15,181 bytes:
- 12,048 of handlers (360 forms, 33 bytes each on average);
- 2,109 of runtime;
- 1,024 of dispatch tables.

That is for the whole game's map. The encoder review estimated 24-70 KB for everything
outside the stream, and this sits at the low end of it, before any sharing of handler tails.

## Where the time goes

10,314 bytecode instructions run in the 32 cases, not counting each case's empty call:
80.2 cycles each. Native does the same work in 5.0 cycles per bytecode instruction. A
stack-machine instruction does very little work, so dispatch dominates:

- `next` costs 28 cycles: read the opcode, fetch both halves of the handler address, and
  write them into a `jmp`. Moving IP on costs another 11 (one-byte forms) or 16. So about
  40 of the 80 cycles are dispatch.
- The dispatch tables sit at `$B74D`, so many indexed reads cross a page and cost a cycle
  more. Escape forms dispatch twice.
- Handler bodies do the rest. `LDL` (push a local) is about 26 cycles, because the value
  stack lives in two pages indexed by X and frame slots are read through `(FP),y`.
- Calls and the long-arithmetic routines dominate a few cases (`rounddiv`, about 240
  cycles an instruction).

Known ways to get faster, none tried yet:

- keep IP's low byte in Y between instructions, so most instructions advance with `iny`;
- page-align the dispatch tables, and dispatch with `jmp (abs)` and a self-modified low
  byte, or thread the most common forms;
- keep the top of stack in zero page instead of the stack pages;
- run fewer instructions: more supers for the hot pairs of a play trace (the current map
  was picked for size).

Removing all of dispatch would still leave about 40 cycles of handler work, 8 times
native. Getting below that needs faster handlers or fewer instructions as well, so 8 times
is a target to measure against, not a forecast.

## What it means for the footprint plan

All-bytecode NetHack would be small but much slower. Whether that matters depends on where
play spends its time, which nothing has measured yet. The likely shape is a hybrid: the
functions play runs most stay native, and the rest (most of the 2,352) become bytecode.
The cost of crossing the boundary also matters. The bench's entry and exit from C cost
about 360 cycles beyond the two instructions run, a cost the real design would cut. A play
trace should record each function's own cycles and the boundary crossings, not only call
counts.

Next steps:

1. A trace of what play actually runs, to find the native/bytecode split and its size.
2. A speed pass on the interpreter (the list above), with this bench as the yardstick.
3. Before any real build, the blockers below, and the open problems from the encoder:
   - one data layout for both (clang and Oscar64 lay out `struct level` differently);
   - pointers that can be in either of two far spaces;
   - the call table's details.

## Review

Codex (gpt-6.3-astra, read-only) rebuilt and ran all three configurations in VICE and got
the same results ("the slowdown is real, the headline numbers are reproducible, and the
hybrid direction is sensible"; `docs/data/bytecode-vm6502-2026-12-26/codex-review.md`).

Taken:
- **Under `-bc` the case wrappers ran as byte code too**, adding 174-253 cycles a case to
  Oscar64's column (Codex's measurement). The wrappers are now native.
- **`dist2(0, 0, 200, 5)` overflowed** `int` (40,025), so it now uses 150.
- **More cases**: failures and `rounddiv`'s sign and rounding boundaries.
- **The table script checks** that the three runs have the same cases and that every one
  passed. `--run` now fails on any mismatch or trap.
- **Raw totals** ("calls included") are shown beside the calibrated ones.
- **The instruction count** leaves out each case's empty call.
- Two runtime bugs that the bench did not reach, both confirmed by Codex in synthetic VICE
  tests, are fixed:
  - **The sparse word-key `SWITCH`** added an entry's stride in two steps and lost a page
    carry (211 such switches in the game).
  - **A 2-, 4- or 8-byte access at an offset near 255** wrapped Y. Such offsets are now
    added into the pointer first; none occur in the game today.

  Neither fix has been re-run in a synthetic test here.

Blockers for a real build, from the same review:
- **Call depth.** `do_call` keeps 8 bytes per interpreted call on the hardware stack, so
  fewer than 32 nested calls fit. The continuation belongs in the frame.
- **Frame overflow.** `do_call`'s check ignores overflow of the size doubling, the
  subtraction's borrow and the bottom's low byte. The bench has 2,801 bytes of frames;
  `findtravelpath` alone needs 8,400.
- **The value stack.** It has 240 cells and no bounds checks. Each function's peak (the
  verifier knows it) should be checked at the call.
- **Function numbers.** Function indices above 255 trap, and the game has 2,432 directory
  entries. A wide lookup is needed.

## Found on the way

- Oscar64 segfaults compiling a call through a function pointer made from a constant
  under `-bc` (r123, compat #133). The harness calls the interpreter from `__asm`.
- Under `-bc` the program must leave `$0900-$09FF` free for Oscar64's byte-code dispatch
  page. A `main` region starting at `$0880` hangs at `$0900`.
- Oscar64 writes its own `.lbl` next to its output, so the interpreter's labels go to
  `vm.lbl`.

Data: `docs/data/bytecode-vm6502-2026-12-26/`:
- `results.json`: native and ours;
- `results-oscarbc.json`: Oscar64 `-bc`;
- `results-count.json`: instruction counts;
- `codex-review.md`.

The tables are regenerated by
`python3 tools/bytecode/vmtables.py docs/data/bytecode-vm6502-2026-12-26`.
