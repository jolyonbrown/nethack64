# How NetHack 3.4.3 runs on the C64 and the C128 (2026-12-22)

A description of the game as it is built and runs today, with the numbers measured from its
current links: sq7h for the C64 and fc101 for the C128, both linked with the far50 compiler.
It was written as the brief for a panel of models asked how far the footprint could come
down (`docs/FOOTPRINT-PANEL.md`); it changes nothing. Corrected after the panel read it: the
linked code's size, the far spaces' size, the special levels and the compression figure. The
detail behind each section is in the files it names.

## What it is

The real NetHack 3.4.3, compiled from its own C (about 130,000 lines), not a rewrite
(ADR-0001). It plays the same game as Unix NetHack built from the same source: for the same
keys it gives the same screens and the same random numbers, checked after every command by
replaying recorded host games in VICE (`tools/parity/`, ADR-0011). The comparison set:
s1 (1,007 commands, wizard mode to Minetown), q1 (1,506), r1-r3 (3,001 each), eight short
games n4-n14 played to the hero's death, w5 (a wizard-mode descent to Dlvl 47, to command
2,610) and b1, a 19,744-command game played by BotHack. Both machines play all of it the same
as the host. The C128 is played at real speed; the C64 has been run in VICE only.

## Hardware

| | C128 | C64 |
|---|---|---|
| CPU | 8502 at 2 MHz | 6510 at 1 MHz |
| Cartridge | Magic Desk 128, 1 MB, 64 banks of 16 KB at `$8000-$BFFF` | EasyFlash, 1 MB, 64 banks of 16 KB (ROML `$8000`, ROMH `$A000`) |
| REU | 4 MB in VICE | 4 MB in VICE |
| Screen | VDC, 80x25 text in its own 16 KB | soft 80 columns: 4x8 font on a hires bitmap (ADR-0004) |
| RAM in view beside the window | about 46 KB | about 35 KB |

The target for real hardware is the Ultimate family (Ultimate-II+, Ultimate 64, C64
Ultimate), which emulates the EasyFlash and an REU up to 16 MB. A stock C64 is a stretch goal.

## The compiler

Oscar64 v1.32.273 plus 132 commits of fixes and features (ADR-0007), plus 27 more for the
whole-game link, "far spaces" (`tools/oscar64-upstream/patches/`). 132 compatibility problems
are recorded in `docs/OSCAR64-COMPAT.md`, 122 with repros. Native 6502 code at `-Os` with
`-Ot -xb`. Compiled file by file with near pointers and no banking, the game's code is
**1,220,167 bytes** in the C64 configuration (`tools/measure/measure_oscar64.py`), with about
210 KB of string literals besides. **Linked, the 155 banks hold 2,148,169 bytes** (966,305 on
the cartridge, 1,181,864 in the REU). The byte census (`docs/FOOTPRINT-CENSUS.md`,
2026-12-23) splits them: 1,773,034 bytes of function bodies, of which 245 KB is the far
data's translations and the code around them; 116 KB of string wrappers; 58 KB of 9,691
six-byte bank-call stubs; 178 KB of literals; 18 KB of proxies. The per-file figure is too
low to be the game's size: compiled whole with far data off, the same functions are 1.19
times their per-file size. A whole-game link takes about 14 GB of host RAM.

## Code: 155 banks of 16 KB

`tools/bank/bankgen.py` places every function from a profile of real play (ADR-0008):

- **63 banks on the cartridge** run in place: hot code.
- **92 banks in the REU**, 1.18 MB: a call copies the bank into RAM at `$8000-$BFFF` by REU DMA
  (16 KB in about 16 ms) with the cartridge switched off, unless it is already there.
- A **resident set** stays in RAM: the bank-call routine and stubs, the far-data runtime, the
  compiler's runtime, libc (`sformat`, `str*`), the `pline` family, the tty port's
  trampolines, the screen code and a few hot functions. On the C64 it is about 14 KB of code.
- A call to another bank goes through a resident stub (about 330 cycles). String arguments
  that live in the caller's bank window are copied to a near stack first (`nh_args`, 1 KB),
  and string results are copied back, since the window changes under them.
- 23 functions are over 8 KB of code each (`mdamagem` 13.7 KB, `readobjnam` 12.8,
  `domove` 12.5, `seffects` 12.4, `m_move`, `moveloop`, `parseoptions`, `load_maze`, ...),
  41 over 6 KB: why the window is 16 KB.

## Data: typed far spaces in the REU

The compiler fork's far spaces (ADR-0009, ADR-0010): a struct type, a table or byte data can
live in one of eight spaces in the REU, 64 KB of address each, whose lower half is near RAM
(the identity window), so at most 32 KB of each is far (the monster space, 127 pages). A pointer to it is still 16 bits; before each
access the compiler translates it through the space's page table, and a fault copies the
256-byte page into one of a few cache frames in RAM (8 on the C64, 12 on the C128, CLOCK
replacement). Pages a function translated stay pinned until it returns. Objects keep to one
page (monsters 80 bytes and objects 48 come from slabs; `struct permonst` is padded to 64 and
`objclass` to 32 so one translation serves every field).

