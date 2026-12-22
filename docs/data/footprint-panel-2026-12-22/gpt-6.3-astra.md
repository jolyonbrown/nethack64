<!-- Panel answer, 2026-12-22: gpt-6.3-astra. Verbatim; see docs/FOOTPRINT-PANEL.md for what was checked. -->

# How small could NetHack64 get?

**I would target EasyFlash + 2 MiB REU first.** I think there's a particularly attractive way of reaching it without changing a single instruction of NetHack's game logic, without compressing executable code, and without slowing ordinary movement appreciably.

Beyond that, I would pursue two quite different projects. One is a substantially denser representation of the executable, aiming at EasyFlash + 512 KiB REU. The other is a virtual-memory implementation for a machine with no REU. The latter is considerably harder.

I examined the sq7h binaries, link map, generated runtime, file implementation, and some existing replay snapshots. I also ran compression and packing experiments entirely in memory against those files. No files were changed, and I ran no builds, compilers or emulators.

## 1. Establishing the actual budget

Here is my measured starting point, in bytes. This distinction between **payload, allocated space and working storage** matters enormously.

| Component | Measured bytes | Comment |
|---|---:|---|
| EasyFlash code overlays | 966,305 | 63 banks |
| REU code overlays | 1,181,864 | 92 banks |
| Initialised far overlays | 160,499 | Includes internal gaps |
| Actual contents of initial RAM disk | 561,747 | 128 directory entries |
| Allocated initial RAM disk | 913,408 | Including directory and FAT |
| Additional files in a deep w5 snapshot | 356,784 | Occupying 450,560 bytes |
| Far address spaces, generously reserved | 262,144 | Eight × 32 KiB, including both heaps |

The last two rows are particularly important. The distributable game and a machine capable of playing it to completion have different minimum sizes.

I found `build/parity/w5-before2582-sq7e.vsf`, which contains the RAM disk rather late in the wizard descent. It has 48 additional files, `wizard_99.0` through `.47`. That gives us a much better test case than guessing how big a saved dungeon might be.

### Some compression measurements

I tested raw DEFLATE and a deliberately simple LZSS format suitable for a small 6502 decoder. The latter uses groups of eight literal/match flags, 12-bit backwards distances and matches of 3–18 bytes. For static files the host encoder can afford a good match search.

| Input | Original | Simple LZSS | DEFLATE |
|---|---:|---:|---:|
| EasyFlash code, independently per bank | 966,305 | 609,548 | 517,463 |
| REU code, independently per bank | 1,181,864 | 726,411 | 616,020 |
| Data files, independent 4 KiB chunks | 561,747 | 323,796 | 247,996 |
| All 113 `.lev` files, individually | 156,794 | 43,680 | 32,948 |

For the w5 writable files I tried a more realistic on-machine encoder, using a 256-entry hash table holding one candidate per hash, reset every 4 KiB. The result was **197,686 bytes**, or 210,432 allocated with 512-byte allocation units per file. The encoder and decoder round-tripped the data.

These are measurements of compression formats, not measurements of 6502 implementations or their speed.

## 2. Ranked ideas

### 1. Turn the read-only RAM disk into a compressed resource archive

**Saving: approximately 560–660 KB of allocated REU space. Confidence: very high.**

This is easily my first choice.

The existing `port/sys/c64/c64sys.c` gives immutable distribution files the same 4 KiB allocation scheme as writable files. The special levels alone consume 113 blocks, or 462,848 bytes, to store 156,794 bytes of actual contents. They compress to 43,680 bytes even with the simple scheme.

Build an archive in `tools/data/reudisk.py` containing:

- A name directory, original sizes and chunk offsets.
- Independently compressed special levels.
- Independently compressed 2–4 KiB chunks of `data`, `quest.dat`, `rumors`, help files and so forth.
- A small decompressed-block cache.

Keep the existing file interface. `open`, `read`, `lseek` and `close` dispatch to either the archive or the writable filesystem. The code above them stays untouched.

Preserving the original logical file offsets is essential. `getrumor()` in `rumors.c` chooses a random **byte offset**, then reads lines. Choosing a random compressed record instead would change the distribution of rumours and potentially subsequent RNG consumption. `questpgr.c` and `pager.c` also seek using stored offsets.

**Speed:** Possibly hundreds of milliseconds per decompressed chunk, depending on decoder. Mostly paid during level creation, help, quests and other occasional operations. Sequential reads should decompress each chunk once.

