<!-- Panel answer, 2026-12-22: gemini-4-neon-xhigh. Verbatim; see docs/FOOTPRINT-PANEL.md for what was checked. -->

Here is an architectural analysis of how far NetHack 3.4.3’s C64/C128 footprint can realistically be pushed down, grounded in the numbers from `sq7h` and `fc101`. Throughout, numbers from the brief are marked **measured** and projections are marked **est.**

---

## 1. Top Ideas, Ranked by Bytes Saved per Unit of Effort & Risk

### Rank 1: Replace 4 KB-blocked RAM-disk files with `DLB` + block compression + `ZEROCOMP` level saves
* **Attacks:** REU RAM disk (**911 KB** measured; **583 KB** file payload).
* **Mechanism:** NetHack 3.4.3 already ships `DLB` (`src/dlb.c`), which concatenates `data`, `quest.dat`, `rumors`, help texts, and all 113 special levels into a single indexed archive (`nhdat`). Simply enabling `DLB` removes **328 KB** of 4 KB-block internal fragmentation (113 special levels average 1.9 KB raw, wasting **239 KB** in 4 KB blocks alone). Next, compress `nhdat` entries in 2–4 KB blocks with **LZSA2** or **ZX0** (6502 decompressors are ~150–250 B; LZSA1/2 decodes at ~20–35 KB/s at 1 MHz), and bit-pack the `.des` maze grids in `lev_comp` (4-bit tiles/RLE instead of ASCII bytes). Finally, move read-only `nhdat` out of writable REU RAM onto **EasyFlash** (once code shrinks below ~750 KB) and enable NetHack’s built-in `ZEROCOMP` (or LZSA1) in `savelev()`/`getlev()` for live level saves.
* **Size estimate:**
  * Prose (`data` 209 + `quest.dat` 93 + `rumors` 43 + `help` 50 = ~395 KB measured) → **~135–160 KB** (est., 35–40% ratio).
  * 113 special levels (213 KB measured) → **~55–75 KB** (est., 25–35% ratio).
  * Total read-only `nhdat`: **~190–235 KB** (est.), saving **~680–720 KB** immediately — and **911 KB of REU** once relocated to EasyFlash.
  * Live level saves (~8–15 KB raw/level × ~55 visited levels) shrink to **~2–4 KB/level** (**~120–200 KB** est. for a full ascension).
* **Speed cost:** Negligible. Reading a `quest.dat`/help entry or loading a 2 KB compressed special level takes ~50–100 ms once per level/query; `savelev`/`getlev` already happen only on stair transitions.
* **Risk & rules:** Very low. Breaks **no rules**; 100% ADR-0011 parity.
* **Proof:** Run `dlb` + `lzsa -r -f2` (2 KB chunks) on the existing RAM-disk files on the host (15 minutes).

---

### Rank 2: Build-time dictionary-compressed string pool (eliminating inline literals & `nh_args` glue)
* **Attacks:** Code banks (**210 KB** string literals measured + est. **60–100 KB** of cross-bank `nh_args` copy code), REU far data (**~27 KB** across `farchars`, `faronames`, `farmnames`, `farrnames`), and resident RAM (**1 KB** `nh_args` stack).
* **Mechanism:** NetHack has ~4,500–5,500 calls to `pline`, `You`, `There`, `Your`, `Norep`, `Sprintf`, etc. Currently, string literals sit uncompressed in caller banks and generate caller-side copy stubs into `nh_args` before every cross-bank call. At build time (transforming a build copy so `upstream/` stays read-only), extract all message/table literals into a global read-only pool on EasyFlash compressed with **byte-aligned word/BPE dictionary coding** (`0x01–0x7F` literals/top tokens, `0x80–0xBF` top 64 NetHack words like `"You "`, `" the "`, `" hits "`, `"scroll of "`, `0xC0–0xFF` + next byte = 16,384-entry dictionary). Rewrite `pline("...", ...)` to `pline_id(STR_xxxx, ...)`; teach `sformat`/`pline` to stream directly from the decoder (using a ~64 B stack or recursive BPE buffer).
* **Size estimate:**
  * 210 KB code strings + ~27 KB `far*names`/`farchars` → **~105–120 KB** (est., ~45–50% for short random-access strings, saving **~115–130 KB**).
  * Removing `nh_args` marshaling stubs across ~5,000 call sites → **~60–100 KB** of code saved (est., ~12–20 B/call) + **~1 KB** resident RAM.
  * **Total: ~180–230 KB saved (est.).**
