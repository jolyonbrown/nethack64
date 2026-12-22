<!-- Panel answer, 2026-12-22: gemini-4-carbon-high. Verbatim; see docs/FOOTPRINT-PANEL.md for what was checked. -->

The headline conclusion: **getting the entire game onto a 1 MB EasyFlash + 512 KB REU (with 100% `ADR-0011` replay parity) requires no gameplay compromises and not even a custom VM**—about 1.8–2.1 MB of the current 2.9 MB footprint is block padding, inlined far-pointer scaffolding, unpooled strings, `xcrypt`-whitened text, and uncompressed cold banks. **Eliminating the REU entirely (EasyFlash 1 MB alone)** is achievable if you add a hybrid bytecode VM and use EasyFlash's own flash sectors for saved levels, though late-game active-object heaps push 64 KB internal RAM to its absolute limit. **A stock C64 + 1541** is buildable across 3–4 disk sides, but overlay and heap thrashing over IEC would cost seconds per combat turn and likely force giving up strict late-game parity.

---

## 1. Top Ideas, Ranked by `Bytes Saved / (Effort × Risk)`

*(Note: Because the description reports `1,220,167 B` of code in `measure_oscar64.py` yet occupies `155 × 16 KB` banks—a major discrepancy examined in §5—code savings below are stated against the conservative `1.22 MB` measured code baseline, with banked-slot savings noted alongside.)*

### 1. Pack Static Files via NetHack's `DLB`, Strip `xcrypt`, and Add Streaming `ZX0` + Compressed `savelev`
* **Attacks**: REU RAM disk (**911 KB** preloaded image / **583 KB** raw files `[measured]`, plus dynamic `level.<N>` files above 911 KB).
* **Mechanism**:
  1. Enable NetHack's built-in Data Librarian (`#define DLB` in `config.h`, `src/dlb.c`) so `data`, `quest.dat`, `rumors`, help texts, and all 113 `*.lev` files pack contiguously into a single read-only `nhdat` archive instead of burning at least one 4 KB RAM-disk block per file.
  2. Patch `makedefs.c` (`-q`, `-r`) to stop XOR-whitening `quest.dat` and `rumors` via `xcrypt()`, and bypass runtime `xcrypt()` in `qt_pager.c` and `rumors.c`. Cipher-whitened lines defeat LZ/dictionary compressors; plain ASCII compresses ~2.7–3×.
  3. Compress each `nhdat` entry (using 2 KB seekable chunks for `data` and `quest.dat`) with **ZX0**, whose 6502 decompressor is **~90 bytes** of resident assembly.
  4. **Parity trap in `rumors.c`**: `getrumor()` draws `rn2(rumor_byte_size)`—sampling by *raw byte offset*, which weights probability by the preceding line's length. Preserve the exact Unix byte size in the header and binary-search a cumulative uncompressed line-offset table (~500 lines × 2 B ≈ **1 KB** `[estimate]`) or count decoded bytes while streaming ZX0 so `rn2()` gets the identical modulus and picks the identical line.
  5. Wrap `bwrite()`/`mread()` in `save.c` (`savelev`/`getlev`) with fast RLE+LZSS streaming (`levl[80][21]` is mostly uniform `STONE`/unseen tiles).
