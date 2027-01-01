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

More cache barely helped, with the level column by column (since the grouping it does: sq14, below). Simulated on n5's first 20 commands, 24 frames instead of 8 still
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

Tiles of 8 by 4 cut the faults by 30% with the same RAM, and halve the level's own. What
faults after that is mostly vision's own arrays in `farglob` (`could_see` 2,178, `viz_clear`
673, `left_ptrs` and `right_ptrs` about 300 each) and the glyph buffer (818).

**Done for the level as groups of 8 columns** (build sq12, below): one row of the group after
another, so a row of the map touches a tenth of the level's pages and a column walk still
steps by a constant. `farsim.py`'s `gW` layouts: on the same 60 commands, groups of 8 make
22,103 faults at 8 frames (groups of 4 24,565, of 16 29,345; the level alone grouped 22,318),
and need no change to the objects' and monsters' grids. `tools/levl_groups.py` rewrites the
831 uses of `levl[x][y]` to `levl[x][NH_LY(y)]` (`NH_LY(y)` is `y * 8` on the C64, `y` on the
host); the dozen pointer walks over `levl` were changed by hand to `NH_LYSTEP` and
`NH_LNEXTX`. `-DNH_LEVL_GROUPS` gives the host build the same layout, and
`tools/parity/host_replay.py` replayed the comparison set on it: every game matches its log,
generator and screens, to the end.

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

b1, BotHack's long game, replays on sq10 as on the host: all 19,744 commands, screens and
generator to the end of the game, in 1,126,866 jiffies (5.2 hours of the C64's time).

## What the planners were reading; the level grouped

`profarcs.py` folds the profile's names into the link's (functions renamed, or inlined into
their callers), and now says what it did: against sq10's link, 40 renamed and 153 inlined
functions folded, 29.1% of the calls. Run alone, `profarcs.py PROFILE GRAPH --top N` lists
them. That report showed sq10's last `planfix.py` round had read the old profile of 6,000
keys, not the 11 games warmplan used: it had moved `find_ac` to REU bank 150, which in the
11-game profile costs 18,000 copies (2.7 a key). A plan now records its profile and planfix
reads it; planfix ranks a bank's members by all their calls, not only those inside the bank,
and keeps a function the profile sees run on the cartridge.

**sq11**: warmplan from sq10's plan with the 11-game profile (21 moves, `find_ac` back to
bank 58 first): REU copies in the profile 28,764 to 10,159, calls between cartridge banks 381
to 340 a key (`docs/data/bankplan-2026-12-27-c64sq11.json`). **sq12**: sq11 with the level
in groups of 8 columns, and a planfix round for the two banks its link overflowed
(`docs/data/bankplan-2026-12-27-c64sq12.json`). Both replay the comparison set as the host.

| Game | sq10 | sq11 | sq12 | sq13 | sq13 against sq10 |
|---|---:|---:|---:|---:|---:|
| n4 | 54,988 | 54,835 | 42,715 | 42,378 | -22.9% |
| n5 | 60,403 | 60,127 | 58,144 | 56,761 | -6.0% |
| n6 | 48,462 | 48,189 | 46,333 | 45,259 | -6.6% |
| n9 | 33,371 | 33,246 | 31,719 | 30,949 | -7.3% |
| n12 | 47,371 | 47,141 | 45,991 | 44,867 | -5.3% |
| n14 | 110,976 | 110,693 | 107,775 | 104,037 | -6.3% |
| q1 | 458,534 | 454,379 | 453,232 | 448,444 | -2.2% |
| s1 | 515,073 | 513,381 | 485,288 | 474,157 | -7.9% |
| r1 | 1,436,051 | 1,427,095 | 1,416,592 | 1,392,294 | -3.0% |
| r2 | 830,208 | 825,112 | 800,896 | 786,249 | -5.3% |
| r3 | 1,449,324 | 1,439,917 | 1,426,291 | 1,388,178 | -4.2% |