**Risk and proof:** Low. Compare every extracted file byte for byte, exercise seeks and reads across boundaries, then replay. No game-rule change.

### 2. Reclaim the unused tails of REU code banks

**Saving: about 325 KB against full 16 KiB code slots. Confidence: very high.**

This is even more interesting than I expected.

The 92 REU code banks reserve 1,507,328 bytes but contain 1,181,864. Some of the late banks are tiny. Bank 159 contains 1,149 bytes.

I would initially **leave every executable at its present address**. Change `nh_map` in `tools/bank/bankgen.py` to DMA only the occupied prefix of each bank, rounded up to a page. Store compressed resources in the remainder.

I simulated this against sq7h, reserving all eight far spaces in full, including the empty heap spaces. In the first 2 MiB of REU I found:

| Available space | Bytes |
|---|---:|
| 84 gaps before the end of the last code bank | 371,200 |
| Contiguous space from `$1BDD00` onwards | 271,104 |
| **Total** | **642,304** |

Now the pleasing result. I placed the 220 compressed resource chunks from idea 1 into those 84 gaps, largest first, using best fit and rounding every allocation to a 256-byte page.

**Every chunk fitted.** They occupied 349,184 bytes and left 22,016 bytes scattered, with the entire 271,104-byte contiguous tail untouched.

This is a concrete route to a smaller machine with essentially the existing bank plan.

**Speed:** A small lookup on each bank miss, offset by shorter DMA transfers. Potentially faster overall.

**Risk and proof:** Low to moderate. Verify the complete occupied address ranges, including alignment gaps and literals. Poison the unused window bytes between calls to detect accidental dependencies. Validate every bank load against the existing image. No gameplay change.

### 3. Compress writable levels and reduce filesystem block size

**Saving: about 240 KB in the measured deep game. Confidence: high on size, moderate on implementation.**

NetHack already does some of this. `port/include/global.h` enables `RLECOMP` and `ZEROCOMP` under `INTERNAL_COMP`, and `save.c` contains both implementations. The far-level build actually requires `RLECOMP`.

The w5 result above is therefore an additional saving on already encoded game state.

I would retain NetHack's exact serialisation and add another compression layer below it. Compress independent 4 KiB chunks, with a raw fallback for incompressible chunks. Allocate writable files in 512-byte units, updating the FAT implementation and directory layout accordingly.

The resulting 2 MiB budget looks like this:

| REU use | Bytes |
|---|---:|
| Code, page-rounded | 1,192,704 |
| All far spaces reserved | 262,144 |
| Static compressed archive, page-rounded | 349,184 |
| w5 writable files, compressed and rounded | 210,432 |
| **Total** | **2,014,464** |
| **Remaining** | **82,688** |

That remainder has to cover directories, indexes, compressor workspace, temporary file growth and additional gameplay. About 60 KB of it is contiguous after the measured writable files.

There is also roughly 64 KB of unused cartridge space after boot packing, which could take some resources, indexes and codec code.

I wouldn't yet promise that every possible ascension fits. I would measure peak simultaneous allocation during `goto_level()`, `dosave0()`, restore and bones creation. In particular, `dosave0()` reads and deletes old level files while constructing the save, so its actual peak is more favourable than simply doubling the dungeon size.

**Speed:** Slower stairs, saves and restores. Ordinary turns should be unaffected. Estimate seconds for compressing some large levels on a 6510.

**Risk and proof:** Moderate. Test interrupted writes, out-of-space handling and exact round trips, including save/reload followed by replay. No gameplay change if the space limit is sufficient.

### 4. Borrow the bank window as a codec workspace

**Saving: avoids needing another 4–8 KiB resident. Confidence: high.**

The existing `tests/spikes/loram.c` establishes an extremely useful mapping. With EasyFlash enabled and `$01=$36`, RAM is accessible at `$8000-$9FFF` while ROMH remains visible at `$A000-$BFFF`.

Put a self-contained compressor/decompressor in a ROMH tail. Bank 37 alone has approximately 4.6 KB available at its upper end.

Temporarily use the lower 8 KiB for the history buffer, hash table and I/O staging. Execute the codec from ROMH without calling ordinary banked functions. Transfer results to the REU and restore the caller's mapping.

Invalidate `nh_window` whenever this overwrites a cached REU overlay. Otherwise a later call may assume it still contains executable code.