* **Speed cost:** Net **neutral or faster** — decoding ~30 cycles/char into the line buffer replaces copying raw strings across banks into `nh_args`.
* **Risk & rules:** Low. No gameplay change; keeps `upstream/` read-only via build-stage transform; 100% parity. Needs care for strings whose `char *` is inspected by pointer (`strcmp`, indexing) — keep those in a small uncompressed/far-decoded subset.
* **Proof:** Write a 100-line Python BPE/word-dictionary compressor over the extracted string literals from `sq7h` and grep the assembly output for `nh_args` call-site overhead.

---

### Rank 3: Close the ~900 KB code-inflation gap & pack/compress cold REU code banks
* **Attacks:** REU code (**92 banks = 1,472 KB** allocated / **1.18 MB** used measured) and cartridge code (~942 KB used).
* **Mechanism:** Two distinct wins without leaving native 6502:
  1. **Diagnose & shrink the native code bloat** (see Section 5: `measure_oscar64.py` reports 1.22 MB yet the linked banks hold ~2.12 MB). Outlining repeated far-pointer lookup sequences and cross-bank stubs into `jsr` helpers, plus post-link procedural abstraction (tail-merging / common-sequence outlining), typically trims native 6502 `-Os` code by **15–25%** (est.).
  2. **Eliminate 16 KB REU bank padding + compress cold banks:** REU DMA does not require 16 KB alignment; storing cold clusters contiguously (or LZSA2-compressed in 2–4 KB chunks) recovers **~290 KB** of internal bank fragmentation immediately and compresses the cold 1.18 MB by ~45–50%.
* **Size estimate:**
  * Packing + LZSA2 on the 92 cold REU banks alone: **1,472 KB REU → ~580–650 KB** (est., saving **~820–890 KB** of REU).
  * Fixing the ~900 KB bloat / outlining across all code: **~250–450 KB** additional savings (est., pending Experiment 1).
* **Speed cost:** Variable-size uncompressed REU DMA is **faster** than 17 ms fixed-16 KB loads. LZSA2 decompression of a 2–4 KB cold chunk takes **~60–150 ms** at 1 MHz — acceptable for cold commands (`eat`, `pray`, `topten`, `options`, `sp_lev`), unacceptable for hot combat/AI loops (so keep the top ~60 banks uncompressed on EasyFlash).
* **Risk & rules:** Low–medium (Watch Oscar64 `-Os` codegen regressions — replay suite catches them). 100% parity, zero rules broken.
* **Proof:** Experiment 1 below (audit the 1.22 MB vs 2.12 MB delta and run `lzsa` on the 92 REU bank binaries).

---