sq11 takes 0.3-0.9% less than sq10 on every game. n4 gains most from the grouping because
most of its commands are `_>` (travel to the stairs), whose path search sweeps the level: a
typical one falls from 149 jiffies to 95. On n5's first 60 commands (`c64prof.py faults`)
sq12 makes 26,370 far faults against sq11's 35,143 (25% fewer; the level's own space 17,717
to 10,318, 42% fewer), and takes 10,436 jiffies against 10,909. The 8,773 faults saved, at
about 926 cycles each, are 494 jiffies: the time saved is the faults saved. The earlier
estimate of 6% had overrated their share of the time; here they are about 18% of it.

After the grouping, one page of the level still faulted 1,172 times in those 60 commands,
its last (`c64prof.py faults` now records who asked for each page; `report --page 3:206`).
It ends the monsters grid and holds the level's last 13 bytes: the object, buried-object,
monster and damage lists and `level.flags`, read all the time: `map_background` asked 571
times (`level.flags.hero_memory`), `movemon`, `mfndpos`, `dmonsfree` and `m_move` (`fmon`)
the most of the rest. `tools/levtail.py` rewrites the 198 uses of those five fields to
`NH_LT.<field>`, which is `level` on the host and, with the far level (`NH_LEVTAIL_SPLIT`,
rm.h), a near struct of its own, `nh_levtail` (13 bytes of the 140 free below `nh_tlb`). The
host build with `-DNH_LEVL_GROUPS -DNH_LEVTAIL_SPLIT` replays the comparison set as its logs
and passes `host_smoke.py`. Build sq13 is sq12 with it (`nh_levtail` named in the plan's
`far_default.near`: otherwise, as a global no list names, it goes to the far default,
`farmisc`; `docs/data/bankplan-2026-12-28-c64sq13.json`). It replays the comparison set as
the host and takes 0.8-3.5% less than sq12 on every game (the table's sq13 column). On n5's
first 60 commands it makes 23,735 faults (sq12 26,370), 67 of them on that page (1,172), and
takes 10,261 jiffies (10,436): more saved than the page's own faults, because the frame it
held now serves other pages.

With the level grouped, more cache now pays. On the same 60 commands of n5 (sq7h's
reference log, `farsim.py --layouts g8`) 8 frames take 22,103 faults, 10 take 18,228, 12
take 15,293 and 16 take 12,386; before the grouping 12 frames saved 22%, now 31%. The C64's
frames are the page after the page tables, and the near heap starts after them, so 12
frames (`build_c64.py --frames 12`, as the C128 has) take 1 KB from the heap: $6500-$7000,
2,816 bytes, the C128's heap size (2,808), which kept at least 416 bytes free in all 15
games to their ends. Build sq14 is sq13 with 12 frames, nothing else changed:

| Game | sq13 | sq14 | |
|---|---:|---:|---:|
| s1 | 474,157 | 434,986 | -8.3% |
| q1 | 448,444 | 424,951 | -5.2% |
| n4 | 42,378 | 40,700 | -4.0% |
| n5 | 56,761 | 52,915 | -6.8% |
| n6 | 45,259 | 42,332 | -6.5% |
| n9 | 30,949 | 28,840 | -6.8% |
| n12 | 44,867 | 41,987 | -6.4% |
| n14 | 104,037 | 94,852 | -8.8% |
| r1 | 1,392,294 | 1,296,771 | -6.9% |
| r2 | 786,249 | 739,506 | -5.9% |
| r3 | 1,388,178 | 1,312,220 | -5.5% |

All 11 as the host. On n5's first 60 commands sq14 makes 14,897 far faults (sq13 23,735,
37% fewer; farsim had said 31%): `could_see` 1,600 of them, `gbuf` 702, `viz_clear` 419,
`left_ptrs` and `right_ptrs` 473. At about 926 cycles each the faults left are about 9% of
those commands' time, so fewer faults are worth less from here.

The smaller heap holds: on sq14 w5 matches to 2,610 (its space 7 fills at 2,611, ADR-0012, as
on every build) and b1, BotHack's 19,744-command game, to its end in 995,931 jiffies (sq10
1,126,866: 11.6% less).

Clearing vision's rows (`clear_cs_rows`, every turn, 21 rows of `could_see`) was then 4.1% of
sq14's time on n5. Its far loop translates every byte. sq15 cleared the padded rows as one
far fill, `nh_farfill4`: all 11 games as the host, but 0.0-3.5% *slower*. The fill also
translates every byte, and the rows' padding to 128 bytes made it 2,688 bytes, not 1,680
(the fill 4.5%, `nh_farxz4` 4.4% to 6.1%; the faults unchanged at 14,897). sq16 adds
`nh_farset` to the far runtime (`tools/bank/farrt.py`, 141 bytes resident), which translates
a page once and fills its frame, and clears each row's 80 bytes with it:

| Game | sq14 | sq16 | |
|---|---:|---:|---:|
| s1 | 434,986 | 434,255 | -0.2% |
| q1 | 424,951 | 424,874 | -0.0% |
| n4 | 40,700 | 39,903 | -2.0% |
| n5 | 52,915 | 49,852 | -5.8% |
| n6 | 42,332 | 39,046 | -7.8% |
| n9 | 28,840 | 26,510 | -8.1% |
| n12 | 41,987 | 39,322 | -6.3% |
| n14 | 94,852 | 90,145 | -5.0% |
| r1 | 1,296,771 | 1,286,392 | -0.8% |
| r2 | 739,506 | 718,142 | -2.9% |
| r3 | 1,312,220 | 1,298,753 | -1.0% |

All 11 as the host. s1 and q1 gain least (not yet profiled on sq16). `nh_farset` also
moved the near region holding the cache a page up (the glue's BSS ended at `$5510`), so
sq16's near heap is `$6600`-`$7000`, 2,560 bytes: w5 still matches to 2,610 and b1 all
19,744 commands (980,098 jiffies).

On sq16 `divmod32` is 3.5% of n5's time and `lrand48` 2.4%: NetHack's dice, `RND(x)`,
`Rand() % (long) x` (rnd.c). sq17's `nh_rndmod` (`src/hal/rng.c`, 136 bytes in `lrand48`'s
cartridge bank) gives the same number: a power of two is a mask; any other die under 256
takes the remainder a byte at a time in A, the top byte its own remainder when it is less
than x; the rest (0, negative, over 255) is the C. `rn2` became smaller with the call, and
the heap is back to 2,816 bytes. All 11 games as the host, 0.5-1.5% faster than sq16
(s1 429,859, r1 1,270,692, n5 49,198).

On sq16 `bwrite` was 3.3% of n5. It is in cartridge bank 30, but `bputc`, which it calls for
every byte of a saved level, was in bank 4, so each byte cost a bank call; restoring, `mread`
(bank 63) called `mgetc` in REU bank 98. The zero-run compression's state (`compressing`,
`outrunlength`, `inbufp`, `inrunlength`) was far, read for every byte too. sq18 puts each
helper beside its caller and those 7 bytes near (plan `bankplan-2026-12-30-c64sq18.json`, no
code changes); the 256-byte buffers `outbuf` and `inbuf` stay far. Its heap is 2,816 bytes,
sq17's. All 11 games as the host, 0.3-4.3% faster than sq17:

| Game | sq17 | sq18 | |
|---|---:|---:|---:|
| s1 | 429,859 | 428,630 | -0.3% |
| q1 | 420,443 | 418,590 | -0.4% |
| n4 | 39,691 | 38,716 | -2.5% |
| n5 | 49,198 | 47,070 | -4.3% |
| n6 | 38,655 | 37,711 | -2.4% |
| n9 | 26,235 | 25,253 | -3.7% |
| n12 | 38,918 | 38,505 | -1.1% |
| n14 | 89,224 | 88,260 | -1.1% |
| r1 | 1,270,692 | 1,261,649 | -0.7% |
| r2 | 711,519 | 687,407 | -3.4% |
| r3 | 1,279,549 | 1,269,455 | -0.8% |

What still faults is vision's arrays in `farglob` (`could_see` 2,894 on the 60 commands,
`viz_clear` 752, `left_ptrs` and `right_ptrs` 810 together) and the glyph buffer (1,087),
about a fifth of sq13's faults. Near RAM has no room for them (the cache's frames start at
`$5900`, and below them the near data ends at `$5474`).