This avoids trying to find another 4 KB in the painfully constrained near heap. For C128, bank 1 offers another possible staging area.

**Speed:** One additional overlay reload in the unfavourable case, plus codec time.

**Risk and proof:** Test nested callers, register preservation, interrupts, existing string arguments and window restoration. This is a platform implementation change, entirely compatible with replay.

### 5. Compress only genuinely cold executable banks

**Saving: up to 455 KB with measured LZSS, possibly 550–600 KB with better formats. Confidence: high on capacity, medium on playability.**

Do this after the first four, since those may already achieve the 2 MiB target.

Extend `warmplan.py` beyond its binary choice of cartridge versus REU. Give it four storage classes:

1. Execute directly from cartridge.
2. Raw REU bank.
3. Compressed REU bank.
4. Extremely cold disk overlay, if required.

Measure actual ordered bank transitions, including returns. A call graph alone cannot predict whether a compressed bank gets repeatedly evicted.

Keep `moveloop`, `m_move`, `dochug`, `domove`, `newsym`, `vision_recalc`, common combat paths and their frequent callees native and immediately accessible. Candidates for compression include `parseoptions`, `readobjnam`, character selection, enlightenment, special-level loaders and exceptional endings.

I would also change cold overlay granularity. A 2 KB loader routine does not deserve a 16 KB decompression on every entry. Group by *temporal locality* and decompress only the linked extent.

A further trick is an REU cache of already decompressed banks. Cache the few cold banks currently involved in a phase such as level construction or combat with a particular monster.

**Speed:** Assuming 30–100 cycles per output byte, a full bank costs roughly 0.5–1.6 seconds to decompress at 1 MHz. That's an estimate, and an excellent reason to measure misses before committing.

**Risk and proof:** Replay with instrumented bank transitions, first modelling decompression costs offline. Require bit-identical reconstructed banks. No game logic change.

### 6. Attack generated native-code duplication

**Saving: perhaps 100–300 KB. Confidence: medium-low.**

The linked executable deserves a dedicated code-density investigation. sq7h's banked map contains 1,965,452 bytes classified as native code and 182,717 as data.

I counted 9,691 six-byte bank-call stubs, consuming 58,146 bytes. A simple byte-pattern scan suggested about 7,500 have only one ordinary JSR reference. Replacing a single-use `JSR stub` plus six-byte stub with a six-byte inline bank-call sequence could save around 22 KB before overhead. Confirm with linker relocation information first.

The bigger opportunity is **automatic outlining**. Collect repeated instruction sequences after register allocation, especially:

- Software-stack prologues and epilogues.
- Far pointer translations and field accesses.
- Long arithmetic and comparisons.
- Argument preparation for `pline`, `You`, `Your`, and similar functions.
- Repeated compiler-generated string marshalling.

Replace profitable repeated sequences with shared subroutines, initially within each bank. Permit specialised per-bank helpers, so a three-byte JSR does not incur a bank crossing.

This is preferable to manually rewriting `mdamagem` in assembler. One compiler transformation can improve hundreds of functions.

**Speed:** Additional JSR/RTS pairs, generally acceptable in cold code. Avoid hot loops.

**Risk and proof:** High given Oscar64's history. Produce a ranked report of achievable savings before changing code generation. Differential-test registers, flags, stack and memory effects, then run every replay. This keeps the C-source rule.

## 3. The more unconventional possibilities

### A NetHack-specific VM — speculative, potentially transformative

Oscar64's existing bytecode is disappointing. `docs/FITTING-TOOLBOX.md` reports 246,478 native bytes versus 219,274 bytecode bytes on comparable files, with a roughly 3 KB interpreter.

I would try something much more specialised. Compile a restricted subset of the game's C into a register or accumulator VM with instructions such as:

- Load or test a field of `monst`, `obj`, `you` or `rm`.
- Test a monster property using a species index.
- Compare a global with a small constant and branch.
- Call a numbered game function.
- Display a numbered format string.
- Roll dice or request a random number using the existing RNG implementation.

The important saving is that an instruction can describe a far translation, field offset, load and test in a few bytes. Hand-written native handlers do the expensive work.

Start with `enlightenment`, `sit.c`, `sounds.c`, `pray.c` and selected effect handlers. Keep movement, vision, inventory traversal and common combat native.

**Guess:** 35–55% reduction in suitable code, perhaps 300–600 KB across a successful hybrid. A general-purpose threaded interpreter is unlikely to achieve that.

