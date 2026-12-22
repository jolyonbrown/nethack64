<!-- Panel answer, 2026-12-22: fable-5.2. Verbatim; see docs/FOOTPRINT-PANEL.md for what was checked. -->

**Caveat on evidence:** I read the docs and the sq7h map; I could not run compressors on the images (the read-only session refused them), so every compression ratio below is an estimate.

## Headline finding

The linked game is about 2.15 MB of banked code, not 1.22 MB. In `build/bank-c64-sq7h/nethack.map`, about 137 banks are filled to roughly 15.4 KB and 18 small ones average about 3.5 KB (my estimate from reading the section table, not an exact sum). That matches "cartridge 1 MB less 82 KB, plus 1.18 MB in the REU".

The 1,220,167 figure is the per-file measure. ADR-0008 records 1.79 MB on 2026-11-20, and ADR-0010 predicted 100–200 KB for far characters alone. So roughly 0.9 MB, about 40% of all code bytes, is what the fitting machinery costs: inline far translations, 1,298 caller wrappers, 2,336 cross macros, 352 trampolines, per-bank literal copies, and possibly `-Ot`. The cheapest savings are here, and none of them touches a rule.

## 1. Top ideas, ranked by bytes per unit of effort and risk

| # | Idea | Attacks | Saving | Rule broken |
|---|---|---|---|---|
| 1 | Shrink the link inflation | cartridge, REU code | 300–500 KB (guess) | none |
| 2 | Compress read-only files, fix block slack | RAM disk | about 350–400 KB (estimate) | none |
| 3 | String literals as compressed handles | code, resident RAM | 120–200 KB (estimate) | none in spirit |
| 4 | Dense VM for cold code | all code, resident RAM | 2.15 MB to 0.6–0.8 MB (estimate) | none in letter; highest risk |
| 5 | Cold banks LZ-compressed in flash | cartridge, REU code | about 40% of what it covers (estimate) | none |
| 6 | Constant tables read from ROM, unpadded | REU data | 40–60 KB of writable memory | none |
| 7 | Per-bank outlining | code | 5–12% (guess) | none |
| 8 | Cut features | code | 50–100 KB | ADR-0001/0011 |

**1. Shrink the inflation.**
- **Far translation as a call:** `JSR xlat` to a resident routine (pointer in A/X or a fixed zero-page pair) for all but profile-hot sites. With 101,098 `(zp),y` accesses counted in ADR-0010, even 4 bytes a site is 400 KB.
- **`-Ot` off for cold banks:** a speed pass has no business in code that runs once a level.
- **Wrappers:** have the stub take the callee id inline after the `JSR`, so each caller wrapper collapses to 5 bytes.
- **Speed cost:** about 20–30 cycles per cold far access.
- **Risk:** compiler work in the fork, which is the project's main risk source; the replay set catches errors.
- **Proof:** a byte census of the existing map and listing, host only.

**2. Read-only files.**
- **What is there:** 583 KB of `data`, `quest.dat`, `rumors`, help and 113 `.lev` files, uncompressed, one 4 KB block per level.
- **Mechanism:** compress in independent 1–2 KB chunks (ZX02 or Exomizer with a shared dictionary prefix) under `dlb`, decoded into the read buffer.
- **Ratio (estimate):** text to about 40%, `.lev` files to about 30%, so 583 KB becomes about 200 KB.
- **Placement:** it is immutable, so it belongs in ROM once idea 1 frees banks; the RAM disk then holds only levels, bones and saves.
- **Speed cost:** tens of milliseconds per read.
- **Parity:** untouched, because NetHack sees the same bytes.
- **Proof:** a host script over the image, then one decoder timed in VICE.

**3. String handles.**
- **What is there:** about 210 KB of literals, some copied into several banks (`data_left` lists literals in up to ten banks).
- **Mechanism:** a literal becomes a 16-bit id into a word-dictionary and digram coded pool (Infocom style, about 55–60% of original; estimate). `pline`, `You` and `sformat` decode into a near buffer.
- **Second payoff:** an id is valid in every bank, so most of the `nh_args` copy-in and copy-out goes, along with the result wrappers.
- **Call sites:** inline-argument calls (`JSR pline_id` followed by `.word id`) shrink a few thousand sites.
- **Saving (estimate):** 90 KB of text plus 30–100 KB of glue.
- **Risk:** literals used as `char *` (indexed, compared, stored in tables) need a materialise path; `farchars` already does most of this.
- **Proof:** tokenise the literal pool on the host and count the sites that need a real pointer.

**4. A dense VM for cold code.**
- **Why not Oscar64's bytecode:** it measured 11% smaller (FITTING-TOOLBOX 15) because it is a register-level code.
- **What I mean:** a stack code built for this program, with one-byte ops for "load field n of far struct through local k", `levl[x][y].field`, and call-by-function-number.
- **Density (estimate):** historical p-code and BCPL systems reached 2–3 times the density of native 8-bit code.
- **What vanishes inside the interpreter:** far translation, bank calls, and the bank window itself, because bytecode can be fetched through a few 256-byte cache pages from the REU or flash. No function needs splitting, and the window's 16 KB of RAM comes back for interpreted code.
- **Shape:** keep the profile's hot 10–15% native.
- **Result (estimate):** code falls to 0.6–0.8 MB.
- **Speed cost:** 10–30 times slower on cold paths.
- **Rule:** still NetHack's C, so ADR-0001 holds in letter, but a second backend doubles the wrong-code surface. Compat #125–#128 show what that costs.
- **Proof:** a size-only emitter from Oscar64's intermediate code on five cold files; no interpreter is needed to learn the ratio.

