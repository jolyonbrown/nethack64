<!-- Panel answer, 2026-12-22: opus-5.6. Verbatim; see docs/FOOTPRINT-PANEL.md for what was checked. -->

**Verdict:** a 2 MB REU looks cheap to reach. A 1 MB cartridge plus 512 KB REU is plausible, but only if most of the code becomes bytecode. Without an REU, the C128 is the realistic machine. A stock C64 with a 1541 is not realistic for the whole game.

I read the repo and the sq7h map but ran no builds. My attempt to re-run the compression figures was not permitted, so every packed size below is an estimate unless I cite a source.

## The number that changes the picture

The brief says the game's code is 1,220,167 bytes. The 155 linked code banks actually hold **about 2,148,000 bytes** (summed from `nethack_ov*.prg`, leaving out the six far-data files).

| Stage | Bytes | Source |
|---|---|---|
| Code, near pointers, no banking | 1,220,167 | `measure_oscar64.py`, which sums native code only |
| Whole game before far data, 103 banks | 1,569,516 | ADR-0008, includes literals |
| Today, 155 banks | ~2,148,000 | sq7h |

About **579 KB (+37%) has been added since the pre-far link**. From the map I can attribute this much:
- 9,691 bank-call stubs at 6 bytes: 58 KB.
- 1,298 string-argument wrappers at roughly 70 bytes: about 90 KB.
- 1,783 proxies and 146 result wrappers: about 25 KB.

The remaining ~400 KB is probably mostly far-pointer translation and checks (my inference). NetHack did not get bigger; expressing far data and banking in 6502 code did. The best ideas remove that expression cost.

## 1. Ranked ideas

### 1. Repack and compress the RAM disk
- **Attacks:** RAM disk, 911 KB down to about 270-320 KB.
- **Slack first:** 583 KB of data sits in a 911 KB image. The 113 levels average 1,886 bytes, each in its own 4 KB block. One read-only archive with an index, plus 256-byte blocks for written files, recovers about 300 KB with no codec.
- **Then compress in 1-2 KB blocks** with ZX02 or Exomizer, sharing a dictionary. I assume 45-50% for text and better for levels.
- **Undo `xcrypt()` first.** `makedefs` encrypts rumors, oracles and quest text with an XOR mask that rotates by position, which ruins LZ matching. Store plain text, compress that, and re-apply `xcrypt` in the reader so the game code is unchanged. Any packed-size figure taken on the encrypted files is pessimistic.
- **Keep virtual offsets,** because `outrumor()` seeks to a random byte and must land where the host does.
- **Speed:** roughly 0.1-0.3 s per level or quest message.
- **Risk:** low. **Rule broken:** none.
- **Proof:** a host tool that round-trips every file, then the q1 and s1 replays.

This alone nearly gives a 2 MB REU. One catch: bank 175 sits at about 1.75 MB, so the code banks must also be renumbered and packed. They are only about 85% full, and most of banks 157-175 are nearly empty.

### 2. Compile cold code to a NetHack-specific bytecode
- **Attacks:** REU code (1.18 MB), much of the cartridge, and the 16 KB window constraint.
- **Why Oscar64's bytecode is the wrong yardstick:** its 0.89 ratio is for a general register machine with near pointers. It has no idea what a monster is.
- **What the VM should know:**
  - `GETF local, field#` and `SETF`, with a descriptor table giving far space, offset, width and bitfield. The far runtime is then called from one place.
  - `CALL fn#`, one byte for the commonest functions and two for the rest. Bank switching happens inside the VM, so stubs vanish.
  - `STR id`, which decodes a literal to the argument stack, so string wrappers vanish.
  - Fused compare-and-branch, 4-bit local numbers, small constants, and direct opcodes for `rn2`, `pline`, `newsym`, `dist2`.
  - About 60-100 "superoperators" picked by a host tool from the commonest instruction sequences.
- **Size estimate:** 0.35-0.45 of the 1.22 MB near-native code, so about **430-550 KB for the whole game's logic**. My evidence is ADR-0010's count of 101,098 `(zp),y` accesses in banked code. At 4 bytes or more each with their `LDY`, that is over 400 KB just moving halves of 16-bit fields.
- **RAM:** a 3-4 KB resident interpreter, partly paid for by removing stubs, trampolines and variadic glue.
- **Speed:** perhaps 5-15 times slower on the converted code. Keep `mfndpos`, `m_move`, `isok`, `is_pool`, `newsym`, `dochug`, vision, display and the RNG native. Expect 1.3-2 times slower per move overall, and worse on rare commands.
- **Correctness:** this may *lower* risk. The same bytecode runs on a PC interpreter, so the whole comparison set can check the code generator without VICE. The 6502 interpreter is small enough to test opcode by opcode.
- **Rules:** ADR-0001 survives, since the source is still NetHack's C. "Oscar64 is the compiler" (ADR-0002) does not.
- **Cost:** the largest item here: a new back end, probably from Clang IR or Oscar64's intermediate code.