| Sections | What | Used (C64) |
|---|---|---|
| `farglob`, `farmisc` | globals and tables moved out of RAM | 32.6 + 24.5 KB (C128: 32.6 + 21.4) |
| `farheapm`, `farheapo` | the heaps for monsters and objects | allocated in play |
| `farobjs`, `faronames` | `objects[]` and the object names | 15.6 + 7.4 KB |
| `farchars` | strings and `char` arrays reached by pointer, at `$C100-$FFFF` | 15.9 KB (C128: 14.8 to `$FBFF`) |
| `farmons`, `farmnames` | `mons[]` and the monster names | 24.5 + 4.0 KB |
| `farlevel`, `farrnames` | the current level, room names | 20.2 + 2.4 KB |

About 160 KB of far data is loaded at start; the heaps grow in play. The monster space can
fill on very deep levels (w5 at Dlvl 47): then no new monster is made, as when no square is
free (ADR-0012).

## Files: an REU RAM disk

NetHack's own file layer runs over a RAM disk at REU offset 2 MB (512 blocks of 4 KB,
`port/sys/c64/c64sys.c`): level files, saves and bones while playing, and the data files,
583 KB in use of a 911 KB image (`data` 209 KB, `quest.dat` 93, `rumors` 43, help texts about
50, and the 113 special levels, 156,794 bytes in the C64's own format, each in its own 4 KB
block). Nothing is compressed beyond the save files' own RLE (`RLECOMP`, `ZEROCOMP`); the
rumours and quest texts are also XOR-encrypted by `makedefs` (`xcrypt()`), which defeats LZ.
Saving to real disk is not built yet.

## Memory maps

**C128** (fc101): `$0400-$1BFF` glue buffers, the far runtime's page tables and 12 cache
frames; `$1D00-$646F` resident code, data and BSS; `$6470-$6FFF` near heap (2.9 KB);
`$7000-$7D4D` static frames and software stack; `$8000-$BFFF` bank window; `$C000-$FBFF`
resident code (295 functions). The VDC keeps the screen out of the CPU's RAM.

**C64** (sq7h):

| Range | What |
|---|---|
| `$0400-$07FF` | glue buffers |
| `$0801-$5FFF` | resident code (from `$0880`), data `$2B0F-$43B0`, BSS `$43B1-$4FA0`, far runtime |
| `$6000-$6FFF` | near heap, 4 KB (r2 leaves 416 B free at its peak) |
| `$7000-$7D51` | static frames and software stack |
| `$8000-$BFFF` | bank window: EasyFlash ROM, or RAM holding an REU bank |
| `$C000-$CFFF` | resident code |
| `$D000-$DCC9` | RAM under the I/O: colour matrix, the 80x25 text shadow, inverse flags, reached in assembler with `$01` = `$34` |
| `$E000-$FF3F` | the 80-column bitmap, RAM under the KERNAL |

The KERNAL stays in (it is mapped whenever the cartridge is), and the far character space
uses addresses `$C100-$FFFF` that no near byte pointer reaches. Getting the whole game into
this map took 16,699 bytes out of the C128's layout: the screen's data under the I/O, fewer
cache frames, trampolines shared, buffers and tables moved far, cold functions banked
(`docs/C64-SQUEEZE-PLAN.md`, steps 1-3).

## Start

The EasyFlash starts the game itself (`tools/bank/c64_boot.py`): bank 0 runs the KERNAL's
start, copies the resident program (16,750 nonzero bytes) from bank 0 and the free tails of
banks 1-5, and enters it. The REU's half (1.18 MB of code, 160 KB of far data and the RAM
disk) is preloaded by VICE; on the Ultimate it would be its REU preload. 82 KB of the
cartridge is free.

## Speed

The C128 at real speed (fc90, n5): a plain move answers in about 0.43 s; character creation and
the first level take about 30 s. The C64 at 1 MHz drawing its own screen should take at least
twice as long; it has not been timed. Costs: a bank call about 330 cycles, an REU bank load
about 17 ms, a far page fault 350-600 cycles, a near translation about 5 cycles.

## Totals

| Where | C64 today |
|---|---|
| RAM | 64 KB, all of it in use |
| Cartridge | 1 MB, 82 KB free |
| REU | 1.27 MB of code and far data below 2 MB, plus the 911 KB RAM disk (4 MB REU) |
| Altogether | about 2.9 MB of bytes the game needs. LZMA compresses the `.crt` and `.reu` together to 924 KB (gpt-6.3-astra's figure): about the best ratio to hope for with today's representation, not a limit for a different one |

## Rules the project has kept so far

- Game logic stays NetHack's C, changed only to compile and fit (ADR-0001); behaviour changes
  need a decision record first; the game must play the same as the host (ADR-0011).
- `upstream/` is read-only; `port/` builds with gcc as well as Oscar64.
- Never read `$DF00-$DFFF` (shared by the REU and the EasyFlash).
- Code density beats speed, but the game should stay playable.

## Lessons so far

- RAM, not ROM, is the binding constraint; every byte of the resident set was fought for.
- The compiler is the largest single source of risk: wrong code at `-Os` showed up as game
  divergences thousands of commands in (compat #125-#128 in December alone).
- Banking huge functions forces a 16 KB window; an 8 KB window would need about 41 functions
  split.
- Bank crossings and far translations are where the time goes, and where the profile-driven
  plan pays.
- Replaying host games after every change is what keeps it NetHack.