### Rank 4: Separate read-only tables from writable REU far spaces + sparse level grids + fix `farheapm`
* **Attacks:** REU far data (**~160 KB** initial, up to **512 KB** address space measured) and live mutable RAM (critical for no-REU tiers).
* **Mechanism:**
  1. **Move read-only data to EasyFlash ROM:** `mons[381]` (24.5 KB), `farmnames` (4.0 KB), `faronames` (7.4 KB), `farrnames` (2.4 KB), `obj_descr[443]` + immutable fields of `objects[443]` (~13–14 KB of 15.6 KB; only `oc_name_known`, `oc_descr_idx`, sparse `oc_uname` are mutable — ~1.5 KB!), const parts of `farchars` (~13 KB), and const tables in `farglob`/`farmisc` (`roles[]`, `races[]`, `artilist[]`, `cmds[]`, `extcmdlist[]`, `options` tables — ~20–25 KB est.). That is **~85–90 KB** of read-only data currently sitting in writable REU!
  2. **Replace `level.monsters[80][21]` (3,360 B) and `level.objects[80][21]` (3,360 B)** in `farlevel` (20.2 KB measured): >95% of the 1,680 cells are `NULL`. Replace both grids with two **210-byte occupancy bitmaps** (1 bit/cell) + 21-row bucket heads (84 B) indexing `fmon`/`fobj`: empty-cell lookups stay O(1) via bit test, hits scan only 1–3 entries on that row. Saves **6.2 KB** of live mutable RAM.
  3. **Fix `farheapm` exhaustion (`w5` Dlvl 47):** 64 KB holds 768 80-byte monster slots (3 per 256 B page), yet NetHack caps live monsters per level at `MAXMONNO = 120` (**9.6 KB**!). Fixing the leak or non-reclaiming slab/bump allocator shrinks peak monster storage from 64 KB to **~10–12 KB** and removes the ADR-0012 parity exception.
* **Size estimate:** Cuts writable static REU data from **~160 KB → ~65–70 KB** (est.), collapses 8 × 64 KB far spaces to **3–4 writable spaces** (freeing **256 KB** of REU address space + resident page tables), and trims live mutable state to **~35–48 KB** total.
* **Speed cost:** Slight (5–15 cycles on occupied `m_at`/`o_at` hits; reading const tables from EasyFlash ROM is actually *faster* than REU page faults!).
* **Risk & rules:** Low–medium. Requires splitting `objects[]` into `const` vs mutable arrays (minor `port/` macro shim, keeps `upstream/` read-only if done via `OBJ_DESCR` / accessor macros or minimal patch). 100% parity (strictly *improves* parity on `w5`).
* **Proof:** Inspect the linker map of `farglob`/`farmisc`/`farobjs` to sum truly read-only symbols; instrument `farheapm` alloc/free counts on `w5`.

---