### 3. Shrink the far and banking tax in native code
- **Attacks:** cartridge and REU code. My guess is 150-250 KB, and it overlaps with idea 2.
- **Mechanisms:**
  - Out-of-line "load word field N of far pointer P" helpers for cold functions.
  - Reusing a translated base across a basic block.
  - Link-time outlining of repeated instruction sequences within a bank.
  - Shared wrapper bodies driven by a one-byte signature, as sq5 did for the resident trampolines.
- **Speed:** small if limited to code the profile calls cold.
- **Risk:** medium. It is more compiler work, where the project's worst bugs have come from.
- **Proof:** attribute the 579 KB by category before writing anything.

### 4. Compress the string literals
- **Attacks:** cartridge and REU code; about 210 KB down to 100-120 KB (estimate).
- **How:** a static word or digram dictionary, decoded on the way into `vpline`, `sformat` and `strcpy`.
- **Natural with idea 2,** awkward without it. A 16-bit `char *` cannot name 200 KB of text, and the far character space has only 16 KB of addresses.
- **Speed:** negligible next to drawing the message.

### 5. Stop storing derived and scratch state
- **Attacks:** REU data now, and RAM in any no-REU build. Sizes are from the sq7h map.

| Object | Now | Could be |
|---|---|---|
| `could_see` | 5,376 | 420 as two bitmaps |
| `viz_clear`, `left_ptrs`, `right_ptrs` | 5,040 | 210, with the pointers recomputed by row |
| `travelstepx/y`, `travel`, `Map` | 10,080 | one shared scratch area, or carved from cache |
| `gbuf` | 6,720 | about 3,400 |
| object and monster grids in `level` | 6,720 | 1,700 for one-byte monster indices plus an object hash |

- **Total:** about 34 KB down to 8-10 KB.
- **Trap:** object chains must keep the host's order, or random-number use diverges.
- **Risk:** medium. **Proof:** compare the derived values with the stored ones on the host after every command, then remove the storage.

### 6. Pack the coldest banks on the cartridge, with the REU as a cache
- ADR-0008 rejected packing because unpacking 20 times a turn is hopeless. That assumed no cache.
- With 256 KB of REU holding 16 unpacked banks, only true misses cost about 1 s.
- On native code this is **not enough on its own**: 2.15 MB at 1.85:1 is still about 1.16 MB. Use it for the last 100-200 KB.

### 7. Hand assembly
Worth it for perhaps 2-4 KB of resident RAM: `sformat` (1.25 KB), the `str*` routines, `nh_farmove`, the VM core. It is hopeless as a route through a megabyte of game logic.

## 2. Unconventional ideas

| Idea | Verdict | Confidence |
|---|---|---|
| **Flash as the level store.** Log-structured level files in EasyFlash's 64 KB erase sectors, written by a RAM routine. | Gives a no-REU build somewhere to put levels. Needs at least two free sectors. | Medium; Ultimate behaviour unchecked |
| **C128 bank 1 as the far store.** About 60 KB replaces the REU for mutable data; the spike for ADR-0010 already reads and writes it. | The best no-REU route. | High on capacity, medium on speed |
| **C128 VDC RAM as a cold store.** 64 KB on a C128DCR, slow through its registers. | Good for level files. | Medium |
| **An 8 KB window once code is bytecode.** `mdamagem` at 13.7 KB might become 4-5 KB, so `$8000-$9FFF` becomes RAM. | Frees 8 KB of C64 RAM, the scarcest thing here. | Medium |
| **Colour RAM as storage.** Hires bitmap mode does not use it, so 1,000 nibbles are free. | Holds the 420-byte `could_see` bitmaps. Small but real. | High |
| **Self-modifying code** in the interpreter's fetch and field access. | Normal practice; saves cycles rather than bytes. | High |
| **Regenerate visited levels from a seed plus changes.** | Reject. Generation depends on hero, monster and RNG state, and takes many seconds. | High |
| **Generate special levels procedurally.** | Reject. They are hand-drawn, so a small map codec beats a generator. | High |
| **1541 RAM and CPU.** 2 KB of RAM behind a serial bus. | Useful only as a fast loader. | High |
| **SID or VIC registers as storage.** | A few dozen bytes. Ignore. | High |

## 3. How close to stock?

**Budget with ideas 1, 2 and 4 (all estimates)**

