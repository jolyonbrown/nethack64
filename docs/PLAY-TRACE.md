# The play trace: where play spends its time (2026-12-26)

The bytecode interpreter runs NetHack's code 16 times slower than native, at 0.36 of the
size (`docs/BYTECODE-VM6502.md`). A hybrid would keep the code play runs most native and
make the rest bytecode. This trace asks how much native code such a split needs. It
measures which functions eleven recorded games run, and how often. It estimates their C64
cost from the host's instruction counts.

**Answer, from a model: play's time is concentrated in a small native set. Under the
model, keeping about 150 KB of the game's code native gives 1.4 times all-native over the
ten training games. Most games held out of the choice stay under 2 times, but a game whose
time goes to one hot spot the others lack does not (s1, the shop: 4 times). The C64 replays
show the model's game code is only 14 to 16% of the C64's elapsed time in n5 and q1. What
the rest is has not been measured; that is the next step (the platform's timing).**

Codex reviewed it (`docs/data/play-trace-2026-12-26/codex-review.md`). What it changed is
below, under "Codex's review"; the biggest correction is that `dist2` on the C64 already
avoids the multiply this trace first blamed.

## How it is measured

- **The games.** The recorded games of `tools/parity/` (`build/parity/*.json`): host
  games of the same `port/` tree. Typing their keys again plays the same game. Eleven of
  them:
  - n4, n5, n6, n9, n12 and n14: ordinary play by the parity bot, 358 to 667 commands each;
  - b1: BotHack's ordinary play, 19,744 commands;
  - s1: wizard mode, a Tourist sent to Minetown's shops;
  - q1: wizard mode, the quest's home, most commands a cast of force bolt (`Fl`);
  - r1 and r2: wizard mode, the bot sent deep, 3,001 commands each.
- **The trace.** `tools/host-build.sh --clang-cg` is `--clang`'s build with no inlining
  and no sibling calls, so that each C call is a call on the C64 too.
  `tools/measure/trace/play_trace.py` types a game's keys into it under valgrind's
  callgrind. After each command it checks the generator's state against the log's.
  - Every logged state matched. Each game's last entry, its end, has no state to check.
  - b1's commands have no sync key, so the generator alone keeps it in step. That does
    not show that a command drawing no random number had finished, and the screen is not
    compared.
  - callgrind writes each function's own instructions (per instruction), its calls and
    its call edges.
- **Host instructions to C64 cycles.** `tools/measure/trace/calibrate.py` runs the
  bytecode bench's 32 cases on the same build's `hacklib.o`, each alone under callgrind.
  The C64 side is those cases' native timings in VICE, less the bench's 20-cycle empty
  call. Instructions are put in classes, since a host multiply or divide is one
  instruction and the 6502's a routine (`insclass.py`). A cost per class is fitted, by
  least squares in the log of each case's ratio:

  | Class | C64 cycles per host instruction | Fitted on |
  |---|---:|---|
  | everything else | 4.6 | 23 functions |
  | multiply by a constant | 181 | `ordin` only |
  | other multiplies | 266 | `rounddiv`, `dist2` |
  | divides | 805 | `rounddiv` only |
  | calls | 2.7 | |

  These are workload proxies, not measurements. Per case, fitted over measured has a
  median of 1.08 and ranges from 0.22 to 6.07. The multiply and divide weights each rest
  on one or two functions.
- **The split.** `tools/measure/trace/split.py`.
  - **Costs.** A function costs its estimated native cycles if native, and 16.2 times
    that as bytecode (the bench's aggregate; per function it ranged from 2.8 to 120).
    A call costs 360 cycles more when it crosses between native and bytecode (the
    bench's entry and exit), or 200 within bytecode (assumed; not measured).
  - **The greedy.** It starts from all bytecode. The next function to go native is the
    one saving the most cycles per byte added (its native size less its bytecode size),
    with the crossing costs recomputed after each.
  - **Weighting.** The games count alike: each is scaled by its own all-native cost.
  - **Sizes.** Native sizes come from the near2 build's map
    (`build/bank-c64-near2/nethack.error.map`, far pragmas off). Bytecode sizes come from
    the encoder (`docs/data/bytecode-encoder-2026-12-26/results.json`).
- **Left out.**
  - libc's work for the game: on the C64 that is Oscar64's runtime, native in any split.
    No crossing cost is charged for calls into it.
  - The host's own platform code (`termcap.c`, whose place `video.c` takes): 0.1 to 3.6%
    of a game, counted native in every split.
  - The parity tools' random-number logger (a backtrace a draw), with no C64 cost put in
    its place: `lrand48` is about 1,178 cycles a call (`docs/RAM-PLAN.md`), which is about
    20 s of n5.
- **The C64 itself.** `tools/parity/replay.py --clock` replays a game on the C64 build
  (sq7h) and reads the KERNAL's jiffy clock before and after each command's keys. The
  emulator is stopped at both readings, so the interval holds the game's work and its
  interrupts, not the tool's.

## Where the time goes (the model)

Over the ten parity games, each weighted alike, as a share of the model's all-native
time:

| Function | File | Share | Cumulative | Calls | Native bytes | Bytecode bytes |
|---|---|---:|---:|---:|---:|---:|
| `dist2` | hacklib.c | 11.8% | 11.8% | 6,070,308 | 162 | 50 |
| `m_move` | monmove.c | 7.2% | 19.0% | 175,260 | 8,977 | 4,615 |
| `mfndpos` | mon.c | 6.9% | 25.9% | 158,676 | 2,500 | 1,491 |
| `rn2` | rnd.c | 4.7% | 30.6% | 558,029 | 29 | 13 |
| `topl_putsym` | topl.c | 4.5% | 35.1% | 2,277,911 | 328 | 169 |
| `vision_recalc` | vision.c | 4.0% | 39.1% | 7,150 | 3,529 | 1,361 |
| `newsym` | display.c | 2.9% | 42.0% | 470,909 | 4,706 | 1,864 |
| `is_pool` | dbridge.c | 2.7% | 44.7% | 1,549,787 | 80 | 51 |
| `is_lava` | dbridge.c | 2.5% | 47.2% | 1,466,894 | 74 | 49 |
| `getpos` | do_name.c | 2.2% | 49.4% | 361 | 1,617 | 618 |

The concentration is the strongest result: distance, monster movement, vision, the
random number generator and the screen. Many are tiny predicates called millions of
times, so calls matter as much as the work in them.

Some of these shares are the host's code, not the C64's. On the C64:
- `dist2` looks squares up in a table (`port/src/hacklib.c`, `#ifdef C64`) instead of
  multiplying. The host multiplies, and the model charges multiply weights for it, so
  its share here is too high. At the bench's 239 cycles a call it would be about half,
  and s1's 28% instead of 49% (Codex's check).
- `isok` is an inline (`nh_isok`, `port/include/hack.h`).
- `levl[x][y]` goes through a table of column addresses, where the host multiplies by its
  168-byte column stride. That stride is 91% of the host's multiplies by a constant in play.

## The split (the model)

Native bytes kept against the game code's slowdown, all ten games weighted alike, the
split chosen on them:

| Native code | Functions | Slowdown |
|---:|---:|---:|
| none (all bytecode) | 0 | 16.6 |
| 29 KB | 88 | 5.3 |
| 57 KB | 129 | 3.25 |
| 104 KB | 214 | 1.92 |
| 152 KB | 253 | 1.40 |
| 206 KB | 342 | 1.14 |
| 304 KB | 524 | 1.04 |

The greedy budgets the bytes added over bytecode, not the native bytes in the table. The
152 KB set adds 94 KB, which with the stream (542,260 bytes) and the interpreter and
tables (24 to 70 KB) comes to 660 to 706 KB. The 0.45 build line (683,172) falls in that
range, so a hybrid's footprint needs its own check.

**Tried on games it was not chosen on.** Each game is scored with the split chosen on the
other nine. b1 is scored with the split chosen on all ten, since none of them is b1:

| Held out | ~100 KB | ~150 KB | ~200 KB | ~300 KB |
|---|---:|---:|---:|---:|
| n4 | 5.07 | 4.68 | 1.14 | 1.06 |
| n5 | 2.09 | 1.55 | 1.13 | 1.04 |
| n6 | 2.06 | 1.50 | 1.12 | 1.03 |
| n9 | 2.17 | 1.61 | 1.15 | 1.05 |
| n12 | 1.93 | 1.42 | 1.08 | 1.02 |
| n14 | 1.71 | 1.32 | 1.03 | 1.01 |
| q1 | 2.27 | 1.89 | 1.39 | 1.06 |
| r1 | 2.05 | 1.59 | 1.20 | 1.05 |
| r2 | 2.17 | 1.70 | 1.43 | 1.21 |
| s1 | 4.10 | 4.01 | 3.97 | 3.92 |
| b1 (BotHack, 19,744 commands) | 1.91 | 1.49 | 1.31 | 1.15 |

Most held-out games are 1.3 to 1.9 at about 150 KB. Two show what goes wrong:

- **n4: a sharp cutoff.** One function, `getpos` (1,617 bytes), is 23% of n4's cost, and
  the split reaches it between 150 and 200 KB. At the point where it goes native, n4
  falls from 4.9 to 1.4.
- **s1: a hot spot no other game has.** Its pet's path-finding, `can_reach_location`, is
  hot nowhere else, so no split chosen elsewhere keeps it native.

Either needs a rule beyond the ranking: more games in the choice, or keeping native
whatever any game spends a large share in.

The sizes matter too. Codex reran the choice with sq7h's map sizes, under a 150,000-byte
cap:

| Scored | near2's sizes | sq7h's sizes |
|---|---:|---:|
| the ten games | 1.43 | 1.57 |
| n4, held out | 1.37 | 5.05 |
| b1, held out | 1.46 | 1.52 |

Native sizes are also matched by name only. Two static functions of the same name get
the sum of both, and 41 of the 257 functions chosen have no native size and are given an
estimate.

**How much the assumptions matter** (the ten games, chosen on themselves, before the
calibration's empty-call correction):

| Bytecode ratio, crossing, bytecode call | 29 KB | 58 KB | 104 KB | 147 KB | 206 KB |
|---|---:|---:|---:|---:|---:|
| 16.2, 360, 200 (the default) | 5.36 | 3.26 | 1.93 | 1.43 | 1.15 |
| 16.2, 100, 100 | 5.10 | 3.08 | 1.82 | 1.38 | 1.13 |
| 16.2, 360, 400 | 5.44 | 3.31 | 1.94 | 1.44 | 1.15 |
| 8, 360, 200 | 3.22 | 2.20 | 1.49 | 1.24 | 1.08 |
| 8, 100, 100 | 2.96 | 2.00 | 1.40 | 1.19 | 1.06 |

The call costs hardly change the average, but they matter for one game: s1 held out goes
from 4.16 to 3.61 at about 140 KB with cheaper calls. The interpreter's own speed matters
everywhere. At 8 times native, the target `docs/BYTECODE-VM6502.md` names for a dispatch
pass, about 100 KB native gives 1.4.

## The C64 today

Three of the games were replayed on the C64 build sq7h with the jiffy clock. Every
command clocked gave the same screen and generator state as the host's; the last
command, the game's end, is not clocked.

| Game | Commands clocked | C64 time | Median a command | Model's game code, all native | Its share |
|---|---:|---:|---:|---:|---:|
| n5 | 666 | 1,107 s | 0.60 s | 174 s | 0.16 |
| s1 | 1,007 | 10,350 s | 2.98 s | 4,929 s | 0.48 |
| q1 | 1,506 | 8,911 s | 5.70 s | 1,242 s | 0.14 |

The model's cycles are taken at 0.985 MHz. The first command (character creation and the
first level) is 61 s in n5 and 117 s in s1 and q1. Each command includes the parity
tools' `v`, which writes the version line. Only n5 is ordinary play.

The model's near-native game code is 14 to 16% of the C64's time in n5 and q1. The rest
is a residual, not a measurement. It holds:
- the platform: far data, REU bank loads and calls, the 80-column bitmap;
- the model's own error;
- work the model leaves out, the random-number generator among it;
- interrupts.

If that residual stayed fixed, the held-out splits would make the C64 this many times as
slow as today:

| Game | All bytecode | ~100 KB | ~150 KB | ~200 KB | ~300 KB |
|---|---:|---:|---:|---:|---:|
| n5 | 3.45 | 1.17 | 1.09 | 1.02 | 1.01 |
| q1 | 3.13 | 1.18 | 1.12 | 1.06 | 1.01 |
| s1 | 8.55 | 2.47 | 2.44 | 2.42 | 2.39 |

That is a conditional scenario, not a forecast: a bytecode build would change the
platform too (where code lives, what is fetched from the REU).

## What it means

- **A hybrid looks viable, on this model.** Play's time sits in a few hundred functions,
  and a native set of about 150 KB covers most of it in most games. Whether that set fits
  beside the bytecode needs a footprint check.
- **The C64's time is mostly not the model's game code.** Measuring where it goes comes
  next: a profile of the real build by function, its runtime and platform code included.
  That profile also replaces this model's host-to-C64 estimates with the C64's own
  cycles, and shows whether anything there, the 16-bit multiply included, is worth
  hand-written assembly.
- **Hot spots that only some games have** (s1's pet, n4's `getpos`) need a rule beyond
  the ranking.

## Codex's review

It reproduced every leave-one-out row and the greedy's whole order. It found no parsing
error in the eleven profiles: their totals, call targets and instruction addresses all
check against `objdump`. It found the clock's window sound. Taken:

- **`dist2` already has a square table on the C64.** The multiply recommendation of the
  first draft is withdrawn, and the share above is marked as the host's.
- **The calibration is narrower than described.** The table now says which functions
  each weight rests on. The multiply-by-constant class is described as what it is, mostly
  the host's map stride and division by a constant. The bench's 20-cycle empty call is now
  subtracted, which moved n5's estimate from 208 s to 174 s.
- **The platform figure is a residual.** It is reworded as the model's share of elapsed
  time.
- **Sizes depend on the map.** Its comparison is shown above.
- **n4's cutoff** is discussed beside s1.
- **Recursive calls.** The greedy ignored the saving of a recursive call when its
  function goes native. Fixed in `split.py`. Codex's check found no headline number
  changed.
- **Replay wording.** `play_trace.py` now says how many commands it typed and how many
  states it checked. The text above says what was not checked.
- **The clock's rollover.** The KERNAL clears its clock at 24 hours (`$4F1A01`), not at
  2^24. Fixed; no clocked command crossed it.

## Reproduce

```sh
tools/host-build.sh --clang-cg
tools/measure/trace/play_trace.py build/parity/n5.json build/trace/n5.cg     # each game
tools/measure/trace/calibrate.py --json build/trace/calibrate.json
tools/measure/trace/split.py --train build/trace/{n4,n5,n6,n9,n12,n14,s1,q1,r1,r2}.cg \
    --test build/trace/b1.cg --loo --json build/trace/split-final.json
VICE_PORT=6531 tools/parity/replay.py build/parity/n5.json build/bank-c64-sq7h --clock n5-c64.json
```

Data: `docs/data/play-trace-2026-12-26/`:
- the calibration;
- the final split, with its leave-one-out curves and function order;
- the C64's jiffies per command for n5, s1 and q1;
- Codex's review.

The callgrind profiles (1.5 to 2.3 MB each) stay in `build/trace/`.