The strongest version generates bytecode from the C automatically, preserving ADR-0001 in spirit. Hand-translating game rules into scripts breaks it and creates a permanent maintenance burden. Both demand extensive differential testing of RNG order, integer widths and side effects.

### Dictionary-compressed game text — high confidence

The bank map contains approximately 178 KB of identifiable printable NUL-terminated literals. Exact deduplication alone saves only about 15 KB by my scan.

Tokenise common words, phrases and format fragments globally. Generate an indexed message catalogue and expand directly into existing formatting buffers. Leave strings used as pointers, keys or mutable data alone.

**Guess:** 60–100 KB gross saving. Audit pointer lifetimes and every formatting convention. Test rendered messages byte for byte. This overlaps with executable compression, so don't add both savings in full.

### Make live data denser — high confidence locally, limited total payoff

There are some unusually clear targets:

- `level.locations`: 1,680 eight-byte squares, including two explicit padding bytes each. Removing padding saves 3,360 bytes.
- `gbuf`: 6,720 bytes. A glyph word plus a separate dirty bitmap needs about 3,570 bytes.
- `could_see`: 5,376 bytes. The three visibility flags fit into four bits per square for each of two grids, about 1,680 bytes.
- `nh_pd`: 6,406 bytes of dungeon-construction scratch, potentially reusable after `init_dungeons()`.

Together that's roughly 16 KB before access overhead. Removing padding requires respecting the compiler's page-boundary assumptions.

The more dramatic approach is sparse monster and object grids, compact handles, and separate rarely used monster extensions. This becomes essential for a no-REU machine. It also risks changing iteration order, allocation behaviour and pointer semantics.

### Regenerate levels from seeds — low confidence

The special-level files already compress extremely well. Replacing those with procedural generators is a poor bargain.

For visited levels, one could retain creation checkpoints and a journal of changes. Unfortunately NetHack generation depends on global game state, uniqueness, extinction, object identification, dungeon topology and RNG history. A regenerated base must reproduce all of those inputs without consuming live RNG draws.

I would investigate a safer variant: deterministic regeneration of an immutable terrain base, with a delta containing everything mutable. Monsters, inventories, traps, engravings, timers and remembered glyphs still need storage.

**Guess:** tens of KB saved across a dungeon. Significant risk. Changing actual level generation would sacrifice replay parity.

### Hardware tricks — selective enthusiasm

- **Self-modifying code:** Useful for specialised copying, bank switching and VM dispatch. Already used in `nh_bankcall`. Expect hundreds to a few thousand bytes and useful speed improvements.
- **C128 bank 1:** Absolutely exploit it for compressed buffers, cold mutable state and overlay caching. The extra 64 KB is meaningful, although cross-bank access needs efficient assembly.
- **VDC RAM:** Worth using for sequential scratch on the C128 after accounting for the display and character generator. Its indirect access makes it an awkward heap.
- **1541 CPU:** Use it for fast sector reads, prefetch and perhaps streaming decompression. Its 2 KB RAM cannot hold meaningful NetHack game state.
- **VIC/SID register storage:** Reject. Too few useful, reliably readable bytes. The project's prohibition on reading `$DF00-$DFFF` should remain absolute.
- **Writable EasyFlash:** Possible for occasional checkpoints using reserved erase sectors and a journal. Poor backing storage for frequently dirty virtual-memory pages. It also competes with executable capacity.

## 4. How close to stock?

| Configuration | Verdict | Principal obstacle |
|---|---|---|
| EasyFlash + 2 MiB REU | **Very plausible** | Writable disk high-water mark |
| EasyFlash + 1 MiB REU | **Ambitious but credible** | Executable density and decompression frequency |
| EasyFlash + 512 KiB REU | **Research target** | Total capacity and working-set speed |
| EasyFlash, no REU | **Possible with disk and major redesign** | Active writable state |
| Stock C64 + 1541 | **Theoretically possible, probably painfully slow** | Overlay traffic and writable memory |

### (a) EasyFlash + 512 KiB REU

Total expansion capacity is 1,572,864 bytes.

Even compressing **all** banked code independently with the measured LZSS scheme gives 1,335,959 bytes. Add static resources, far spaces and the compressed w5 files, and we're at roughly 2.13 MB, before boot code and metadata.

So this target needs another approximately 560 KB of savings, even in a configuration where every bank is compressed.

