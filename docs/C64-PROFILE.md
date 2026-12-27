# Where the C64's time goes

Measured 2026-12-26 on the C64 build **sq7h** (EasyFlash + 2 MB REU, VICE 3.7.1 x64sc, the
pinned Oscar64 of the time), replaying recorded games, so every figure is from real play
and can be measured again. The play trace (`docs/PLAY-TRACE.md`) measured the host; this
measures the C64 itself.

## How it is measured

`tools/measure/c64prof.py run GAME BUILD OUT.json` boots the build in VICE, types a
recorded game's commands (`build/parity/*.json`, the comparison set) and between key waits
asks VICE for the registers over and over. VICE answers at the next frame boundary, so that
is one sample per PAL frame (20 ms): close to systematic sampling, fine for shares of a
long run. A sample is put to a function through the map, with the bank found from the
build's own shadows (`nh_bank`, `nh_cartoff`, `nh_window`) and `$01`.

- Samples at the KERNAL's IRQ entry, `$FF48`, are **copies of REU code banks**. A 16 KB copy
  stops the CPU, the interrupt due meanwhile is taken the moment it ends, and the frame
  boundary falls inside it. Check: q1's first 51 commands made 10,692 copies of 16,384
  cycles, which is 9,174 frames' worth, and the samples at `$FF48` came to 9,200.
- `c64prof.py faults` stops at every far-page fault (space, page, the frame it evicts, the
  function that asked); `refs` logs every far reference without stopping (a VICE
  tracepoint with `-monlog`); `banks` records every switch of the REU code window.
- `report` gives the shares by group and by function.
- `tools/measure/farsim.py` replays a `refs` log through models of the far cache: its
  clock model gives 9,711 faults on n5's first 20 commands, against 9,899 measured.

## Where the time goes

| Group | n5 (666 commands) | q1 (1,506, the Mines) | s1 (1,007) |
|---|---:|---:|---:|
| Far data: faults, page copies, pointer translation | 34.9% | 29.5% | 32.2% |
| NetHack's own code (cartridge and REU banks) | 34.4% | 26.5% | 38.9% |
| The 80-column screen (`draw`) | 9.9% | 14.1% | 2.8% |
| Bank calls (`nh_bankcall`, `nh_map`, trampolines) | 7.6% | 5.9% | 17.3% |
| Runtime, libc, other resident code | 7.1% | 14.3% | 3.8% |
| Copies of REU code banks | 2.4% | 5.0% | 3.2% |
| Waiting for keys, KERNAL interrupts | 3.6% | 4.8% | 1.9% |
| C64 time in all | 18.5 min | 2.5 h | 2.9 h |

On n5, `nh_far_fault` alone takes 18.2%, `draw` 9.8%, `nh_bankcall` 4.9%, the
translations `nh_farxz4`, `nh_farxz6` and `nh_farxz5` 3.4%, 3.2% and 2.8%, and
`clear_cs_rows` 3.2%. So under half the time is NetHack's code, and most of the rest is the
cost of fitting it into 64 KB.

## Far data: misses come from the layout, not the cache size

n5 made 241,775 page faults, 363 a command, each about 926 cycles (two 256-byte copies, one
out and one in, since every eviction writes back): about a third of a second a command.
`farlevel` (the level) took 38%, `farglob` 22%, `farmisc` 16% and `farmons` 11%. On the
first 60 commands, with the function that asked, `vision_recalc` made 13.6%, `vision_reset`
12.0%, `savelev` 9.7%, `newsym` 7.6% and `findtravelpath` 3.4%. The fault sequence shows
the cause: sweeps over all of `levl` page by page, again and again.

More cache barely helps. Simulated on n5's first 20 commands, 24 frames instead of 8 still
leave 64% of the faults, and LRU instead of the clock saves 10%. `levl` is stored column by
column (`nh_levl_cols`, 168 bytes a column) and vision reads it row by row, so a row touches
every column's page. Simulated on the first 60 commands with the level's three grids (the
locations, objects and monsters) relaid:

| Layout | 8 frames | 12 frames | 16 frames |
|---|---:|---:|---:|
| Columns (now) | 33,119 | 25,693 | 22,335 |
| Rows | 45,366 | 36,093 | 28,409 |
| **Tiles of 8 by 4 squares** | **23,195** | **16,260** | 12,829 |
| Tiles of 16 by 2 | 33,691 | 17,418 | 12,637 |
| Tiles of 4 by 8 | 26,398 | 19,791 | 16,394 |

Tiles of 8 by 4 cut the faults by 30% with the same RAM, and halve the level's own. Done
for real, that is a scripted rewrite of the 784 uses of `levl[x][y]` to a `LEVL(x,y)` macro
(and the objects and monsters grids), with care at display.c's two `lev++` column walks.
That is about 6% of the time; not started. What faults after that is mostly vision's own
arrays in `farglob` (`could_see` 2,178, `viz_clear` 673, `left_ptrs` and `right_ptrs` about
300 each) and the glyph buffer (818).