sq18's profile on n5 (`c64prof.py run`, 666 commands) put `nh_farset` at 1.9% and the
library's `strncpy` at 1.9% too. sq19 writes `nh_farset`'s inner loop in assembly, indexed
from the frame's page; sq20 adds `nh_strncpy` (sys/c64/c64tty.c), which copies a status row
directly when neither buffer reaches the character space (sq19's copy was inlined into
`tty_putstr`, so it took that function's farchars setting and translated again: ADR-0010;
sq20's is `__noinline`). Both heaps are 2,816 bytes. All 11 games as the host:

| Game | sq18 | sq19 | sq20 | sq19 | sq20 |
|---|---:|---:|---:|---:|---:|
| s1 | 428,630 | 428,557 | 428,330 | -0.0% | -0.1% |
| q1 | 418,590 | 417,400 | 411,012 | -0.3% | -1.5% |
| n4 | 38,716 | 38,694 | 38,656 | -0.1% | -0.1% |
| n5 | 47,070 | 46,957 | 46,905 | -0.2% | -0.1% |
| n6 | 37,711 | 37,584 | 37,538 | -0.3% | -0.1% |
| n9 | 25,253 | 25,173 | 25,157 | -0.3% | -0.1% |
| n12 | 38,505 | 38,413 | 38,339 | -0.2% | -0.2% |
| n14 | 88,260 | 88,058 | 88,029 | -0.2% | -0.0% |
| r1 | 1,261,649 | 1,258,484 | 1,244,125 | -0.3% | -1.1% |
| r2 | 687,407 | 685,594 | 680,765 | -0.3% | -0.7% |
| r3 | 1,269,455 | 1,265,809 | 1,250,054 | -0.3% | -1.2% |

(The last two columns are each build against the one before.) The assembly loop gained
little: most of `nh_farset`'s time was the page lookups and the call. `nh_strncpy` gained
little on n5 because the status rows were not where `strncpy`'s time went. `c64prof.py
calls --func strncpy` still counts 219 calls from `tty_putstr` in n5's first 200 commands
on sq20 (229 on sq18), and their arguments show why: the copy is `update_topl`'s
`strncpy(toplines, bp, TBUFSZ)` (topl.c, inlined into `tty_putstr`), whose destination is
the message line's 300 bytes in the character space, translated and zero-filled a byte at a
time. Only about one call in five is a status row (destination in the near heap).

sq24 writes `toplines` a page at a time: `nh_strncpy` measures the source (near) and copies
it into the character space through `nh_farcopy`, which with `NH_FAR_PUT` in its space
argument now copies the other way too, then zero-fills the rest with `nh_farset`; topl.c
calls it on the C64. A second routine for the write (sq21) and then two loops in C (sq22)
each pushed the glue's BSS past `$5500` and the heap down to 2,560 bytes; one loop in
assembly over swapped pointers is 21 bytes more than sq20's `nh_farcopy`, and the heap
stays at 2,816 bytes (glue to `$54d9`). Tested alone in Oscar64's emulator both ways (1-297
bytes, across a page). All 11 games as the host, 0.7-4.8% faster than sq20:

| Game | sq20 | sq24 | |
|---|---:|---:|---:|
| s1 | 428,330 | 425,119 | -0.7% |
| q1 | 411,012 | 391,288 | -4.8% |
| n4 | 38,656 | 37,114 | -4.0% |
| n5 | 46,905 | 45,800 | -2.4% |
| n6 | 37,538 | 36,632 | -2.4% |
| n9 | 25,157 | 24,574 | -2.3% |
| n12 | 38,339 | 37,338 | -2.6% |
| n14 | 88,029 | 87,175 | -1.0% |
| r1 | 1,244,125 | 1,206,685 | -3.0% |
| r2 | 680,765 | 658,712 | -3.2% |
| r3 | 1,250,054 | 1,208,459 | -3.3% |

sq24's profile on n5 (`c64prof.py run`, 666 commands): `strncpy` is gone, and far data is
still the largest cost: `nh_far_fault` alone is 12.8% of the time, then `draw` 5.7% and
`nh_bankcall` 3.8%. Its faults over n5's first 60 commands (`c64prof.py faults`, 14,799 in
all): the level 35%, spread over its 79 pages at about 120-180 each; vision's arrays and the
room table 27%. The page faulted most, 685 times, is farmisc's `$81`: `nh_levl_cols`, the
level's 160-byte column table (sq12), read for every square. sq25 keeps it near. The 39 bytes
of near RAM free were not enough, so `wizkit` (files.c, a 128-byte file name read once at
start-up in wizard mode, and looked up on the RAM disk by C code) moves to the character
space. A plan change only: glue to `$54f9`, heap 2,816 bytes. All 11 games as the host,
1.3-8.0% faster than sq24:

| Game | sq24 | sq25 | |
|---|---:|---:|---:|
| s1 | 425,119 | 403,678 | -5.0% |
| q1 | 391,288 | 386,350 | -1.3% |
| n4 | 37,114 | 34,132 | -8.0% |
| n5 | 45,800 | 44,654 | -2.5% |
| n6 | 36,632 | 35,768 | -2.4% |
| n9 | 24,574 | 23,970 | -2.5% |
| n12 | 37,338 | 36,377 | -2.6% |
| n14 | 87,175 | 83,409 | -4.3% |
| r1 | 1,206,685 | 1,178,076 | -2.4% |
| r2 | 658,712 | 643,464 | -2.3% |
| r3 | 1,208,459 | 1,178,883 | -2.4% |

Near RAM under `$5500` is now down to 7 bytes: the next moves need room made first.

sq25's far references over n5's first 60 commands (444,631 in all, 13,966 faults): the level
110,207, `outbuf` 76,488 (save.c's 256-byte write buffer, translated a byte at a time),
`objects` 37,609, the monsters 15,059, `could_see` 14,240, `ttyDisplay` 14,170, `toplines`
13,379. `nh_args`, the 1,024-byte argument stack for strings passed between banks, never held
more than 52 bytes (n5, and b1 to its end), so the bank plan now sets its size (`args_size`).
sq26 keeps `outbuf` near in 256 of the 1,024 bytes (`nh_args` 768): all 11 games as the host,
0.1-0.9% faster than sq25, and b1 to its end in 888,855 jiffies (sq25 890,085). sq27 also
makes `nh_args` 512 bytes, which fits the glue region at `$0600` in place of three `nh_keep_*`
buffers, and keeps the 10 small far globals referenced most near: `ttyDisplay`, `nh_rpos`,
`wins`, `attr`, `tc_gbl_data`, `nh_rfd`, `nh_rlen`, `zerorm`, `nul_gbuf`, `BASE_WINDOW`.
sq27 did not start ("Tried to create window type 25957"): with `ttyDisplay` near, Oscar64 at
`-Os` compiled `tty_create_nhwindow`'s menu case into a `BCC` that relies on a carry its
zeroing loop has just set (compat #138, r129). `tools/bank/carryscan.py` finds that shape in
a link's banks; `c64_images.py` runs it and refuses a link that has it (sq25, sq26 and the
C128's fc102 have none). sq28 is sq27 with `ttyDisplay` far: glue to `$5440` (192 bytes free
under `$5500`), heap 2,816 bytes. All 11 games as the host, 0.4-2.8% faster than sq26, and
b1 to its end in 877,652 jiffies:

| Game | sq25 | sq26 | sq28 | sq28 against sq26 |
|---|---:|---:|---:|---:|
| s1 | 403,678 | 403,454 | 401,734 | -0.4% |
| q1 | 386,350 | 386,030 | 376,976 | -2.3% |
| n4 | 34,132 | 33,974 | 33,006 | -2.8% |
| n5 | 44,654 | 44,236 | 43,315 | -2.1% |
| n6 | 35,768 | 35,581 | 34,802 | -2.2% |
| n9 | 23,970 | 23,796 | 23,239 | -2.3% |
| n12 | 36,377 | 36,289 | 35,443 | -2.3% |
| n14 | 83,409 | 83,208 | 82,423 | -0.9% |
| r1 | 1,178,076 | 1,176,476 | 1,159,057 | -1.5% |
| r2 | 643,464 | 638,979 | 628,451 | -1.6% |
| r3 | 1,178,883 | 1,176,968 | 1,156,828 | -1.7% |
| b1 | 890,085 | 888,855 | 877,652 | -1.3% |

The other small far globals are referenced under 500 times each, except questpgr.c's
`in_line` and `out_line` (about 3,500 each), read while the opening text is paged. What is
left is structural: the level's pages, `objects`, the monsters and vision's arrays, and
`ttyDisplay` once compat #138 is fixed.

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