A disk for saved levels and infrequently accessed resources changes the equation considerably. With those externalised, a denser executable, compressed cold banks and a carefully protected native hot set might work. I'd preserve at least 200–250 KB of REU for writable state and caches initially.

A self-contained 512 KiB version is where the specialised VM becomes interesting. I wouldn't promise it.

### (b) EasyFlash without REU

Even if the entire executable fitted in flash, the present live-data architecture would not fit.

The current level alone occupies 20 KB. Add monsters, objects, mutable globals, vision, glyph buffering, the near heap, screen and stack, and the problem becomes apparent.

The path is a redesign around compact records, sparse grids, immutable tables in ROM, a much smaller resident kernel and disk-backed inactive state. The RAM beneath the cartridge becomes precious data and overlay storage.

A cartridge-only implementation with no writable backing device looks extremely unlikely to support full-length games with host behaviour.

### (c) Stock C64 with a 1541

I would treat this as a separate port, keeping the same source and replay oracle where possible.

A true disk-overlay implementation would need a permanently resident executive, small native hot routines, compact VM code, a level working set and a custom fast loader. Group disk contents around gameplay phases and duplicate common routines between disk sides.

At an optimistic 4 KB/s, even an 8 KB overlay takes two seconds before seeking and decompression. Repeated overlay exchanges during monster movement would be intolerable.

Storage would run to many disk sides. Even the extraordinarily optimistic whole-image compression result below represents six sides before writable storage and duplication.

I believe it could be made to execute NetHack. I am much less confident it could be made pleasant to play without changing the game or accepting very long pauses.

### (d) My sweet spot

**EasyFlash + 2 MiB REU, with disk for durable saves.**

It offers a credible factor-of-two reduction in required expansion memory using measured opportunities, retains native execution and should preserve the project's current philosophy.

Then attempt 1 MiB with selective executable compression. I would consider that an excellent engineering achievement.

## 5. What I'd do first

**Experiment one — build the 2 MiB image packer and codec spike.**

The offline packing calculation already works. Implement the 4 KiB LZSS decoder in a ROMH tail, test the borrowed RAM mapping, and make a read-only archive using the existing REU gaps. Measure actual decoding cycles and verify every resource.

Then compress the w5 writable files using the small on-machine encoder and compare the resulting allocation against the remaining contiguous space.

**Experiment two — record the game's ordered working set.**

Extend `tools/measure/trace/loadlog.py` and the filesystem instrumentation to record:

- Bank transitions in both directions.
- Time and misses per command.
- Far-page reads, writes and reuse distances.
- Live heap and writable-file allocation peaks.
- Temporary allocation during saves and level changes.

Use b1, w5 and representative short games. Simulate alternative overlay sizes, compressed caches and 512 KiB/1 MiB/2 MiB budgets offline. This will tell you whether executable compression can be playable before investing in a new compiler backend.

## 6. Things I would correct or question in the brief

1. **The 600 KB LZMA result appears to exclude the cartridge.** I measured 602,136 bytes for sq7h's REU alone using Python LZMA preset 6. The bootable `.crt` concatenated with its `.reu` compresses to **924,468 bytes**. That is also an optimistic archival comparison, not a practical random-access representation.

2. **The equivalent linked executable is much larger than 1,220,167 bytes.** The actual bank overlays total 2,148,169 bytes, including 182,717 bytes classified as data. The per-file compiler measurement is useful for regression tracking, but the linked far build is what a compression proposal must budget against. I'd investigate the roughly 900 KB difference as a project in its own right.

3. **The special levels total 156,794 bytes in this image**, rather than 213 KB. The latter may be the host representation before `tools/data/c64data.py` converts the structures.

4. **There is already internal compression of saved data.** The static distribution is uncompressed, but `RLECOMP` and `ZEROCOMP` are active.

5. **The far spaces are 64 KiB logical address spaces, with 32 KiB far halves.** Their generated 1,024-byte page table makes this especially clear. That distinction is important when calculating a smaller REU layout.

6. **Replay parity has an existing boundary.** ADR-0012 documents the monster-space exhaustion and subsequent divergence in w5. Any smaller implementation needs to state whether it preserves that boundary, improves it or introduces additional ones.

The result I find most encouraging is the packing experiment. There is enough unused space interleaved with the current REU executable to hold the entire compressed distribution, without relocating the code. Combined with the measured writable-file compression, that makes the 2 MiB machine a substantially more concrete prospect than the headline 2.9 MB figure suggests.