* **Size estimate**: Removing 4 KB block slack saves **~328 KB** `[derived from 911 KB − 583 KB]` immediately. ZX0 on un-`xcrypt`ed text (`data` 209→~75 KB, `quest.dat` 93→~32 KB, `rumors` 43→~16 KB, help 50→~18 KB) and binary `.lev`s (213→~55 KB) shrinks 583 KB to **~196 KB** `[estimate]`—**saving ~715 KB** off the 911 KB image. Compressed `savelev` shrinks visited levels from ~15–22 KB to **~2.5 KB/level** `[estimate]` (~125 KB across 50 levels vs ~800+ KB raw). *(Optional rule break: `data` [209 KB raw / ~75 KB ZX0] is only read by `/` `do_look` encyclopedia queries; dropping it saves 75 KB with zero RNG/parity impact unless a replay queries lore.)*
* **Speed cost**: ~50–70 ms extra when loading a special `.lev`; ~0.2 s on stair changes for `savelev`; **0 cycles** during normal turns.
* **Risk & Rules**: Very low risk. Uses upstream `dlb.c`; tiny hooks in `c64sys.c`, `rumors.c`, `qt_pager.c`, `save.c`. **100% `ADR-0011` parity.**
* **Proof**: Pack `nhdat` without `xcrypt`, run `zx0`, verify byte count in an hour, and replay `s1` and `b1`.

