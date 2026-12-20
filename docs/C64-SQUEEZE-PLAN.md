# The C64 squeeze: the plan (proposal, 2026-12-10)

Status: **steps 1 and 2 approved** (Jolyon, 2026-12-11); steps 1–3 fit the game.
[Step 4](#step-4--first-light-in-x64sc-2026-12-14-codex) reached Dlvl 1 in x64sc. It follows ADR-0003's amendment
of 2026-11-21: the whole game runs on the C128 first, then the C64 (EasyFlash + REU) is
squeezed to run the same build. Game logic stays NetHack's C (ADR-0001); the C128 keeps
working throughout, from the same source.

## Where the C128 stands (fc90, measured from its map)

The C128 game keeps about **46 KB** of RAM in view beside the 16 KB bank window:

| Range | What | KB |
|---|---|---|
| `$0400-$0AFF`, `$1B00-$1BFF` | glue buffers: bank-call arguments (`nh_args`, 1 KB), stash, kept messages | 2.0 |
| `$0B00-$1AFF` | far runtime: page tables (1 KB) and 12 cache frames (3 KB) | 4.0 |
| `$1D00-$6457` | resident code 2.5 KB (far runtime 1.3, bank-call stubs 1.1), data 7.5 KB, bss 8.3 KB | 18.3 |
| `$6458-$6FFF` | near heap | 2.9 |
| `$7000-$7D51` | static frames and software stack | 3.4 |
| `$8000-$BFFF` | bank window: 155 code banks, 63 of them on the cartridge, the rest in the REU | — |
| `$C000-$FBFB` | resident code: 295 functions (`sformat`, `pline` family, tty, libc, far copy) | 15.3 |

The 80 columns cost it nothing: the VDC has its own 16 KB.

## What a C64 offers

With an EasyFlash in 16 KB mode, the window shows ROM only while HIRAM is set, and HIRAM also
maps the KERNAL. So whenever banked code runs, `$E000-$FFFF` is KERNAL ROM and `$D000-$DFFF`
is I/O (FITTING-TOOLBOX.md 1-3; to be confirmed by a spike, step 1).

| Range | C64 | KB |
|---|---|---|
| `$0400-$07FF` | free (the text screen is unused in bitmap mode) | 1 |
| `$0800-$7FFF` | free | 30 |
| `$8000-$BFFF` | bank window (ROM, or the RAM an REU bank is copied into) | — |
| `$C000-$CFFF` | free | 4 |
| `$D000-$DFFF` | I/O; RAM beneath, for resident code with I/O and cartridge switched out | (4) |
| `$E000-$FFFF` | KERNAL ROM; RAM beneath holds the 80-column bitmap | (8) |

About **35 KB** in view, against the C128's 46. The C64 also pays for its screen: a 768-byte
font, about 0.6 KB of drawing code, a 2,000-byte text shadow, 250 bytes of inverse flags and
a 1,000-byte colour matrix (`build/nethack-ef.map`). So **the gap is about 12-16 KB**,
before any squeezing. It is an estimate from two maps; step 1 measures it.

## Two design problems beside the bytes

1. **The far character space (ADR-0010) needs a new address range.** On the C128, strings
   and `char` arrays reached by pointer live in far space 6 at `$C100-$FBFF` (14.2 KB used),
   an address range where no near byte lives (only code). On the C64, the only ranges no
   near data pointer reaches are `$D000-$FFFF` (12 KB) and nothing else: the window holds
   banked code's own literals. So either the character space shrinks to 12 KB (some strings
   go back to their callers' banks), or the compiler fork learns to split it. TO-DECIDE
   already says this layout is "designed when its squeeze starts".
2. **Far spaces assume near objects sit below `$8000`.** A near object of a far type must not
   sit at `$C000-$CFFF` on the C64; that range takes code and untyped data only.

## Levers, cheapest first (yields are estimates until measured)

| # | Lever | Yield | Cost / risk |
|---|---|---|---|
| L1 | Screen data under the I/O: colour matrix (the VIC sees RAM there), text shadow, inverse flags; drawn by resident code with I/O out, interrupts off | 3.2 KB | low; one AUTOTEST |
| L2 | A smaller resident set: bankgen given a C64 budget, the hot set taken from profiles of the comparison games, cold resident code (`panic`, `impossible`, `paniclog`, `tty_display_file`, getlin, getpos, ...) banked | 4-8 KB | speed: each banked call costs ~330 cycles; measured by replaying games |
| L3 | Bank-call stubs in the callers' banks (T2.9's open item) | ~1 KB | linker work in the fork |
| L4 | 8 cache frames instead of 12 | 1 KB | speed: more faults (counted by `nh_faults`) |
| L5 | More globals far (space 5 has 44 pages free); `objnam.c`'s 3 KB of name buffers into the character space | 2-5 KB | speed; `bufs` needs the character space to have room |
| L6 | Glue buffers sized to their measured peaks (`nh_args`, the stash) | 0.5-1 KB | low |
| L7 | (reserve) An 8 KB window: EasyFlash 8 KB mode or `$01=$36`, RAM at `$8000-$9FFF` | +8 KB | large: banks re-planned at 8 KB, more crossings; needs an ADR |
| L8 | (reserve) Oscar64 bytecode for cold code (toolbox 15) | ~11% of what it covers | a 3 KB interpreter; slow |