| Part | KB |
|---|---|
| Hot native code | 100 |
| Bytecode | 470 |
| Packed literals | 110 |
| Packed data files | 290 |
| Packed read-only tables (`mons[]`, `objects[]`, names, roles) | 70 |
| Boot and resident image | 17 |
| **Total** | **~1,060** |

Mutable needs come on top: about 80-100 KB of live state and heap today, plus visited levels. I guess 5-9 KB a level, so 250-450 KB over a deep game, or perhaps half that with a better codec. The repo has no measurement of this.

**(a) EasyFlash 1 MB + 512 KB REU: plausible, about 60%.**
- It needs roughly 1.36 MB out of 1.5 MB, so the margin is thin.
- Without the bytecode it does not fit.
- The main obstacle is bytecode density, then level-file growth.
- There is also a hardware problem. `docs/HARDWARE.md` records that a real EasyFlash and a real REU clash at `$DF00`. This tier may exist only on emulating devices, which offer bigger REUs anyway.

**(b) EasyFlash 1 MB, no REU: C64 unlikely (15-25%), C128 plausible (about 50%).**
- On the C64, 64 KB less about 11 KB of screen, 14 KB of resident code, 7.5 KB of data and 4.5 KB of stack and low memory leaves about 27 KB, 16 KB of it hidden under the cartridge.
- Compacted live state is about 40 KB on an ordinary level by my estimate. One recorded bot run had 201 monsters, 16 KB on their own.
- Closing that gap means spilling state to disk in mid-turn, or capping monsters. A cap gives up parity with the host.
- The encyclopedia and help would move to disk to make cartridge room.

**(c) Stock C64 + 1541: no, not as the whole game at a playable speed.**
- About 1 MB packed is six or more disk sides.
- With about 27 KB for both state and code, a turn's code would be re-read from disk constantly: tens of seconds a turn, by my estimate.
- What would fit is a cut-down game with fewer levels and roles and a 40-column text screen. That breaks ADR-0001 and ADR-0011, and should not be called this port.

**(d) The sweet spots.**
1. **EasyFlash 1 MB + 2 MB REU, soon.** Ideas 1 and 5 plus bank repacking. No new compiler and no rule changes.
2. **C128 + 1 MB cartridge, no REU.** The most interesting destination: real 1985 hardware plus one cartridge. It needs the bytecode.
3. **C64 + 1 MB cartridge + 512 KB REU,** from the same work, for emulated or conflict-free cartridges.

For Ultimate owners a smaller REU has little direct value. They gain from fewer bank loads and a smaller preload.

## 4. What I would do first

**Experiment 1: price the bytecode without building it.**
- Write a host-side cost model that encodes real functions and counts bytes. No interpreter is needed.
- Use about 40 functions: `mdamagem`, `readobjnam`, `domove`, `seffects`, `m_move`, `parseoptions`, `load_maze`, some shop and quest code, and a random sample of small ones.
- Compare with both near-native and linked sizes, with and without superoperators.
- **Decision rule:** at or below 0.45 of near-native, build it. Above 0.55, drop it, and tiers (a) and (b) go with it.
- The same listings can attribute the 579 KB, which settles idea 3.

**Experiment 2: measure the data side on the host.**
- Compress each data file in 1, 2 and 4 KB blocks, before and after undoing `xcrypt`. This is most of T2.5.
- Log every level-file size, the total at each level change, and peak live monsters and objects, over b1, w5 and q1 using C64 struct sizes.
- That replaces my weakest guesses, and decides whether 512 KB can hold a deep game.

## 5. What I would question in the brief

- **"1,220,167 bytes" is not the shipped code size.** The harness uses near pointers and no banking. It also sums native code only, so "about 210 KB of it string literals" looks wrong; literals appear to be extra.
- **"About 600 KB if LZMA-compressed" looks too low.** ADR-0008 measured about 2:1 with lzma on code and literals, which puts today's code alone near 1 MB. Please re-run it and say what was included.
- **"An upper bound for any 6502 decompressor" is ambiguous.** LZMA gives roughly the best *ratio* to hope for, so its size is a practical *lower* bound. Real 6502 packers will be larger.
- **"1.27 MB below 2 MB" counts bytes, not extent.** Partly filled banks spread it to about 1.8 MB, and extent decides the REU size.
- **"RAM, not ROM, is the binding constraint"** is true of today's design. For the no-REU and 512 KB tiers, code density binds first and RAM second.
- **Mutable and read-only far data are lumped together.** Of the 160 KB, `mons[]`, `objects[]`, names, roles, artifacts and similar never need writable memory in principle. Check for run-time writes first: `objects[]` is shuffled and carries discovery flags, so it needs a small mutable overlay.