### 2. Out-of-Line Far-Pointer Translation & `nh_args` Marshaling Thunks in `far50`
* **Attacks**: Cartridge & REU code (**1,220,167 B** `[measured]` / **155 banks**); costs ~400 B resident RAM.
* **Mechanism**: Before every dereference into the 8 REU far spaces, `far50` emits inline page-table lookup, fault check, frame pinning, and ZP pointer setup (~14–22 bytes per site), plus inline `nh_args` string-copy loops at cross-bank calls. Modify the `far50` lowering pass (`tools/oscar64-upstream/patches/`) under `-Os` to replace inline translations in cold/warm functions with a **3-byte `JSR __far_xlate_<space>_ax`** into 8 tiny resident thunks (leaving inline expansion only in the top ~30 profiled hot functions like `m_move`, `vision_recalc`, `newsym`), and factor `nh_args` copy prologues into a descriptor-driven resident helper.
* **Size estimate**: In 6502 C targets with software paging, inline address translation and bank-call marshaling typically constitute **22–35% of instruction bytes**—saving **~220–350 KB** `[estimate]` off the 1,005 KB non-string code (and likely **>500 KB** if `far50` expansion explains the 155-bank bloat; see §5).
* **Speed cost**: `+12 cycles` (`JSR`/`RTS`) per non-hot translation: **~3–7% slower** `[estimate]` on average turns if hot loops remain inlined.
* **Risk & Rules**: Medium risk (compiler backend change, historically your #1 divergence vector, though confined to one lowering pattern). Breaks no rules; **100% `ADR-0011` parity**.
* **Proof**: Disassemble `mdamagem` (13.7 KB) and `domove` (12.5 KB), tally exact bytes spent on far translations and `nh_args` copies, and test thunk lowering on `farglob` alone against `s1`.

### 3. Global String-Literal Pooling + Recursive Byte-Pair (`BPE`) Compression
* **Attacks**: Cartridge & REU code (**~210 KB** string literals `[measured]`), `farchars`/name spaces (**29.7 KB** `[measured]`), and cross-bank `nh_args` copies.
* **Mechanism**: String literals currently sit inside the caller's `$8000-$BFFF` code bank, forcing `nh_args` stack copies across every banked call. Extract all read-only string literals (`pline`, `You`, `Your`, `verbalize`, `Sprintf`, `sformat`, `yn_function`) into an indexed table compressed with a static **128-entry recursive BPE dictionary** over byte values `0x80..0xFF` (encoding `"You "`, `"The "`, `"%s "`, `"don't "`, common English digrams; **256-byte resident pair table**). Decode on the fly inside `sformat`/`putstr` into a resident 128-byte buffer (plus a 2-slot scratch ring for nested `Sprintf("%s", ...)`). Also compress `farchars` (currently at **15.9 KB** out of `$C100-$FFFF` = 15.75 KiB— dangerously near overflow!).
* **Size estimate**: Recursive BPE achieves **~48–55% reduction** on roguelike English + printf strings: 240 KB (`210 KB + 29.7 KB`) → **~115 KB** (**~125 KB saved** `[estimate]`), plus **~25–45 KB** `[estimate]` of deleted `nh_args` string-marshaling code = **~150–170 KB total saved**.
* **Speed cost**: ~25 cycles/char decoded; at ~80 chars printed per turn, **~2 ms/turn** (offset by skipping `nh_args` copies on untaken/unprinted paths).
* **Risk & Rules**: Low-medium risk. Must leave `sizeof("...")` and mutable `char buf[] = "..."` initializers untouched; if `faronames`/`farmnames` are compressed, `readobjnam` wish matching must stream-decode during `strcmpi`/`fuzzymatch`. **100% `ADR-0011` parity.**
* **Proof**: Dump all `.rodata` strings, run a 30-line Python BPE trainer, and measure exact compressed size + dictionary overhead.

### 4. ZX0-Compressed Cold Code Overlays + Splitting the 41 Functions > 6 KB for Dual 8 KB Windows
* **Attacks**: REU code (**92 banks / 1.18+ MB** `[measured]`) and bank-packing waste across all **155 banks**.
* **Mechanism**:
  1. Factor giant `switch` bodies in the **41 functions > 6 KB** (`mdamagem` 13.7 KB, `readobjnam` 12.8 KB, `domove` 12.5 KB, `seffects` 12.4 KB, `parseoptions`, `load_maze`) into per-case static helpers so every function fits under **8 KB**. That unlocks EasyFlash's separate 8 KB `ROML` (`$8000-$9FFF`) and 8 KB RAM/ROMH (`$A000-$BFFF`) windows (via `$DE02` / `$01`), letting a caller in `$8000-$9FFF` invoke a callee in `$A000-$BFFF` without evicting itself, while raising bank-packing utilization above 96%.
  2. Keep the hottest ~300 KB of code as native XIP banks on EasyFlash, and store all cold/warm code banks **ZX0-compressed inside EasyFlash ROM** (pre-filtered by splitting `JSR`/`LDA` 16-bit absolute low/high operand bytes). Decompress on demand into an `$A000-$BFFF` 8 KB RAM execution slot (or into a small LRU cache in a 512 KB REU).
* **Size estimate**: After Ideas 2 & 3 reduce raw code from `1,220 KB` to **~680–780 KB** `[estimate]`, keeping ~300 KB XIP and ZX0-compressing ~430 KB at ~48% → **~205 KB** `[estimate]` shrinks total code+strings to **~505 KB (~32 EasyFlash banks)**—**eliminating 100% of the 1.18+ MB REU code area**.
* **Speed cost**: Hot turns run *faster* (fewer caller/callee bank evictions). Cold bank unpack without REU cache takes **~160–220 ms** `[estimate]` for 8 KB on a 1 MHz 6510 (rare commands like wishing, eating, praying, options); with a 192 KB REU LRU unpack cache, warm hits drop back to **8.5 ms** REU DMA.
* **Risk & Rules**: Low technical risk; splitting ~41 functions in `upstream/` requires an ADR under `ADR-0001` (pure mechanical refactoring of `switch` cases—zero RNG/logic divergence, **100% `ADR-0011` parity**).
* **Proof**: Run `zx0` on the existing 92 REU bank binaries today and benchmark the 90-byte 6502 unpacker in VICE.

### 5. Split `const` Tables Out of REU Far Spaces into ROM & Unpad Structs (`mons[]`, `objects[]`, `rm`)
* **Attacks**: REU static far data (**~160 KB** `[measured]`) and dynamic REU heaps (`farheapm`, `farheapo`).
* **Mechanism**:
  1. `farmons` (`mons[]`, **24.5 KB** `[measured]`) is 100% read-only; `farobjs` (`objects[]`, **15.6 KB** `[measured]`) has only **6 mutable bytes per class** (`oc_name_known`, `oc_merge`, `oc_uname`, `oc_name_idx`, `oc_descr_idx`, ~455 × 6 B = **2.7 KB** `[estimate]`); most of `farmisc` (**24.5 KB** `[measured]`: `artilist[]`, skill/spell/color tables) and `faronames`/`farmnames`/`farrnames` (**13.8 KB** `[measured]`) are immutable.
  2. Split `objects[]` via `objclass.h` accessor macros (the classic PalmOS/GBA NetHack trick) into `objclass_rom[]` + 2.7 KB `objclass_ram[]`, remove power-of-2 page padding (`permonst`: 64 B → ~48 B; `objclass_rom`: 32 B → ~20 B), and place all ~65 KB of unpadded `const` tables in EasyFlash ROM.
  3. Pack active runtime structs: `struct rm` in `farlevel` (`levl[80][21]`, **20.2 KB** `[measured]` ≈ 12 B/tile → **6 B/tile** = ~11.5 KB total), `struct monst` (80 B → **~56 B**, fitting **4 per 256 B page** instead of 3: **+33% monster capacity**), and `struct obj` (48 B → **~36 B**, fitting **7 per 256 B page** instead of 5: **+40% object capacity**).
* **Size estimate**: Moves **~80–85 KB** `[estimate]` out of writable REU (shrinking to **~65 KB** in ROM after unpadding) and cuts active mutable `farlevel` + heaps by **~30–40%** `[estimate]`, pushing `w5`'s `farheapm` ceiling from 768 to 1,024 monsters.
* **Speed cost**: ~15–25 extra cycles when banking EasyFlash ROM to read `mons[]`/`objclass_rom[]` fields (~5–12 ms/turn).
* **Risk & Rules**: Medium mechanical effort (`objclass.h` macro touches ~60 call sites). Needs an ADR; **100% `ADR-0011` parity**.
* **Proof**: Grep `objects[` L-value writes across `src/` to verify the 2.7 KB mutable slice and check `sizeof` savings with `#pragma pack`.

### 6. Hybrid NetHack-Specific Bytecode VM for the Cold/Warm 90% of Functions
* **Attacks**: Cartridge & REU code (**~1,005 KB** machine instructions `[measured]`).
* **Mechanism**: Extend Oscar64's existing `-bc` bytecode backend (`tools/oscar64-upstream/`) with `far50` superinstructions tailored to NetHack (`FAR_LD_MON8/16`, `FAR_LD_OBJ_PTR`, `FAR_LEV_AT_XY`, `CALL_BANKED`, `PLINE_BPE`, `RN2_IMM`). Compile the top ~10% of functions by cycle count (~80 functions: `m_move`, `vision_recalc`, `newsym`, `sformat`, RNG, pathfinding) to native 6502, and compile the remaining **~90% (~905 KB of game rules, item effects, setup, special rooms)** to bytecode executed directly in place from EasyFlash ROM (`$8000-$BFFF`) by a **~1.5 KB** resident threaded interpreter in `$C000-$CFFF`.
* **Size estimate**: Domain-specialized 8/16-bit stack+local bytecode achieves **~3.0–3.6× density** over 6502 C with inline far paging: `905 KB` → **~260–300 KB** bytecode + `100 KB` native = **~360–400 KB total code** `[estimate]` (**~600–645 KB saved**, running XIP from EasyFlash with zero decompression stall and zero `$8000-$BFFF` RAM overlay buffer!).
* **Speed cost**: Bytecode runs ~7–10× slower than native 6502, but because ~85–90% of dynamic cycles stay in the native 10% + native-speed `FAR_LD_*` opcode handlers, net turn time rises **~1.4–1.8×** `[estimate]` (~0.65 s on C128, ~1.2–1.5 s on C64) while eliminating 17 ms REU code DMAs.
* **Risk & Rules**: High compiler engineering effort, mitigated by your 19,744-command `b1` parity gate. Breaks no C-source rules; **100% `ADR-0011` parity**.
* **Proof**: Compile 5 giant functions (`mdamagem`, `seffects`, `readobjnam`, `domove`, `parseoptions`) with upstream Oscar64 `-bc` (stubbing far pointers) to measure baseline bytecode shrinkage before adding superinstructions.

### 7. Micro-Bytecode Re-encoding of the 113 Compiled `.lev` Files
* **Attacks**: RAM disk / ROM (`113 special levels`, **213 KB** raw `[measured]`, ~55 KB after Idea 1's generic ZX0).
* **Mechanism**: Transcode compiled `.lev` binaries at build time into bit-packed map grids + compact opcode streams interpreted by a trimmed `sp_lev.c` (`load_special`), preserving exact `sp_lev.c` command order so every `rn2()` call fires identically. *(Avoid re-parsing raw `.des` text on target—subtle `lev_comp` ordering differences risk RNG drift.)*
* **Size estimate**: **~28–32 KB** `[estimate]` (~25 KB smaller than generic ZX0 in Idea 1, plus ~8 KB saved in `sp_lev.c` code). Ranked 7th because Idea 1 gets 90% of the win for 10% of the work.
* **Speed cost**: <30 ms on special-level entry.
* **Risk & Rules**: Low-medium risk; **100% `ADR-0011` parity**.

---

## 2. The Unconventional Ones

* **EasyFlash Log-Structured Flash Swap (`Am29F040B` via EAPI) — *High confidence***: EasyFlash's 1 MB consists of sixteen **64 KB flash erase sectors** writable by the 6510 via EAPI (~768 B in RAM). If static code + data shrink to ~768 KB (12 sectors), the remaining **256 KB (4 sectors)** can host an append-only wear-leveled log for compressed `savelev` records (~2.5 KB/level, ~38 ms to program on stair traversal; 0.7 s sector erase once every ~80 level transitions; 100,000-cycle endurance = thousands of full games). Gives **256 KB of non-volatile writable level/save storage with zero REU and zero floppy**. *(Note: only safe when no REU shares `$DF00-$DFFF`, or with REU isolated.)*
* **Exploiting Unused C128 Motherboard Hardware (Bank 1 64 KB DRAM + VDC VRAM + Z80A) — *Very High confidence (RAM/VDC), Medium (Z80)***:
  * `fc101` uses one 64 KB CPU view, leaving **C128 RAM Bank 1 (an entire second 64 KB of 2 MHz motherboard DRAM via MMU `$D500`)** untouched—enough to hold `farlevel` (20.2 KB) + `farglob` (32.6 KB) + hot far caches natively with no REU!
  * **VDC VRAM**: Stock flat C128 uses ~8 KB of its 16 KB VDC RAM (**~8 KB free** via `$D600/$D601`); every **C128DCR** (and upgraded C128) has **64 KB VDC VRAM**, yielding **~56 KB of free on-board level-swap RAM**.
  * **On-board Z80A**: Z80 instructions are ~25–30% denser than 6502 on 16-bit C (`BC/DE/HL/IX/IY`, `LDIR`) and switchable via `$D505`—a wild curiosity for hosting a ultra-compact 16-bit threaded VM on C128, though awkward for dual C64/C128 maintenance.
* **1541 / 1571 Drive as Asynchronous Decompression & FOV Co-Processor — *Medium-High confidence***: In a disk build, the 1541's own **1 MHz 6502 + 2 KB SRAM** can run the 90-byte ZX0 unpacker inside the drive while reading GCR sectors, streaming already-decompressed overlays/text over 2-bit fast IEC and saving ~1 KB of C64 resident buffer+code. It can even compute `vision_recalc` FOV in parallel from a **210-byte (`80×21` bit)** opacity mask while the 6510 runs monster AI, offloading ~4 KB of FOV tables/code.
* **Machine-Code Outlining (`JSR`-Threading) + Split-Stream Code Filtering + Self-Modifying Far Accessors — *High confidence***:
  * Whole-binary suffix-tree outlining over 6502 basic blocks turns repeated 8–30 byte sequences into 3-byte `JSR`s (**~15–20% code cut** `[estimate]`, zero compiler-semantics risk).
  * Separating opcodes, low address bytes, and high address bytes before ZX0 improves 6502 code compression by **~10–15%** `[estimate]`.
  * Resident far-cache helpers can self-modify `LDA $F000,X` high bytes in RAM instead of burning precious Zero Page pointer pairs and `(zp),Y` cycles.
* **Scavenging Hidden C64 RAM & Color SRAM — *High confidence (exact bytes, small scale)***:
  * `sq7h` currently leaves **`$DCCA-$DFFF` (822 B)** under I/O and **`$FF40-$FFF9` (186 B)** after the hires bitmap unused (**1,008 B** total—enough to relocate the entire 1 KB `nh_args` stack out of low RAM, relieving the near heap's scary 416-byte margin!).
  * **Unused `$D800-$DBFF` Color SRAM (`1,024 × 4 bits = 512 B`)**: Standard hires bitmap mode takes all color from `$D000-$D3E7` video matrix and **completely ignores `$D800` Color RAM**—giving 1,024 free hardware nibbles for far-page frame tags, clock bits, or `seenv` nibble arrays!
  * **VIC/SID registers**: Mostly write-only (SID `$D400-$D418`; `$D41B/$D41C` read-only noise breaks deterministic `ADR-0011` RNG). Unused sprite coord/color registers yield **<30 bytes**—a party trick, not a footprint lever.
* **PRNG-Seed Geometry Regeneration for Visited Levels — *Medium confidence***: Storing the 4-byte PRNG state at `mklev()` entry lets `getlev()` regenerate static walls/rooms in a *sandboxed* PRNG (protecting live RNG and `mvitals` counters for parity) and apply only dug-wall deltas + saved `fmon`/`fobj`. Clever, saves ~60% of `savelev`, but LZSS on `savelev` gets ~85% reduction with far less parity fragility.

---

## 3. Tiers of "How Close to Stock"

| Tier | Verdict | Parity (`ADR-0011`) | Binding Obstacle |
|---|---|---|---|
| **(a) EasyFlash 1 MB + 512 KB REU (1750)** | **Solidly doable, fast (~0.5–0.9 s/turn)** | **100% preserved** | Fitting code + `nhdat` under ~980 KB on cart simultaneously |
| **(b) EasyFlash 1 MB, no REU** | **Playable; tight squeeze** | **Early/mid yes; late-game at risk** | Active `monst` + `obj` heap vs soft-80 bitmap inside 64 KB RAM |
| **(c) Stock C64 + 1541 (170 KB/side)** | **3–4 disk sides; painful turn stalls** | **Likely lost on heavy levels** | Multi-seek IEC overlay/heap thrashing (0.5–2.5 s/turn) + disk flips |
| **(d1) Stock C128 + 1 MB Cart (0 REU)** | **Best zero-REU target (2 MHz)** | **100% preserved** | Needs flash-sector EAPI (or 1571/1581 disk) for saved levels |
| **(d2) C64 + 512 KB GeoRAM + EF/1581** | **Cheapest real-hardware C64 sweet spot** | **100% preserved** | Port bus sharing if paired with EF (trivial with 1581/SD2IEC or combo PCB) |

* **(a) EasyFlash 1 MB + 512 KB REU**: Applying Ideas 1–5 puts ~300 KB hot XIP code + ~205 KB ZX0 cold code + ~115 KB BPE strings + ~65 KB const tables + ~196 KB `nhdat` + ~16 KB boot = **~897 KB** `[estimate]` on the 1 MB cartridge. The 512 KB REU holds ~56 KB mutable globals/level + 128 KB monster/object heaps + ~125 KB compressed saved levels + **~200 KB (25 unpacked 8 KB slots) of LRU overlay cache**. *(Even an unupgraded **256 KB 1764** fits if heaps pack to 96 KB total and the overlay cache drops to 16 KB!)*
* **(b) EasyFlash 1 MB, no REU**: Needs Idea 6 (Hybrid VM, ~380 KB code XIP from ROM) + Idea 1 (`nhdat` ~196 KB, or ~121 KB without `data`) + strings/tables (~180 KB) = **~680–755 KB** in ROM, leaving **256 KB (4 flash sectors)** for EAPI compressed level saves. With code running from ROM and no far-page cache, you reclaim the **16 KB of RAM under `$8000-$BFFF`** plus ~8 KB from shrinking resident code/far runtime. **Main obstacle**: 64 KB RAM minus 11.2 KB soft-80 screen, ~5 KB resident VM/screen/stack, ~13 KB mutable globals, and ~11.5 KB packed `farlevel` leaves only **~23 KB** for live monsters + objects (~120 monsters + ~450 objects). Normal dungeons fit; Castle / Gehennom / Astral (~90 monsters carrying 500–700 items) will hit `ADR-0012`-style caps (breaking `ADR-0011` parity) unless you offer a **40×25 panning hardware-text mode** (+8.2 KB RAM = ~230 more objects) or flash-spill buried/inventory items.
* **(c) Stock C64 + 1541**: Even maximally compressed (VM bytecode ZX0'd + BPE strings + `nhdat` minus `data`), static assets total **~450–500 KB (3 disk sides)** plus **1 writable scratch/save side (170 KB)** for compressed levels and swap. Because RAM has no ROM XIP window, active state (~45 KB) + screen (3–11 KB) + loader/VM (~4 KB) leaves only **~4–12 KB for a RAM bytecode overlay cache**. **Main obstacle**: A single combat turn crossing `domove` → `mdamagem` → `seffects` → `pline` will miss the tiny overlay cache repeatedly, stalling **0.5–2.5 s per keypress** even with a 2-bit IRQ fastloader, plus manual disk flips for special levels/quest text.
* **(d) The Real Sweet Spots**:
  1. **Stock C128 + 1 MB Flash Cart (no REU)**: Uses the C128's **128 KB internal 2 MHz DRAM** (Bank 1 holds all active mutable state and heaps!) + **16–64 KB VDC VRAM** (screen takes 0 CPU RAM) + 256 KB cartridge flash sectors (or a single 800 KB 1581 disk) for saved levels. Full speed, zero REU, 100% parity.
  2. **C64 + $15 512 KB GeoRAM/NeoRAM (+ 1581/SD2IEC, or a 1 MB Flash + 128 KB SRAM cart)**: Unlike an REU (rare custom MOS 8726 DMA chip), GeoRAM is two cheap latches + 512 KB SRAM exposing a **256-byte hardware window at `$DE00-$DEFF`** switched in **8 cycles** (`STA $DFFE / STA $DFFF`)—matching `far50`'s 256-byte page architecture *directly* with zero RAM cache frames and zero copy loops!

---

## 4. What I Would Do First

1. **A Half-Day Offline Binary Attribution & Compression Audit (`audit_footprint.py`)**:
   Before changing one line of C or compiler code, parse the existing `sq7h` build outputs to (a) resolve the `1.22 MB` vs `155-bank` discrepancy by attributing every byte across all 155 banks to *instructions, far-translation sequences, `nh_args` stubs, string literals, duplicate helpers, and bank tail padding*; and (b) run **ZX0** (raw and split-byte filtered) on all 155 banks, **128-token BPE** on extracted strings, and **ZX0** on un-`xcrypt`ed `nhdat` files. In four hours with zero risk, this replaces every size estimate above with exact byte counts and proves whether Ideas 1–5 alone clear the 1 MB cartridge bar without a custom VM.
2. **A 2-Day Target Prototype: `DLB` + Un-`xcrypt`ed ZX0 `nhdat` + Peak Heap Watermark Logging across `b1` and `w5`**:
   Wire the 90-byte 6502 ZX0 stream reader into `dlb.c`/`c64sys.c` (with the `rumors` byte-offset table) and log per-turn high-water marks of live `struct monst`, live `struct obj`, and `savelev` sizes across all replays including `b1` (19,744 commands) and `w5` (Dlvl 47). This banks **~700 KB of real REU savings immediately** while giving ground-truth peak mutable RAM numbers for Tier (b) and exposing why `farheapm` filled in `w5`.

---

## 5. What Looks Wrong or Questionable in the Description

1. **The Code-Size Arithmetic Does Not Add Up (`1,220,167 B` vs `63 Cart + 92 REU Banks`)**:
   `1,220,167 bytes` is **1,191.6 KiB** (~1,178 KiB excluding ~14 KB resident code)—barely **74 banks of 16 KiB** if full. Yet the build uses **63 cartridge banks** (on a 1,024 KiB cart with only 82 KB free and ~17 KB boot/resident → **~925 KiB used on cart alone**) **plus 92 REU banks ("1.18 MB")**. Furthermore, `92 × 16 KiB = 1,472 KiB (1.44 MiB / 1.51 MB)`, not `1.18 MB`, and `1.18 MB + 160 KB far data = 1.34 MB`, not the Totals table's `1.27 MB`. Either `measure_oscar64.py` measures per-TU code *before* `far50` inline paging / whole-link duplication nearly doubled the binary to ~2.1+ MB, **or** the 155 banks average <50% occupancy (~1.25 MB of pure 16 KB bin-packing slack, meaning "82 KB free on cartridge" undercounts intra-bank tail padding by hundreds of KB!).
2. **The RAM Disk Math (`583 KB` vs `911 KB` and 4 KB Blocks)**:
   `209 + 93 + 43 + 50 + 213 = 608 KB` (not `583 KB`). More importantly, **113 special levels "each in its own 4 KB block"** consume at least `113 × 4 KB = 452 KB` of image space for 213 KB of data—meaning **~240+ KB of the 911 KB image is pure 4 KB block-padding zeros**.
3. **"A near translation about 5 cycles"**:
   On a 1 MHz 6510, `LDA (zp),Y` alone takes 5–6 cycles and `JSR` takes 6; looking up a 256-entry page table, branch-checking for a miss, pinning, and writing a ZP pointer takes **≥14–22 cycles**. "5 cycles" is almost certainly the *marginal indirect-access penalty* on an already-translated pointer (`LDY #off; LDA (zp),Y` vs `LDA abs`), not a full translation—important to verify before estimating `JSR`-thunk slowdown.
4. **`farheapm` (64 KB) Filling Up in `w5` at Dlvl 47**:
   At 80 B/monster (3 per 256 B page = **768 monsters**), a single `80×21` level cannot legitimately hold 768 live monsters during a 2,610-command wizard descent, and `savelev()` should serialize and free off-level monsters (`dealloc_monst`). Hitting 64 KB strongly suggests a **slab-allocator leak/fragmentation across level changes**, uncollected `dmonsfree` chains, or off-level monsters accidentally staying resident in `farheapm`.
5. **Minor Hardware & Edge Limits**:
   * **`farchars` (`15.9 KB` at `$C100-$FFFF`)**: `$C100-$FFFF` is `16,128 bytes` (**15.75 KiB** / 16.1 KB decimal)—you are within ~200 bytes of overflowing `$FFFF`!
   * **1764 vs 1750 REU**: A stock Commodore **1750** is 512 KB, whereas a stock **1764** is **256 KB** (unless aftermarket-upgraded).
   * **"600 KB if LZMA-compressed (an upper bound for any 6502 decompressor)"**: Phrasing aside (*lower* bound on size / upper bound on ratio), generic LZMA on a padded 2.9 MB image containing `xcrypt`-whitened text and unsplit 6502 absolute addresses actually *understates* what domain-aware transforms (`DLB` + un-`xcrypt` + BPE/bytecode + ZX0) can reach with a 90-byte 6502 unpacker.