**5. Compressed cold overlays.**
- **Mechanism:** decompress a bank from flash straight into the RAM window.
- **Ratio (estimate):** 6502 code packs to about 55–65% with ZX0 or Exomizer.
- **Speed cost (estimate):** 0.3–0.6 s per 16 KB at 1 MHz.
- **Where it fits:** only code entered rarely, such as `load_maze`, `mklev`, `parseoptions`, `readobjnam`, the end-of-game code and `restore`.
- **Proof:** the same compression census as idea 2, per bank, plus one timing.

**6. Constant tables.**
- **`mons[]`:** constant in 3.4.3 (genocide lives in `mvitals`); read it from ROM through the cache frames, unpadded.
- **`objects[]`:** split into a constant part and a small mutable part (`oc_name_known`, `oc_uname`, the shuffled description index).
- **Why it matters:** in the no-REU tiers, where writable bytes are the scarce resource.

**7. Outlining.** Common sequences become bank-local subroutines. I believe Oscar64 has an outliner option, but I have not checked the pin.

**8. Feature cuts.** Options parsing, wizard mode and the `data` lookup could go. Replays that avoid those features still match; it is the only idea here that gives up "plays the same".

## 2. Unconventional ideas

- **EasyFlash as writable storage** (fairly sure; EasyFlash games do it through EAPI): saved levels and bones in a few 64 KB sectors, written as a log. Erase takes about a second. This is what makes a no-REU tier conceivable.
- **RAM under the cartridge window as a far store** (fairly sure): when code runs from ROM, the 16 KB of RAM at `$8000-$BFFF` is idle. The cache-frame mechanism can page it with the cartridge off, at about 3–4 ms a page by CPU copy.
- **Colour RAM at `$D800`** (sure, but small): unused in hires bitmap mode, 1,000 nybbles, about 500 bytes.
- **C128 RAM bank 1 and the MMU** (sure of the hardware; unsure how much the build already uses): 64 KB reachable by one MMU write could hold the hottest far spaces (`farlevel`, `farglob`) at native speed. The VDC's spare 12 KB works as slow storage through its block-copy registers.
- **Regenerating levels from seeds instead of storing them** (sure it does not work): levels mutate, and re-running the generator would disturb the RNG stream the replays compare.
- **Packing `struct rm` and the level file codec** (toolbox 14, medium sure): helps writable memory, costs code at every access.
- **The 1541's RAM and CPU** (sure): 2 KB and a serial bus; useful only as a fast loader.
- **VIC and SID registers as storage** (sure): a handful of bytes, not worth the code.

## 3. Tiers

**(a) EasyFlash 1 MB and a 512 KB REU: achievable, and the right target.**
- **REU budget (estimate):** 160 KB far data, heaps, and 200–250 KB of level files.
- **Consequence:** all code and read-only data, about 2.35 MB today, must fit in 1 MB of ROM.
- **Path:** ideas 1, 2 and 3 bring it to roughly 1.4–1.6 MB (estimate); idea 5 or idea 4 closes the rest.
- **Main obstacle:** compiler work, and speed of cold-bank loads without an REU cache.

**(b) EasyFlash only: possible on paper, a different scale of project.**
- **Code:** must be about 800 KB uncompressed-in-place, which means the VM.
- **Live writable state (estimate):** about 87 KB, made up of mutable globals about 25 KB, the level 12–20, heaps about 20, near data and stack about 12, resident code about 14.
- **Available:** about 62 KB, counting the RAM under the window.
- **Main obstacle:** that 25 KB gap. Closing it means packing structs or swapping heaps to flash, and ADR-0012's "space full" would trigger much earlier, so long games diverge from the host.

**(c) Stock C64 and a 1541: no, not as a true port.**
- **Precedent:** an Infocom-style VM paging from disk is the only shape that works.
- **Size:** five or six disk sides.
- **Main obstacle:** live state exceeds free RAM, so it must swap to a drive that writes about a kilobyte a second. Moves would take many seconds. A cut-down game would fit; 3.4.3 with replay parity would not be playable.

**(d) Sweet spot: tier (a).**
- A 1750-class REU plus an EasyFlash is real, period-plausible hardware.
- "EasyFlash plus 1 MB REU" falls out on the way from ideas 1 and 2 alone, with no VM.

## 4. What I would do first

1. **Byte census of the sq7h link**, host only. Classify every byte: function bodies against the per-file measure, far-translation sequences (count and size), wrappers and macros, duplicated literals, and the `-Ot` delta. This says how much of the 0.9 MB is recoverable.
2. **Compression census**, host only, plus one VICE timing: per-bank ZX0/Exomizer on code, chunked text and `.lev` with a shared dictionary, the tokenised literal pool, and the cycles to unpack 16 KB.

If the census shows the inflation is mostly irreducible, the size-only bytecode emitter becomes the third experiment.

## 5. What I would question

- **Code size:** "the game's code alone is 1,220,167 bytes" understates what is linked by about 0.9 MB, as above.
- **"About 600 KB if LZMA-compressed" as an upper bound:** it bounds stream compression of today's representation, padding and empty RAM-disk blocks included. Re-representing the code (ideas 1, 3, 4) is not bounded by it.
- **RAM disk figures:** the parts sum to about 608 KB, not 583. 113 levels in 4 KB blocks would be 452 KB, not 213, so either the blocks are smaller or the slack is uncounted.
- **"RAM, not ROM, is the binding constraint":** true for making it run. For footprint, the binding items are code inflation and uncompressed files.
- **C64 speed is unmeasured at real speed.** Ideas 4 and 5 trade speed, so time a plain move on the C64 before choosing between them.