L1-L6 come to roughly 12-19 KB against a 12-16 KB gap: enough on paper, without much to
spare. L7 is the backstop and the only lever that changes the architecture.

Ruled out: running without the KERNAL (it hides the cartridge in 16 KB mode); an REU-only
build (every bank call becomes a 16 KB DMA, about 17 ms).

## Speed

The C128 runs at 2 MHz. Measured in x128 at real speed, n5's game (fc90): a plain move
answers in about 0.43 s, character creation and the first level take about 30 s. The C64
runs at 1 MHz and draws its own 80 columns, so expect at least twice as long (about a second
a move) before any work. ADR-0003's amendment already plans profiles of real play and
assembly where it pays, in our runtime and glue only: the far runtime's fast path, the bank
call, the string routines, `sformat`, the screen drawing. Squeezing (L2, L4, L5) costs speed,
so each step is timed with the same replays.

## Step 1, measured (2026-12-11)

**The memory map** (`tests/spikes/c64map.c`, `run_c64map.py`, x64sc, all 8 checks pass): with
the EasyFlash in 16K mode, `$01` = `$37` shows ROML, ROMH, the I/O and the KERNAL; `$36` RAM,
ROMH, I/O, KERNAL; `$35` RAM, RAM, I/O, RAM (no cartridge without HIRAM); `$34` and `$30` RAM
throughout; `$33` the character ROM. A write with `$34` reaches the RAM under the I/O and not
the VIC, and the VIC in bank 3 reads a hires colour matrix from the RAM at `$D000` (screenshot:
red on green, not the decoy at `$CC00`). So L1 works on the hardware side. On the way:
Oscar64 drops or reorders volatile accesses next to stores to `$01` (compat #116, r106); the
spike's probes are assembler.

**The link** (`build_c64.py --hal c64`, `bankgen.py --c64-port`; fc90's plan and far45, on the
desktop, 13.7 GB peak): stops with the stack, the heap and the far runtime's page tables
unplaced. Counted from its map against fc90's (static frames, which share addresses, as one
reservation of `$7000-$7FFF`, as on the C128):

| | needed | available | short |
|---|---|---|---|
| C128, fc90 | 46,892 B | 46,939 B | (47 B spare) |
| C64, unsqueezed | 51,515 B | 34,816 B | **16,699 B** |