## REU code banks: the plan had never seen the Mines, then missed inlining

In q1's first 51 commands a quarter of the time went to copying 16 KB code banks out of the
REU, about 210 copies a command. Of the first 100 commands' 11,140 copies, `extend_spine`
caused 25.4% and `iswall` 19.0%: building a Mines level, `wallification` (cartridge bank 31)
calls the wall functions in REU banks 102 and 123 for every square. The bank plan was made
from a host profile of levels 1 and 2 only (`build/profile-arcs.json`, 6,000 keys), which
never built a Mines level.

`tools/measure/trace/arcs.py` now makes the planner's profile from the play trace's 11
games, each counted as 600 commands. Re-planning with it found a bug in
`tools/bank/warmplan.py`: it costed the functions it would evict with the function being
moved still in the REU, so two partners looked cheap to evict and took turns evicting each
other (`rndmonst` and `uncommon`). Fixed, the planner makes 96 moves (the wall functions to
cartridge banks, `move_special`, `makemon`, `watch_on_duty`, ...) and the profile's copies
fall from 153,026 to 16,945, 89% fewer: from 23 a command to 3. The plan is
`docs/data/bankplan-2026-12-26-c64sq8.json` (`planfix.py` then moved 23 functions out of
six banks the first link overflowed); the build is **sq8**.

sq8 replays all 11 games of the comparison set as the host plays them. Against sq7h, n5
takes 61,690 jiffies, not 66,442 (7% less), and s1 594,801, not 621,017 (4% less). q1 took
564,056, not 534,630, 5.5% more, and one command did it all: q1's 36th, a `>` to a new
Mines level, took 106,094 jiffies, not 11,139 (29 minutes of C64 time, not 3). Without it
q1 is 12.5% faster, every 100 of its commands 11-13%.

`c64prof.py banks` over q1's first 36 commands counted 99,090 REU copies, 98,400 of them
`mkmap` (bank 89) calling `get_map` (bank 123) and its returns. The profile had seen those
calls (108,000 for each profile key) but under `pass_one`, `pass_two` and `pass_three`, which
Oscar64 inlines into `mkmap`: names the link lacks, which the planner read as resident code,
whose calls cost nothing. It was not alone: 30% of the profile's call weight touched names
the link lacks, inlined statics (`dochugw`, `mon_regen`, `cmov`, ...) or static functions the
whole-program build renames (`rank_of` is `rank_of__x118`). `tools/bank/profarcs.py` now gives
both planners the profile in the link's names: an inlined function's calls become its
callers', shared as they call it, and a name with one renamed copy becomes that copy's.
Re-planned from sq8 with it, `warmplan.py` makes 28 moves (`mkmap` and `get_map` both to
cartridge bank 17 first, then `move`, `clear_cs_rows`, `inside_room`, ...) and the profile's
copies fall from 253,719 to 15,457 (`docs/data/bankplan-2026-12-27-c64sq9.json`, build
**sq9**). The Mines level that took sq8 106,094 jiffies takes sq9 6,043 (sq7h 11,139), and
q1 as a whole 463,948: 13.2% less than sq7h, 17.7% less than sq8; its other commands take
what they took on sq8. s1 takes 593,682, 4.4% less than sq7h, as sq8. sq9 replays all 11
games as the host; against sq8, r1 takes 35.4% less (1,471,274 jiffies, not 2,277,879) and r2
11.0% less, the other eight 0.1-0.4% less.

## Calls between cartridge banks

In s1 the bank-call glue takes 17.3%, and `dist2` 9.9% and `can_reach_location` 9.5%. That
is a pet looking for a way to an item: `can_reach_location` (dogmove.c, bank 3) recurses
over the map and calls `dist2` (hacklib.c, bank 37) at every step, so each step switches
cartridge banks twice. The planner only counted REU copies, so neither sq7h's plan nor
sq8's moved them. A cartridge switch costs far less than a copy, but at that rate it adds
up, and sq10's plan costs them:

`warmplan.py --cart-call 0.01` also counts a call between two cartridge banks, at a
hundredth of a copy (about 160 cycles of `nh_bankcall` and `nh_map` against the 16,450 of a
copy), and lets cartridge functions move. Under sq9's plan the profile makes 1,184 such
calls a key. From sq9 with
`--window 400` (at the default 20 it stopped after 10 moves: none of the 20 costliest could
move) it makes 108 moves, `dist2` to `can_reach_location`'s bank 3 first, then `mfndpos`,
`distmin`, `online2`, ...; those calls fall to 377 a key (68% fewer) and the REU copies from
15,457 to 10,526. Two `planfix.py` rounds then moved 41 functions out of the banks the links
overflowed (`docs/data/bankplan-2026-12-27-c64sq10.json`, build **sq10**).