### Rank 5: Hybrid Native + NetHack-Tailored Bytecode VM (The Architectural Breakthrough)
* **Attacks:** **ALL** banked code (**~2.12 MB** linked / **1.22 MB** measured → **~400–500 KB** est.), resident bank-call stubs (**~3–5 KB** RAM est.), and the 16 KB bank window constraint.
* **Mechanism:** Compile the **hottest ~5–8%** of NetHack (`vision.c`, `mfndpos`, `m_move` inner loops, `mklev`, screen blit, RNG, far runtime — ~60–100 KB) to **native 6502** on EasyFlash. Compile the remaining **92–95%** of the 130,000 lines (`seffects`, `eat`, `read`, `zap`, `spell`, `shk`, `priest`, `questpgr`, `options`, `readobjnam`, `mdamagem`, `end`, etc.) to a **custom compact 16-bit stack/register bytecode** executed by a ~1.5–2 KB hand-assembled 6502 VM.
  * **Key NetHack-specific opcodes (superinstructions):**
    * Native far-space field loads/stores (`LD_MON_U8 off`, `LD_OBJ_I16 off`, `LD_LEVL_XY`, `LD_U_OFF`) and **bitfield extract/insert** opcodes (NetHack structs are packed with C bitfields that explode on 6502).
    * Compact `CALL_FN` (2 B for top 256 functions like `rn2`, `pline`, `mon_nam`; 3 B for all others) — **eliminates all resident bank-call stubs**.
    * `PLINE_ID` / `PUSH_STR_ID` (2 B compressed string ID).
    * Top 64–128 offline-mined peephole superinstructions (~15–25% extra density + ~25% speedup).
  * **Toolchain choice (crucial!):** Rather than only extending Oscar64’s existing bytecode mode (which still inherits Oscar64’s 128-bug compiler risk), compile `upstream/` with **Clang targeting 16-bit LLVM IR** (e.g., `--target=msp430` or `llvm-mos`, preserving 16-bit `int`/pointers and struct layouts!) and write a ~1,500–2,500-line deterministic **IR-to-bytecode compiler**. Clang eliminates miscompilations of NetHack C, cuts build RAM from 14 GB to <1 GB, and lets the VM fetch seamlessly across **8 KB bank boundaries** (making `mdamagem`'s 13.7 KB shrink to **~3 KB**!).
* **Size estimate:** ~60,000 C statements × ~5.5–7 bytes/statement (consistent with p-code / dense 16-bit bytecode, ~35–45% of x86-64 `.text` and 3.5–5× denser than far-instrumented 6502) = **~340–430 KB** of cold bytecode + **~60–100 KB** hot native = **~400–530 KB total code** (est.; or **~260–320 KB** if coldest bytecode blocks are LZSA-compressed). **Saves ~1.5–1.7 MB** and eliminates **all 92 REU code banks (1.44 MiB REU)**!
* **Speed cost:** Interpreted bytecode runs ~8–15× slower than native 6502 (~40–80 cycles/op). Because 90%+ of turn CPU time stays in native 6502 (`vision`, `mfndpos`, `newsym`, screen) AND **17 ms REU bank-load stalls drop to zero**, average turn time is **equal to or faster than today** on C64! (One-off cold commands like reading a scroll execute a few hundred VM ops = ~10–30 ms — imperceptible.)
* **Risk & rules:** Highest engineering effort (4–10 weeks), medium-low risk once VM opcodes are unit-tested (strictly *lower* long-term risk than maintaining 158 patches on Oscar64!). Breaks the "Oscar64 native only" build convention, but **100% preserves ADR-0001 (real NetHack C) and ADR-0011 (exact host replay parity)**.
* **Proof:** Experiment 2 below (compile `mdamagem`, `readobjnam`, `domove`, `seffects` to 16-bit LLVM IR / bytecode prototype and measure exact byte ratios).

---

### Rank 6: Reclaim 16–24 KB of C64 Resident RAM (8 KB ROMH window + 40-column mode)
* **Attacks:** Resident RAM (**64 KB** ceiling; currently 35 KB visible, **416 B** near heap free on `r2`).
* **Mechanism:**
  1. **8 KB ROMH window (`$01 = $36`, EasyFlash 16 KB mode `EXROM=0, GAME=0`):** Per the C64 PLA equations, `LORAM=0, HIRAM=1` maps **RAM at `$8000-$9FFF`** (instant **+8 KB** of contiguous always-visible RAM, lifting visible RAM from 35 KB to **43 KB**!) while keeping **EasyFlash ROMH (`$A000-$BFFF`, 512 KB across 64 banks)** directly readable! Accessing the other 512 KB (ROML, ideal for compressed `nhdat`/strings) only flips `$01=$37` inside a tiny copy/decode stub in `$0400-$7FFF`. Even better: with bytecode, flipping `$01=$35` turns off cart + KERNAL completely in 5 cycles, exposing **all 24 KB** at `$8000-$BFFF` and `$E000-$FFFF` whenever running from RAM! (Once functions fit under 8 KB via bytecode or splitting the 41 functions >6 KB.)
  2. **Native 40×25 VIC text mode (panning viewport around `@`)**: Replaces 8 KB hires bitmap (`$E000-$FF3F`) + 1 KB color matrix + 2.25 KB text/inverse shadow (`$D000-$DCC9`) + ~0.8 KB 4×8 font (**~12 KB** total) with 1 KB screen RAM + hardware Color RAM + hardware Char ROM — **saving ~11 KB of C64 RAM** and accelerating screen draws **5–10×**!
* **Size estimate:** Frees **8 KB** (ROMH window alone) to **~19–27 KB** of C64 RAM (with 40-col + cart-off paging).
* **Speed cost:** **Major speedup** (5–10× faster rendering; more RAM for far-cache frames cuts 350–600-cycle page faults).
* **Risk & rules:** Low technical risk. 40-col breaks **ADR-0004** (soft 80 columns), **not** ADR-0001/ADR-0011 — replay parity stays intact if the test harness compares the logical 80×25 screen buffer (or TTY call log) while the VIC renders a 40×25 window onto it.
* **Proof:** Prototype `$01=$36` ROMH switching + a 40-col viewport driver on `n5` in VICE and time a turn at 1 MHz.

---

### Rank 7: Pack `struct monst`, `struct obj`, and `struct rm` for RAM-constrained tiers
* **Attacks:** Live mutable working set (essential for no-REU tiers).
* **Mechanism:** Shrink `struct monst` (80 B → **~56 B** est. by narrowing `m_id`, timestamps, and packing fields without 256 B slab waste) and `struct obj` (48 B → **~36 B** est. by shrinking `quan`/`owt` where safe or using a small overflow side-table for >65,535 gold/stacks). Optional: pack `struct rm` from 4 B to 3 B (`1,680 B` saved, at a minor shift/mask cost).
* **Size estimate:** Saves **~5–8 KB** of peak live RAM on crowded levels (est., ~25% of monster/object heaps).
* **Speed cost:** Slight (~5–15% on struct field accesses).
* **Risk & rules:** Medium — integer narrowing risks subtle edge-case divergences (e.g., giant gold piles or late-game turn counters); must be guarded by `w5`/`b1` replays.
* **Proof:** Audit actual field min/max values across `b1` (19,744 cmds) and `w5` (Dlvl 47) in the host build.

---

## 2. Unconventional Techniques (with Confidence Ratings)

1. **EasyFlash writable NOR flash (EAPI) as a log-structured level-save store + `$DF00-$DFFF` scratch RAM** *(Confidence: **High** for no-REU tiers)*
   * EasyFlash’s AM29F040 chips are byte-programmable in-circuit via EAPI (64 KB erase sectors, 100k cycles; instant RAM-backed emulation on Ultimate-II+/U64). Once hybrid bytecode + compressed `nhdat` fit in ~650–700 KB, the remaining **300–350 KB (5–6 sectors)** can append compressed 2–4 KB saved levels on stair transitions (~60–100 ms/write; sector GC every ~20 stairs), yielding a **zero-REU, zero-disk, single-cartridge C64 NetHack**. Moreover, without an REU, EasyFlash’s **256 B RAM at `$DF00-$DFFF`** has no conflict and can hold the VM’s bank-switching stub or EAPI state.
2. **VIC-II unused Color RAM (`$D800-$DBFF`) in Hires Bitmap Mode** *(Confidence: **High**)*
   * If keeping 80-column hires bitmap mode (`ECM=0, BMM=1, MCM=0`), the VIC-II **never reads hardware Color RAM (`$D800-$DBFF`)** — pixel colors come solely from the video matrix (`$D000-$D3E7`). That leaves **1,024 × 4-bit nybbles = 512 bytes of free SRAM** mapped whenever I/O is visible (`$01=$37`). The 250-byte inverse-flag array (`$DBD0-$DCC9`) fits directly into 500 nybbles of Color RAM, freeing under-I/O RAM alongside the unused gaps at `$DCD0-$DFFF` (816 B), `$FF40-$FFF9` (186 B), and the cassette buffer `$033C-$03FB` (192 B) — **~1.7 KB** of free C64 RAM.
3. **C128’s unused Bank 1 (64 KB RAM), VDC VRAM (12–60 KB), and Z80 CPU** *(Confidence: **High** for Bank 1 & VDC; **Low–Medium** for Z80)*
   * The brief’s C128 map (`fc101`) only uses Bank 0! **Bank 1 provides 64 KB of zero-wait-state RAM** via MMU `$D500-$D50B` — enough to hold NetHack’s *entire* live mutable state without an REU.
   * **VDC VRAM** uses only 4 KB of 16 KB (64 KB on C128DCR) for 80×25 text+attributes, leaving **12 KB (or 60 KB on DCR)** of auto-incrementing byte RAM (`$D600/$D601`) for level caches or decompression buffers.
   * The **Z80** (~2 MHz effective due to wait states) produces ~40% denser native code than 6502 and has `LDIR`/16-bit regs, making it viable for running a bytecode VM or LZ decompressor, but dual-CPU maintenance and zero C64 portability make it poor ROI vs a 6502 bytecode VM.
4. **Clang 16-bit LLVM IR → Superinstruction Bytecode VM** *(Confidence: **High**)*
   * Unconventional for retro ports (which usually hack 6502 C compilers), but strictly superior here: using Clang as the C frontend eliminates the project’s #1 reliability hazard (Oscar64 miscompilations) while hitting ~3.5–5× code compression.
5. **Run-time code decompression from flash into `$8000-$BFFF` RAM** *(Confidence: **High** for cold code, **Medium** for warm)*
   * Since `$8000-$BFFF` already runs RAM-copied code with the cartridge switched off, LZSA1/2-decompressing 2–4 KB cold code chunks from EasyFlash into `$8000-$BFFF` works even for native 6502 (at ~50–120 ms/miss).
6. **Procedural / runtime data regeneration** *(Confidence: **High** for template-packed `mons[]` & bit-packed `.des`; **Low** for true procedural replacement)*
   * True procedural replacement of special levels or tables breaks ADR-0011 parity. However, **`struct permonst`** is padded to 64 B (24.5 KB) with mostly-empty `mattk[6]` slots: storing variable-length records + unpacking on demand into a 512 B (8-slot) LRU cache cuts `mons[]` to **~7–9 KB** (est.). (Only worthwhile if EasyFlash is full — otherwise keeping 24 KB unpacked on ROM is faster.)
   * **Dropping `data` (209 KB) & `help` (50 KB)** in a minimal build saves ~95 KB compressed with **zero impact on gameplay/RNG parity** (only `/` encyclopedia lookup is omitted).
7. **Self-modifying code (SMC)** *(Confidence: **High** for VM/runtime, **N/A** for ROM code)*
   * Patching absolute operands (`lda $ffff,y`) inside the bytecode VM fetch loop and far-space page translator saves ~20–25% cycles and ~1–2 KB of resident RAM/ZP pressure.
8. **1541’s 2 KB RAM and 1 MHz 6502** *(Confidence: **High** it cannot hold game state; **Medium–High** as a streaming decompressor)*
   * 2 KB RAM cannot even hold `levl` (6.7 KB), and IEC serial latency ruins it as swap RAM. Its one legitimate use (Tier c) is running an **in-drive LZ/RLE decompressor** inside the 1541’s 2 KB RAM that streams uncompressed bytes over a 2-bit fastloader, overlapping decompression with serial transfer and saving a C64 input buffer.
9. **SID & VIC registers as RAM** *(Confidence: **High** that this is a dead end)*
   * SID registers are write-only (except OSC3/ENV3, unusable without breaking deterministic RNG). Unused VIC sprite registers offer ~17 bytes — novelty only.

---

## 3. Tiers of "How Close to Stock"

First, establish the **true live mutable working set** of NetHack 3.4.3 on a single level (after moving read-only tables to ROM, fixing `farheapm`, and replacing `level.monsters`/`objects` with bitmaps):
* Current level (`levl` 6.7 KB + bitmaps 0.5 KB + rooms/traps/engr 2.0 KB + vision/seenv 2.5 KB): **~11.7 KB** (est.)
* Live monsters (typical 40 × 80 B = 3.2 KB; `MAXMONNO` 120 × 60–80 B = **7.2–9.6 KB**)
* Live objects (typical 100 × 48 B = 4.8 KB; crowded Castle/Minetown 300 × 36–48 B = **10.8–14.4 KB**)
* Mutable globals (`u`, `flags`, `context`, `mvitals`, mutable `objects[]`, timers, dungeon tree): **~10–12 KB** (est.)
* **Total live mutable state: ~30–35 KB typical, ~40–48 KB worst-case crowded level.**

| Tier | Verdict | Est. Budget | Main Obstacle |
|---|---|---|---|
| **(a) EasyFlash 1 MB + 512 KB REU (real 1750/1764)** | **Fully achievable — 100% parity, 80-col intact, faster than today.** | **EasyFlash:** ~850–900 KB (80 KB hot native + 400 KB bytecode + 110 KB strings + 60 KB const tables + 220 KB `nhdat`). **512 KB REU:** ~100 KB live mutable far data + ~400 KB compressed RAM disk (~120+ levels). | Building & validating the hybrid bytecode VM (native-only compression lands ~100–250 KB short unless the 900 KB bloat drops sharply). |
| **(b) EasyFlash 1 MB + NO REU at all** | **Achievable with 100% logic/RNG parity** (single cart via EAPI flash, or +1541 for saves), trading 80-col for 40-col. | **64 KB C64 RAM:** 1 KB 40-col screen + 8 KB VM/runtime/stack + **35–48 KB** live mutable state = **44–57 KB** (using `$01=$36` ROMH window or cart-off VM paging). **EasyFlash:** ~680 KB compressed code/strings/`nhdat` + **~340 KB** EAPI flash log for saved levels. | **Peak live RAM on crowded endgame levels** (~48 KB state vs ~55 KB usable RAM). Requires Rank 4 + Rank 7 packing and a spill/eviction safety valve to flash/disk if `farheapo` spikes. |
| **(c) Stock C64 + 1541 (64 KB RAM, 170 KB/side, no cart, no REU)** | **Borderline stunt, not comfortably playable** without breaking ADR-0001/0011. | **Disks:** ~450–600 KB compressed code+`nhdat` (**3–4 read-only sides**, or 2–3 without `data`) + **1 writable save side**. **64 KB RAM:** 1 KB screen + 8 KB VM/fastloader + 38–46 KB live state leaves only **9–17 KB** for demand-paged bytecode cache. | **Simultaneous RAM collision** between live level state and the active bytecode working set (~20–30 KB/turn), causing constant 1–3 s 1541 seeks and frequent disk swaps on rare actions/level changes. |
| **(d) Real sweet spots in between** | **1. Stock C128 + 1 MB Magic Desk 128 + 1571 (NO REU!)**<br>**2. C64 + EasyFlash 1 MB + 512 KB REU (1750)**<br>**3. Stock C64 + EasyFlash 1 MB standalone (no REU/disk, 40-col)** | On **C128**, Bank 1 (64 KB) holds all live mutable state, VDC keeps 80-col out of CPU RAM, 1 MB cart holds hybrid bytecode + `nhdat`, and 1571 burst mode saves compressed levels in <0.5 s — **zero REU, stock C128, full 80-col, 100% parity!** | C128 sweet spot needs Bank 1 MMU integration; C64 standalone cart needs EAPI flash wear-leveling + 40-col viewport. |

---

## 4. What to Do First (Two High-Signal Experiments)

1. **Experiment 1 (2–4 hours, zero target changes): Forensic footprint audit + host compression benchmark on `sq7h`.**
   * Reconcile `measure_oscar64.py` (**1,220,167 B**) against the linked 155 banks (**~2.12 MB**): dump per-category byte totals for pure function bodies, far-pointer translation code, `nh_args` wrappers, string literals, jump tables, runtime duplication, and bank padding. Simultaneously inspect `farheapm` allocation/free high-water marks on `w5`.
   * Run `dlb` + `lzsa -r -f2` on the RAM-disk files, static BPE/word-dictionary compression on the 210 KB string literals, and `lzsa` on the 92 REU banks.
   * **Why first:** In one afternoon, this turns every major estimate into a hard measurement and tells you immediately whether a **native-only** build can reach 512 KB REU (Tier a) or whether bytecode is mandatory.

2. **Experiment 2 (1–2 days): Bytecode density & hot-set boundary measurement.**
   * Take the 10 largest cold functions (`mdamagem`, `readobjnam`, `domove`, `seffects`, `parseoptions`, `load_maze`, etc. — ~100 KB native) and compile them with **Clang `--target=msp430 -Oz`** (or `wasm32` + `wasm-opt -Oz`, and/or Oscar64’s bytecode mode if available) to measure true 16-bit IR/bytecode instruction counts and size against native 6502.
   * Using `bankgen.py`’s existing execution profile from `b1`/`w5`/`r1`, plot **cumulative cycles vs cumulative code size** (top 1%, 3%, 5%, 10% of functions).
   * **Why second:** Immediately validates the exact bytecode compression factor (confirming whether EasyFlash holds all code + `nhdat` + 300 KB EAPI flash) and proves how tiny the native-6502 hot core needs to be to keep turn times under ~0.5–1 s.

---

## 5. Things in the Description That Look Wrong or Questionable

1. **The ~900 KB code-size discrepancy:** The brief states *"the game's code alone is 1,220,167 bytes... about 210 KB of it string literals"*, yet the linked game fills **63 cartridge banks (~942 KB used)** plus **92 REU banks (1.18 MB used, 1.44 MiB allocated)** — roughly **2.12 MB** of banked content. Where did the extra **~900 KB** come from? Likely candidates are far-pointer access instrumentation added only in `far50` links, `nh_args` cross-bank wrappers, per-bank runtime/inlining duplication (note `-Os` is combined with **`-Ot`** — worth verifying whether `-Ot` is overriding size optimization or triggering inlining!), or `measure_oscar64.py` measuring unbanked code. Answering this is critical before designing any code compressor.
2. **Why is a 64 KB monster space (`farheapm`) filling up on `w5` at Dlvl 47?** At 80 B/monster in 256 B pages (3 monsters/page), 64 KB holds **768 monsters**, whereas NetHack caps live monsters per level at `MAXMONNO = 120`. Hitting 768 slots across 47 levels (~16 monsters/level!) strongly suggests a **memory leak, non-reclaiming bump allocator, or `mextra`/name fragmentation** — not genuine NetHack demand. Fixing this removes ADR-0012’s parity exception and cuts live monster RAM by >5×.
3. **RAM-disk accounting & 328 KB of avoidable block waste:** The listed read-only files sum to `209 + 93 + 43 + 50 + 213 = 608 KB`, yet the text says **583 KB in use** of a **911 KB** image. More importantly, storing 113 special levels (~213 KB) in separate 4 KB blocks burns 452 KB (**239 KB wasted** on special levels alone) when NetHack 3.4.3 already includes `DLB`.
4. **The "600 KB LZMA upper bound" is inverted and misleading:** First, 600 KB is a **lower bound on compressed size** (upper bound on compression ratio), not an upper bound on size. Second, it only bounds compressing the *current bloated native 6502 + uncompressed RAM-disk representation* — changing the representation (bytecode + deduplicated strings + packed data) can go **well below 600 KB**.
5. **REU totals & binary/decimal KB mixing:**
   * 92 REU banks × 16 KiB = **1,472 KiB** of address space (plus up to 512 KiB for 8 far spaces = 1,984 KiB, which explains why the RAM disk starts at 2 MB), yet the brief reports **1.18 MB** for the 92 banks (~290 KB internal bank padding) and **1.27 MB** for code + 160 KB far data (`1.18 + 0.16 = 1.34`, not `1.27`, likely mixing decimal MB and MiB or overlapping counts).
   * `farchars` spans `$C100-$FFFF` = **16,128 bytes = 15.75 KiB**, yet the table lists **15.9 KB** (decimal KB — meaning `farchars` is at **98.6% capacity** with only ~228 bytes free!).
6. **Two hardware assumptions worth revisiting:**
   * *"The KERNAL stays in (it is mapped whenever the cartridge is)"* — true while executing cart code at `$01=$37`/`$36`, but resident code in `$0800-$7FFF` or `$C000-$CFFF` can switch `$01=$35` in 5 cycles to access all RAM under `$8000-$BFFF` and `$E000-$FFFF`, and `$01=$36` in 16 KB cart mode keeps ROMH (`$A000-$BFFF`) mapped while immediately exposing **`$8000-$9FFF` as 8 KB of free RAM**.
   * **C128 Bank 1 (64 KB RAM) and VDC's 12 KB free VRAM** are not mentioned at all in `fc101`'s memory map — using them is likely the single fastest path to a **no-REU C128 port**.