The C64 needs 4.6 KB more: the screen's data (`s80_text` 2,000, the font 768, `s80_inv` 250,
row table 50) and its code, resident (about 1 KB; the C128's VDC code is banked). It has 12.1 KB
less: above the window only `$C000-$CBFF` (the colour matrix at `$CC00`), and 1 KB of low RAM
for the glue against the C128's 6 KB. Not placed: the far runtime's frames and page tables
(4 KB), `nh_args` (1 KB), `dungeons`, some buffers, the heap and the stack. Resident bank call
stubs: 295, 1,770 B (L3's ceiling).

**The far character space**: the far-characters check wraps every byte-pointer access
(`draw_pair()` calls `nh_farxz6` for each font byte, and its bitmap writes would go to space
6), so the C64's screen code must reach `$CC00-$FFFF` in assembler; with that rule the C64
keeps the C128's `$C100-$FBFF` (TO-DECIDE, recommended).

So the gap is at the top of the estimate. The cheap levers (L1 3.25 KB, L4 1 KB, L3 up to
1.8 KB, L6 0.5-1 KB) leave about 10 KB for L2 and L5 (6-13 KB estimated): tight, and L7 may
be needed.

## Step 2, so far (2026-12-12)

| link | levers | needed | available | short |
|---|---|---|---|---|
| sq1 | none | 51,515 B | 34,816 B | 16,699 B |
| sq2 | L1, L4 | 47,790 B | 35,840 B | **11,950 B** |

- **L1, screen data under the I/O** (`src/hal/screen80.c`; written by Codex, gpt-6.3-astra,
  and corrected): the colour matrix at `$D000`, the text shadow at `$D400`, the inverse flags at
  `$DBD0`, all reached in assembler with `$01` = `$34` for one cell or one row at a time, the
  NMI vector in RAM at an RTI. Frees 2.3 KB of main RAM and lets code use `$CC00-$CFFF`
  (3.7 KB with the code's change). A full screen of `s80_putca` takes 12% fewer cycles, a scroll
  77% fewer, and the bitmap is byte for byte the old code's. `tools/vice.py screen` reads the
  shadow from the RAM bank; `src/main.c`'s self-test check 11 tests the layout. On the way, two
  more compiler bugs with `__asm` (compat #117, #118; r107, r108), worked around by blocks that
  read only volatile globals and keep X and Y.
- **L4, 8 cache frames**: 1 KB. Its speed cost is not measured yet (fault counts in a replay,
  once the C64 build runs).
- **L3, stubs in the callers' banks**: worth about 0.4 KB, not 1-1.8: of 295 resident stubs,
  185 serve function addresses (they must stay resident) and 44 resident callers; 66 (396 B)
  are called only from banks.
- **L6, glue buffers**: `nh_args`' peak, by a sentinel fill during replays on fc90: n5 488 of
  1,024 bytes, s1 52, q1 102. 768 bytes would save 256 with room to spare; 512 would leave 24
  bytes over n5's peak, too close for a buffer whose overflow ends the game. Left at 1,024
  until step 3 needs the bytes (and BotHack's longer games give more peaks).

So the cheap levers leave about 11 KB for step 3 (L2, a smaller resident set, and L5, more
far data: 6-13 KB estimated) and L7 is likely needed as well; step 3 waits for Jolyon.

## Step 3, the inventory (2026-12-12)

Started on Jolyon's go-ahead ("Happy to follow your recommendations", 2026-12-12). What sq2
keeps near, from its map (`build/bank-c64-sq2`), before any change:

| resident code, 18.5 KB | KB | can it move? |
|---|---|---|
| far runtime and glue (`nh_farmove`, `nh_arg`, `nh_keep`, faults, copies) | 2.8 | no |
| bank-call stubs (295) | 1.8 | 0.4 (L3: 185 serve function addresses) |
| compiler runtime (32-bit arithmetic, `crt_malloc`) | 1.3 | no |
| screen drawing (`draw`, `rows`, `s80_putc`, ...) | 0.8 | no: it runs with `$01` = `$34`, the cartridge out |
| libc (`sformat` 1.25, `nforml`, `nformi`, `atoi`, `str*`) | 3.7 | only if callers' strings are copied first |
| `pline.c`'s variadic family (`vpline`, `You`, `impossible`, ...) | 2.4 | bankgen cannot bank `...`; a `va_list` rewrite could |
| the plan's 27 hot residents (`flush_screen`, `inv_weight`, `acurr`, `rn2`, ...) | 2.4 | yes, at a bank switch per call from another bank |
| functions the plan does not name (`dist2`, `sys_getkey`, scanf, ...) | 0.5 | yes |
| resident trampolines (35: the tty port's, `yn_function`, `getobj`, `getpos`, ...) | 3.0 | they copy string arguments before the bank switch, so they stay; a shared routine could shrink them to about 0.6 KB |
| proxies, `main`, startup | 0.4 | no |

Resident data, 16 KB: `bufs` (`objnam.c`, 3,072), `u` 1,381, the font 768, `dungeons` 768,
the name rings 640, `nh_heaps` 272, a dozen 256-byte buffers, and read-only tables
(`extcmdlist` 238, `circle_data` 136, `monexplain`, `spellings`, `worn`, ...). The character
space has about 0.9 KB free, so `bufs` cannot go there without moving strings back to banks.
The font would fit under the I/O only at `$DD00-$DFFF`, which `AGENTS.md`'s `$DF00` rule
forbids reading even with the I/O switched out, unless Jolyon relaxes it for RAM reads with
`$01` = `$34`.

Estimate: L2 3-5 KB (2-2.5 of it from shared trampolines), L5 3-6 KB, against 11.95 KB. So L7, an 8 KB window, is likely needed;
an ADR for it comes with the first measured step-3 link.

**Why the 35 trampolines are resident** (Codex, gpt-6.3-astra, from sq2's map and sq1's listing;
`tools/bank/bankgen.py`): 11 are `tty_procs` entries (1,127 B), 5 other function addresses
(`def_raw_print`, `ext_cmd_getlin_hook`, `doname`, `xname`, `mshot_xname`; 240 B), 7 have resident
callers (`paniclog` from `impossible`, `nh_fputs`, `You_buf`, `sc_scan`, `nh_puts`, `open`,
`panic_tail`; 523 B), and 12 (1,156 B) only because bank 108, `seffects`' bank, is
`resident_glue`: too full for its callers' string wrappers since b4d91be, so its string calls used
the resident trampolines.

| link | levers | needed | available | short |
|---|---|---|---|---|
| sq3 | sq2 + bank 108's own string wrappers | 46,484 B | 35,840 B | **10,644 B** |
| sq4 | sq3 + ten more trampolines gone (Codex) | 45,930 B | 35,840 B | **10,090 B** |
| sq5 | sq4 + one shared trampoline routine (Codex) | 45,064 B | 35,840 B | **9,224 B** |
| sq6 | sq5 + object names, tables and eight banked functions | 39,594–39,667 B | 35,840 B | **3,754–3,827 B** |
| sq7 | sq6 + 4,869 B gross targeted below | awaiting link | 35,840 B | unknown |

- **sq3** (2026-12-12, far48): `mkbox_cnts` and its `boxiprobs` (939 B) move from bank 108 to
  169 (both REU banks: the same cost per call), and bankgen's new plan key `glue_wrappers` gives
  bank 108 its callers' string wrappers while its other calls keep the resident stubs
  (`docs/data/bankplan-2026-12-12-c64sq3.json`; the C128's plan unchanged, its generated sources
  identical). The 12 trampolines are no longer linked (no call to them in the listing); bank 108
  ends at `$BF6A`. 1,306 B saved.
- **sq4** (2026-12-12, by Codex; linked on the desktop with far48: resident code 17,424 ->
  16,856 B, 554 B net, the same banks past `$C000` as sq3). The ten resident bodies targeted by
  `docs/data/bankplan-2026-12-12-c64sq4.json` occupy **608 B** in sq3's far48 map.
  The net saving depends on the new calling conventions, stubs and caller sizes.
  - `result_only` (168 B) makes `You_buf`, `doname`, `xname` and `mshot_xname` aliases
    of their banked result wrappers. Both sides of `singular`'s comparison with `xname`
    get the same resident address stub. The wrapper still copies a banked result.
  - `resident_calls` (372 B) skips argument copies at five audited calls to `paniclog`,
    `nh_fputs`, `nh_puts`, `panic_tail` and `open`. The other sites retain protection.
    `nh_printf` and `check_recordfile` could still bring two wrappers back if linked.
  - With `local_hooks` (68 B), `tty_get_ext_cmd` in bank 16 passes the address stub of
    `ext_cmd_getlin_hook` to `hooked_tty_getlin`. Both the hook and its invoker run in bank 21.
- **sq5** (2026-12-12, Codex; linked on the desktop with far48: resident code 16,856 ->
  15,973 B, 866 B net; untried in the whole game until the C64 runs, step 4). The plan's `shared_trampolines` lists
  the 11 `tty_procs` entries, `def_raw_print` and `sc_scan`, 1,334 B in sq4. Each
  resident entry stores its arguments in near slots and calls `nh_tramp(count)`.
  This saves the mark and calls `NH_ARG` in declaration order while the caller's
  bank is still mapped. The entry then calls its own `__invoke` adapter through
  the linker's stub. The adapter takes the mark into a local and passes the slots
  as typed C arguments before any nested call can reuse them. It releases the
  copies in the target bank. For string results it calls `__xN` for `NH_RES` and
  uses `NH_UNWIND` to protect pointers into released copies.
  - Oscar64 chooses parameter slots across the call graph. A common indirect
    dispatcher lost an outer argument on re-entry (r111). Direct C calls leave the
    allocation and register saves to Oscar64 and use the existing bank switch.
    The 1,024-byte argument stack is unchanged. sq5 keeps `nh_stash_arg` out of
    line to preserve the overflow result (r113).
  - Expect roughly 0.8 KB back. A reduced far48 build with all 13 signatures and
    dummy bodies used 420 B for the entries, 69 B for the helper and its proxy,
    17 B for slots and 1,028 B in the target banks. The full link will also
    reflect changes in callers, stubs and the out-of-line copy.
  - `tests/spikes/run_sharedstr.py` (far48, `-Os -xb`, x64sc, 32 calls per loop)
    measured 499.5 to 629.5 cycles for a near-buffer put and 1,084.7 to 1,176.7
    for a question with two one-character literals. Both versions include the
    loop, indirect call, EasyFlash switch and r113 workaround.
- **sq6** (2026-12-12, Codex; linked with far48: about **3,800 B short**, 3,754-3,827 by two
  counts; near code 15,973 -> 14,863 B, near data 18,774 -> 17,461 B, `bufs` in the character
  space at `$C700`). The targets below occupy **5,483 B**
  in sq5's near memory. Allowing roughly 50 B for changes to stubs gives a projected
  gap of about **3.8 KB**. The link will determine actual packing and code sizes.
  - **3,072 B** for the object name ring. The plan's `char_space_align` gives
    `objnam.c:bufs` a page boundary. Each of the twelve rows spans one page. Only
    `nextobuf` indexes the array and its result passes through `NH_RES` unchanged.
    No operation fills the entire ring (compat #100). The range stays $C100–$FBFF.
  - To make room, naming `options.c:compopt_descr` in `bank_data` splits the descriptions
    from the initialisers, including the conditional rows. Bank 54 holds the 62 strings
    (2,186 B), their pointer table and `option_help`. The mutable records keep their
    eight-byte stride in space 4. Spelling strings (321 B), ability messages and level
    names (about 300 B together) follow their readers too. These are character-space
    savings, already accounted for in moving the ring.
  - **1,313 B** of tables. The plan's `far_default.types` makes both walkers of
    `struct def_skill` use space 5 for the 13 skill tables (612 B). The 15 ability
    tables follow `adjabil` to 154 (385 B), monster aliases follow `name_to_mon` to 6
    (112 B), and `level_map` follows `init_dungeons` to 48 (100 B). The 104 B spelling
    table and its helper join `fuzzymatch` in bank 5.
  - **1,098 B** of resident functions. Bank 55 gets `inv_weight`, `calc_capacity`,
    `near_capacity`, `flush_screen` and `bot`, with `weight_cap` moving from 62.
    `savech` joins `parse` in 4, `monnear` joins `distfleeck` in 8 and
    `reset_trapset` joins `reset_occupations` in 14.
  - The C128 plan stays the same. Its generated `attrib.c`, `dungeon.c`, `mondata.c`
    and `objnam.c` change. Watch the monster alias strings now at file scope and
    bank 151 where the new helper follows `readobjnam`.

### sq7 — top of memory audit (2026-12-13, Codex)

The C64 can use all four pages through `$FFFF` for far character addresses.
These are addresses in REU bank `$12`. The physical RAM at the same addresses
remains in use.

- `nh_map` in `tools/bank/bankgen.py` selects `$01 = $37` for EasyFlash and
  `$36` with the cartridge off for an REU code bank. Both map the KERNAL over
  `$E000–$FFFF`. `sys.c` calls `$FDA3`, `$FD15`, `$FF5B` and `$FFE4` in
  assembler. The CPU fetches the NMI, reset and IRQ/BRK vectors at
  `$FFFA–$FFFF` directly. No C byte pointer is involved.
- With `$01 = $34`, `screen80.c` reaches the bitmap at `$E000–$FF3F` in RAM
  (25 × 320 bytes). That includes `$FC00–$FF3F`. `s80_init` puts an RTI at
  `$FF40` and its address into the RAM NMI vector at `$FFFA–$FFFB`.
  The drawing and scrolling blocks use assembler with IRQs masked and
  restore `$01` before returning. Reserve all six vector bytes in RAM.
  No other live RAM object appeared at `$FF41–$FFF9` in the HAL, generated
  bank code or far48 startup. The C128 reset sequence in `c64sys.c` writes
  `$FF00` on exit and jumps through `($FFFC)` in machine code. That path
  still needs C64 bring-up.
- Only code occupies `$C000–$CFFF`. The sq6 map and C64 regions put all
  near data below `$8000`, with bank literals below `$C000`. The runtime's
  `$FFFF` operands are patched to page-table addresses before use.
  `farrt.py` already supports page `$FF` and reserves 128 entries per space.
  The plan's `char_top` changes only the generated C64 region in `c64conf.h`
  so both the linker and the runtime generator see one exclusive end,
  `$10000`. The C128 keeps `$FC00` as its exclusive end.

### sq7 — gross estimate from the sq6 far48 map

[Plan](data/bankplan-2026-12-13-c64sq7.json) linked as sq7c after two bank moves (TASKS).
The heap, `nh_args`, `u` and `pline` are unchanged.

| Lever | Gross near bytes | Placement |
|---|---:|---|
| L5, character buffers | 1,040 | `compress_str`, `x_monnam` and `nh_hname_ring` (256 each), quest pager lines and conversion buffer (80 + 128 + 64) |
| L2, numeric conversion | 741 | `nformi` 350 and `nforml` 391 in bank 54. After two 6-byte stubs, the projected saving is 729 B. |
| L5, `dungeons` | 768 | 16 × 48 near bytes become 16 × 64 in space 5 |
| L5, other tables | 1,018 | `extcmdlist` 238, `rect` 204, `tgfirst` 168, `worn` 102, `Japanese_items` 52 and four indexed string pointer tables 254 in space 5 |
| L2, 13 more functions | 1,302 | `acurr` in 55, two distances in 37, four attack and damage helpers in 32, `is_pool`, `is_lava`, `sobj_at`, `t_at`, `engr_at` and `closed_door` in 40 |
| **Total** | **4,869** | Before stubs, stack and packing changes |

The extension adds 1,024 bytes of capacity. Sq6's section ended at
`$FAD2` exclusive, leaving 302 bytes to `$FC00`. Only the buffers count as savings.
`sformat` stays resident with the format and `%s` arguments. Its integer
helpers take a local formatting record, writable destination and values.
The new bank crossings, especially distance tests, need timing in play.

Dungeon names use the existing two near slots. Slot 1 holds a live name
while slot 0 reads the dungeon file for comparison. A near record keeps
the save format at 48 bytes. `insert_branch` (767 B in sq6) moves from 48
to 54 for headroom in `init_dungeons`. Check both banks, the new stubs
in callers, the stack and both far sections on the link. The reduced
[test](../tests/spikes/run_sq7.py) passed in x64sc with far48.

### Original estimates after sq3

**L7 costs more than the plan assumed** (sq3's map): 23 banked functions are over 8 KB of code
on their own (`mdamagem` 13.7 KB, `readobjnam` 12.8, `domove` 12.5, `seffects` 12.4, `m_move`,
`moveloop`, `parseoptions`, `load_maze`, ...), 41 over 6 KB. An 8 KB window needs every one of
them split (behaviour-preserving, but a large source change) and more crossings besides. So L7
is the last resort, and the rest of the gap is sought without it first:

| lever | KB | cost |
|---|---|---|
| the rest of the trampolines (Codex's list, then a shared routine) | 1.5 | bankgen and a little assembler |
| `u` (1,381 B) far | 1.4 | speed: `u` is read everywhere |
| `bufs` into the character space, 2-3 KB of strings back to their banks | 2-3 | speed of those strings |
| `sformat`'s callers copy `%s` arguments first, then it banks | 1-2 | a copy per formatted call |
| the `pline` family through `va_list`, then banked | 2.4 | a crossing per message |
| ~~the near heap to its measured peak~~: measured 2026-12-13, r2 leaves 416 B of 2,808 free (largest block 320) | 0 | gone |
| `nh_args` to 768 B (L6) | 0.25 | low |
| the font under the I/O at `$DD00` (if `$DF00` reads with the I/O out are allowed) | 0.75 | Jolyon's rule |

The original 10–13 KB estimate against sq3's 10.6 KB included 1–2 KB from the heap. The sq4–sq7 rows above track the replacements.

## Steps

1. **Measure.** Spike the memory map (the window, `$01`, RAM under I/O, the VIC reading the
   matrix there). Link the whole game for the C64 with the C128's plan, the C64 HAL and no
   squeeze: the linker's overflow gives the real gap. The far character space's range
   decided (a question for Jolyon, with options).
2. **The cheap levers** (L1, L3, L4, L6), re-linked and re-measured.
3. **The resident set and far data** (L2, L5), each timed by replaying comparison games.
   If the gap is still open here: an ADR for L7.
4. **First light on the C64** in x64sc: title, character, Dlvl 1. Then the comparison games
   as on the C128 (n-series, r1-r3, w5, s1, q1), with `tools/parity/replay.py` taught the
   C64's screen (its text shadow) and symbols.
5. **Speed**, from profiles, to a target Jolyon sets.
6. **Hardware questions** stay as ADR-0003 lists them: the `$DF00` rule, EasyFlash sub-type 1,
   a real EasyFlash with an REU. Also: loading the REU's half of the game on real hardware
   (about 1.5 MB of banked code and the far data, from disk), which affects the C128 too.

Throughout: `make test` green, the C128 build linked and replayed, compiler bugs as repros
with compat rows.

## Step 4 — first light in x64sc (2026-12-14, Codex)

**sq7c reached Dlvl 1.** In VICE 3.7.1 Agent walked five steps, picked up
28 gold pieces and opened inventory. The [session report](sessions/2026-12-14-codex.md)
has the screens, including a bad alignment menu. sq7d, with the fix, links and its
menus read right (Claude, 2026-12-14: a human Priestess, female, neutral, to Dlvl 1 and
^X). Its first comparison found a different menu fault (compat #125). sq7e, with its
workaround and INST as ^T, plays s1 as the host for all 1,007 commands; the rest of the
set is under [comparison replays](#comparison-replays).

### A self-starting cartridge (2026-12-20)

`tools/bank/c64_images.py` now puts a start in bank 0 (`tools/bank/c64_boot.py`), so the
cartridge runs the game at power-on:

```sh
export VICE_PORT=6517
d=build/bank-c64-sq7h-boot      # nethack.prg, its _ovN.prg banks, .map and .lbl
tools/bank/c64_images.py "$d/nethack.prg" "$d/nethack.crt" "$d/nethack.reu" \
    --disk build/reudisk-from-fc90.img
tools/vice.py launch --crt "$d/nethack.crt" --reu 4096 --reuimage "$d/nethack.reu" \
    --headless --warp -- +easyflashjumper +easyflashcrtwrite
tools/vice.py wait-text 'Who are you?' --timeout 120
```

- The EasyFlash starts in Ultimax mode with bank 0's ROMH at `$E000`. The reset vector
  enters a stub in its last page, which copies the next stage to `$0120` (page 1, below
  the stack: RAMTAS clears pages 0, 2 and 3).
- That stage switches the cartridge off (`$DE02` = `$04`), runs the KERNAL's start
  (IOINIT, RAMTAS, RESTOR, CINT, as the EasyFlash's sample start does), blanks the screen,
  selects 16 KB mode (`$DE02` = `$87`, as the monitor boot did), clears `$0800-$7FFF` and
  `$C000-$CFFF` (RAM powers up in a pattern; a loaded PRG's zeros are real), then copies
  the PRG's bytes from a table at `$8000` in bank 0: bank, source, destination, length.
  Last it selects bank 0, sets `$01` = `$37`, enables interrupts and jumps to `$080D`,
  where Oscar64's startup clears BSS.
- The PRG's nonzero bytes, zero gaps of 16 or more left out, are 16,750 for sq7h, in 28
  pieces: bank 0 below the stub, then the tails of banks 1-5 after their overlays (the
  game's 63 banks leave 82 KB free between them). No compression is needed.
- `tests/c64_boot_test.py` (in `make test`) boots a synthetic program the same way and
  compares RAM with it at the entry, zeros included, and the overlays in the image.
- `tools/parity/replay.py` uses the cartridge's own start when bank 0 has one.
- Still to do: the REU's half of the game is preloaded by VICE (`-reuimage`); real
  hardware needs it loaded (step 6). RUN/STOP-RESTORE goes through the KERNAL's NMI to
  `($A002)`, in whichever bank is selected, as with the monitor boot; RESTORE during
  RAMTAS, which clears the NMI vector before RESTOR sets it, jumps to `$0000`, as in the
  C64's own reset. Codex reviewed the start (2026-12-20): it assembled both routines with
  ca65 to the same bytes and checked the entry state and sq7h's RAM in x64sc.

### Boot with the monitor (before the cartridge's own start)

`--no-boot` leaves bank 0 empty, for this older way. Run from the repository root with a
free monitor port. The PRG, cartridge and label file share a stem so `tools/vice.py screen`
finds the C64 font label and reads the 80×25 shadow in RAM at `$D400`.

```sh
export VICE_PORT=6517
d=build/bank-c64-sq7c
tools/bank/c64_images.py "$d/nethack.prg" "$d/nethack.crt" "$d/nethack.reu" \
    --disk build/reudisk-from-fc90.img
printf 'load "%s/nethack.prg" 0\n> de02 87\ng 080d\n' "$d" > "$d/start.mon"
tools/vice.py launch --crt "$d/nethack.crt" --reu 4096 --reuimage "$d/nethack.reu" \
    --headless --warp -- -easyflashjumper +easyflashcrtwrite \
    -initbreak ready -moncommands "$d/start.mon"
tools/vice.py wait-text 'Who are you?' --timeout 60
tools/vice.py keys 'Agent\n'
tools/vice.py wait-text 'Shall I pick' --timeout 60
tools/vice.py keys y
tools/vice.py wait-text 'Dlvl:1' --timeout 180
tools/vice.py keys ' '
tools/vice.py wait-text 'Agent,' --timeout 60
tools/vice.py screen
tools/vice.py quit
```

- `-easyflashjumper` lets the KERNAL start with the cartridge disabled.
  `-initbreak ready` and `-moncommands` load the PRG from the host (device 0)
  at its own address, `$0801–$CFFF`. The monitor then writes `$87` to
  `$DE02` for 16 KB EasyFlash mode and jumps to `$080D`, the PRG's SYS 2061.
  This order matters. In sq7c, startup clears `nh_cartoff` at `$4F9F`.
  `nh_map` at `$2361` therefore assumes the cartridge is already enabled
  when it selects bank 4 for `nh_c64_start`. Enabling it earlier with PRG
  autostart and a monitor command aborted the BASIC start in my trial.
- `--reu 4096 --reuimage` selects a 4 MB REU and loads its full image.
  The driver supplies `+reuimagerw`. Together with `+easyflashcrtwrite`
  this keeps both images unchanged on exit. Warp speeds up level creation.
  Omit `--headless` to see the VIC-II window.
- The image tool accepts either `nethack_ovN.prg` or far48's
  `nethack.prgnethack_ovN.prg`, rejecting mixed sets. Bank 0 stays empty.
  Banks 1–63 each contribute two 8 KB flash packets at `$8000` and `$A000`.
  For banks 64 up, `src/nhbank.h` in the generated tree subtracts 64 and
  splits the difference across the high address bytes of a 16 KB DMA.
  The image offset for address A in bank b is
  `(b - 64) * $4000 + (A - $8000)`.
- A far overlay at bank `66 + 4*n` therefore places A at `n * $10000 + A`.
  The overlays 106, 110, 114, 130, 134, 138, 142 and 146 match spaces 1–8
  in `nh_farrt.c`'s `nh_space_reu` (`$0A,$0B,$0C,$10,$11,$12,$13,$14`).
  Space 6 starts at `$12C100`. The last two overlays are empty heaps.
  Both machines use `NH_DISK = $200000` and 512 blocks of 4 KB in
  `port/sys/c64/c64sys.c`. The C128 clock switch around DMA is conditional.
- The cartridge's own start (above) replaces this boot.

### Comparison replays

On 2026-12-14, `VICE_PORT=6510 tools/parity/replay.py build/parity/s1.json build/bank-c64-sq7d`
in x64sc 3.7.1 matched character creation (command 0), then stopped with
exit 3 at **command 1**, `\x16?\r>wv`. The host reached Minetown on Dlvl 8,
state `a6b463ced092` (draw 3,493). The C64 stayed on Dlvl 1 at
`c71ba88c6b4c`, unchanged from draw 2,263. [Both screens and the trace](data/c64-sq7d-s1-2026-12-14.md).

The failure is in the linked game. Oscar64 far48 at `-Os` combines loads
from two different objects in `tty_add_menu__invoke`. Every destination
was preselected. Clearing one stale byte at the prompt in a diagnostic
session restored the expected menu and both comparisons through command 2.
The normal replay makes no such change. See [compat #125](OSCAR64-COMPAT.md)
and r115. Command 3 also needs Ctrl-T, which sq7d does not map from INST.
Retry s1 after these are addressed, then run q1 and n4 if s1 matches.

sq7e (the workaround, INST as ^T) in x64sc 3.7.1, 2026-12-14, one game after another on
one VICE: s1 all 1,007 commands (5,817 s), q1 all 1,506 (5,729 s), r1 and r2 all 3,001
(6,678 s and 3,188 s). The n-series ends where the host game ends, at the same command as
on the C128: n4 601, n5 666, n6 546, n8 221, n9 357, n10 429, n12 626, n14 513. r3 all
3,001 (4,121 s). w5 parts at command 2,582 on Dlvl 47 (host state `3dcb0c42adef` at draw
393,664, the C64 `d560b300332a`; the hero at 1 HP dies on the C64 only), 29 commands
before the C128 fills its monster space (ADR-0012). b1 is to come.

The w5 difference was the compiler's (compat #126, r116). Oscar64 inlined
`m_monnam__b5()` into its result wrapper, pushed a frame for the inlined call to
`x_monnam()` and then read the wrapper's parameter through the stack pointer it had just
moved. `x_monnam()` got a stale word for `mtmp`, so `priestname()` read a code byte as the
minion's alignment ("unknown alignment.", then "Program in disorder") as the hero died.
The far fork's far49 fixes it, with two neighbouring faults Codex found in review
(#127, #128). sq7g, sq7f linked with far49, in x64sc 3.7.1, 2026-12-15: **w5 matches the
host to command 2,610** and stops at 2,611 in the C128's state (`51132b75d896`), its full
monster space (20,865 s to command 2,600).
b1, BotHack's game (with `--symbols tools/parity/bothack-symbols.json`), matches all
19,744 commands to the game's end on sq7g (13,205 s to command 19,725); its last screen
differed only in the C64's reset prompt, which the harness now accepts.
The fixes for #125-#128 joined the pinned compiler on 2026-12-18 (ADR-0007, 131 commits)
and the far series moved onto it (far50). sq7h, sq7g's inputs linked with far50, plays the
whole set as sq7g: s1, q1, r1-r3 all commands, the n-series to the host's end, w5 to 2,610
(stopping at 2,611 in `51132b75d896`) and b1 all 19,744 commands (23,845 s).

The [harness](../tools/parity/README.md) selects x64sc for `nethack.crt`.
On sq7d the map and labels give `sys_waitkey` at `$C45E–$C464`, `nh_rng_x`
at `$4638` and `flags` at `$2EB1`. The replay waits for a new entry to
`sys_waitkey` with `$C6` zero before comparing the 80×25 shadow and six RNG
bytes. GETIN alone can empty the buffer before the command runs.

### sq7e — one object for the shared trampolines (2026-12-14, Codex)

Oscar64 far48 can merge copies whose offsets run consecutively even across
different linker objects (r115). All 13 shared entries, their `__invoke`
adapters and `nh_tramp` now use one volatile struct, `nh_tr`. A run of
consecutive offsets therefore addresses consecutive bytes of the same
object. The layout is 17 bytes as before, with the string pointers at
0–3, words at 4–11, bytes at 12–14 and the mark at 15–16. The generator
recognises struct definitions when listing the glue that must stay near
in `nhnear.h`. The C128 has no shared entries.

A single-file far48 compile of the generated `wintty.c` with the real
menu body and stubbed dependencies reproduced sq7d's three-byte indexed
copy. In sq7e the map puts `nh_tr` at `$08AD`. The resident entry stores
the flag at `$08BB` and the bank 17 adapter reads it from that same slot.
These addresses apply only to the test build.

```asm
; tty_add_menu
c0c5     8d bb 08  STA $08bb       ; nh_tr.byte[2]
; tty_add_menu__invoke
11:8016  ad ad 08  LDA $08ad       ; nh_tr.str[0], low
11:8019  8d fd 7f  STA $7ffd
11:801c  ad ae 08  LDA $08ae       ; high
11:801f  8d fe 7f  STA $7ffe
; ... other arguments ...
11:8045  ad bb 08  LDA $08bb       ; nh_tr.byte[2], offset 14
11:8048  8d ff 7f  STA $7fff
; ... save the mark ...
11:8055  20 6d 80  JSR $806d       ; tty_add_menu__b17
```

The [spike](../tests/spikes/run_sharedstr.py) leaves `$56` in the low
byte of the second string pointer, then passes both 1 and 0 for the flag.
With far48 `-Os -xb` in x64sc 3.7.1, sq7d failed both checks (13/15).
The new shared and ordinary wrappers each passed 15/15. A separate
reduced cartridge exercised all 13 generated pairs in their planned banks
with test bodies. All passed. The [handoff](sessions/2026-12-14-codex.md#sq7e)
covers the tree comparison and the pending whole-game link.

## For Jolyon to decide

- Later, if needed: L7 (an ADR first); a speed target for step 5.
- The C64's key for `^T` (its KERNAL turns CTRL-T into DEL).