sq10 replays all 11 games as the host, and every one takes less of the C64's time than on
sq9: s1 13.2% less (515,073 jiffies, not 593,682; 17.1% less than sq7h), n14 3.7%, the rest
0.6-2.4%, the set 3.3% (5,044,761 jiffies, not 5,215,962).

| Game | sq7h | sq8 | sq9 | sq10 | sq10 against sq7h |
|---|---:|---:|---:|---:|---:|
| n5 | 66,442 | 61,690 | 61,506 | 60,403 | -9.1% |
| q1 | 534,630 | 564,056 | 463,948 | 458,534 | -14.2% |
| s1 | 621,017 | 594,801 | 593,682 | 515,073 | -17.1% |
| r1 | | 2,277,879 | 1,471,274 | 1,436,051 | |
| r2 | | 947,787 | 843,160 | 830,208 | |
| r3 | | 1,483,078 | 1,480,312 | 1,449,324 | |

(jiffies, 60 a second, over each game's logged commands; sq7h was clocked on n5, q1 and s1 only.)

## `draw`: a bake-off in assembly

`draw` (src/hal/screen80.c) puts one character on the bitmapped 80-column screen. Four
models wrote a replacement from the same brief: Claude Opus 5.5, gpt-6.3-astra (Codex),
Gemini 4 Carbon and Gemini 4 Neon (agy). `tools/measure/drawbench/run.sh CANDIDATE.c` runs
each in Oscar64's emulator against the C version (`drawbench/screen80-c.c`) on two sets of
4,000 calls: any input, including out-of-range cells and the KEEP and FLIP attributes, and
one shaped like the game's calls. Every byte the routines write (text, colour, inverse
flags, bitmap) must come out the same on both.

Replaying n5's first 60 commands, 8,218 of 17,502 calls (47%) changed nothing: the cell
already showed that character in that colour (the tty writes whole status lines again). The
screen's writers keep the bitmap equal to the glyph of the text shadow's character with its
inverse flag, so such a call can skip the glyph exactly. Round two told the models that and
showed them round one's entries.

| Entry | Round | Cycles a call | Bytes | Same bytes |
|---|---|---:|---:|---|
| The C version | | 807 | 373 | |
| **gpt-6.3-astra** | 2 | **342** | 598 | yes |
| Gemini 4 Carbon | 2 | 385 | 570 | yes |
| Gemini 4 Neon | 1 | 516 | 448 | yes |
| Gemini 4 Carbon | 1 | 542 | 443 | yes |
| gpt-6.3-astra | 1 | 571 | 448 | yes |
| Claude Opus 5.5 | 1 | 619 | 381 | yes |

(Neon's round-one entry came in after round two had gone out.) Astra's round-two entry is
now `draw`: 2.36 times as fast for 225 more resident bytes. It writes the colour first, on
its own; draws the glyph only if the character or the inverse flag changed; replaces the
multiplications with row tables; and has unrolled loops for glyphs and spaces. A new
self-test (`make test`'s case 12) checks that a change of the character, the colour or the
inverse flag alone each still reaches the screen.

The first game build with it crashed at the first space it drew: its `jmp done` went to
NetHack's `done()`. Oscar64 takes a global function over an `__asm` block's own label when
a file compiled earlier defines one (compat #134, r125), and the plain PRG that the bench
and `make test` use has no `done()`. Its labels now start `dl_`. A routine checked outside
the game still needs the game run before it counts. Its 211 bytes of tables moved the far runtime's
page table up a page ($5400 to $5500) and so shrank the near heap from 4,096 to 3,840
bytes; the C128's 2,808-byte near heap kept at least 416 bytes free in all 15 games to
their ends (TASKS, NH_HEAPWATCH), so the game needs about 2.4 KB of it. At the shares above it should save about
6% of n5's time and 8% of q1's. In the game, sq8 (this `draw` and the new bank plan) is
faster than sq7h on every command but the one above, by 100 commands at a time: q1 11-13%,
n5 6-11%, s1 13-16% in its first 200 and 2-3% after, where its time is the pet's searches
across cartridge banks (above).

## Reproducing

```sh
python3 tools/measure/c64prof.py run build/parity/n5.json build/bank-c64-sq7h build/trace/prof-n5.json
python3 tools/measure/c64prof.py report build/trace/prof-n5.json --top 20
python3 tools/measure/c64prof.py refs build/parity/n5.json build/bank-c64-sq7h build/trace/refs-n5.log --stop 60
python3 tools/measure/farsim.py build/trace/refs-n5.log build/bank-c64-sq7h --layouts col,row,8x4
python3 tools/measure/trace/arcs.py build/trace/arcs-play.json build/trace/*.cg    # the planner's profile
tools/measure/drawbench/run.sh CANDIDATE.c
```
