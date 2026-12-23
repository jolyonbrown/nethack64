# Where the bytes go: the byte and compression censuses (2026-12-23)

The first two experiments `docs/FOOTPRINT-PANEL.md` recommended, run on the C64 build sq7h
(pin 131, far50). Host measurements only: nothing in the game changed. Jolyon asked for them
on 2026-12-23.

Tools: `tools/measure/byte_census.py` and `tools/measure/compress_census.py`. Data:
`docs/data/footprint-census-2026-12-23/`. The compressor is ZX0 (einar-saukas/ZX0, the
reference C compressor, optimal parse), chosen because it has small, fast 6502 decompressors;
LZMA and zlib are given for reference only.

## The short version

- **The "0.9 MB of machinery" was mostly a measuring error.** The per-file figure,
  1,220,167 bytes, is too low to use as NetHack's real size. Each file is compiled alone with
  stubs for the rest of the game, and the compiler then deletes code that depends on globals
  nothing in that small program writes. `steal()` measures 161 bytes per file, but 2,968 in the
  whole game with the far spaces off and 3,584 in sq7h.
- **What the machinery really costs: about 435 KB** of the 2,148,169 bytes in the banks.
- **The real game code** is 1,527,787 bytes of function bodies plus about 163 KB of distinct
  literals, measured from the same sources compiled whole with far data off.
- **391 KB of the 155 banks is empty**, 325 KB of it in the REU banks.
- **The RAM disk would shrink from 901 KB of blocks to about 245 KB** as an archive of ZX0
  chunks of 4 KB each, with the rumours' and quest text's encryption undone.
- **Each code bank compressed on its own** comes out at about half: 1.07 MB for all 155 banks.

## 1. The byte census

Every byte of the 155 code banks, from the map (`byte_census.py build/bank-c64-sq7h`):

| Class | Cartridge | REU | Total | Objects |
|---|---:|---:|---:|---:|
| Function bodies | 814,380 | 958,654 | 1,773,034 | 2,110 |
| Caller wrappers (`f__tN`, string arguments copied in) | 36,124 | 60,409 | 96,533 | 1,298 |
| Result wrappers (`f__xN`, string results copied out) | 8,434 | 8,305 | 16,739 | 127 |
| Shared-entry adapters (`f__invoke`) | 1,742 | 924 | 2,666 | 13 |
| Oscar64's proxies (`@proxy`) | 9,251 | 9,083 | 18,334 | 1,783 |
| Bank-call stubs (`@bankcall`, 6 bytes) | 25,248 | 32,898 | 58,146 | 9,691 |
| Literals | 68,940 | 109,421 | 178,361 | 9,733 |
| Named data | 2,186 | 2,170 | 4,356 | 138 |
| Free | 65,887 | 325,464 | 391,351 | |
| **All** | 1,032,192 | 1,507,328 | 2,539,520 | |

- **Literals:** 178,250 of the 178,361 bytes are NUL-terminated text. 15,366 bytes are copies
  of a literal that is also in another bank.
- **Far translations in the bodies:** the disassembly finds 21,035 calls of the far runtime's
  translation routines (`nh_farxzN`, `farxoN`). Each call is a `LDX #zp` and a `JSR`, plus a
  3-byte store that pins the page at about 3,600 of them: 114,862 bytes in all. The panel's
  101,098 figure (from ADR-0010) counts every `(zp),y` access, but most accesses reuse a
  translation and need no call of their own.

**The far spaces' whole cost.** The far build's sources were compiled once more on the
desktop, identical except that every `#pragma farspace`, `farsection`, `farchars` and
`fardefault` was commented out, with the same compiler (far50) and options. The link failed
for lack of room for the data, as expected, but the map places every code object
(`byte_census.py ... --compare`):

| Class | Far (sq7h) | Far off | Difference |
|---|---:|---:|---:|
| Function bodies | 1,773,034 | 1,527,787 | **+245,247** |
| Caller wrappers | 96,533 | 96,260 | +273 |
| Result wrappers | 16,739 | 15,323 | +1,416 |
| Shared-entry adapters | 2,666 | 2,403 | +263 |
| Proxies | 18,334 | 19,034 | -700 |
| Bank-call stubs | 58,146 | 58,218 | -72 |
| Literals | 178,361 | 178,361 | 0 |

So the far spaces cost 245 KB of code, 1.16 times the bodies. Of that, 115 KB is the calls
themselves. The other 130 KB is the code around them: copying a pointer into a zero-page
temporary for the call, and reloading values because a translated address cannot be kept
across the next translation. The functions that grew most: `mdamagem` +2,869, `seffects`
+2,254, `m_move` +2,206, `domove` +2,042, `dokick_at` +1,775.

**The per-file figure.** The same 1,902 functions measure 1,178,810 bytes per file and
1,399,989 compiled whole with far data off: 1.19 times as much. Two causes:
- In the game, calls between files pass their arguments on the stack.
- The per-file build deletes code that depends on globals no code in it ever writes; see
  `steal()` above.

The per-file measurement is still right for what it is for, comparing one compiler with
another file by file, but not as the game's size.

**What the machinery costs, in all:**

| What | Bytes |
|---|---:|
| Far translations and the code around them | 245,247 |
| String wrappers and adapters | 115,938 |
| Bank-call stubs | 58,146 |
| Copies of literals in more than one bank | 15,366 |
| **Machinery** | **434,697** |
| Proxies (Oscar64's own; most would exist in any build) | 18,334 |
| Free space in the banks | 391,351 |

## 2. The compression census

**The RAM disk** (`compress_census.py build/reudisk-from-fc90.img`). Each file is
compressed whole and in independent chunks: random access needs chunks, because
`getrumor()` seeks to a random byte offset and the quest pager seeks by stored offsets, so a
reader unpacks only the chunk it lands in.

| File | Size | Blocks today | ZX0, 4 KB chunks | ZX0, whole | LZMA, whole |
|---|---:|---:|---:|---:|---:|
| `data` | 209,153 | 212,992 | 119,215 | 101,741 | 80,460 |
| `quest.dat` (decrypted) | 93,378 | 94,208 | 48,239 | 37,368 | 30,448 |
| `rumors` (decrypted) | 42,816 | 45,056 | 21,017 | 17,559 | 15,248 |
| `oracles` (decrypted) | 5,938 | 8,192 | 3,388 | 3,205 | 3,000 |
| help texts and the rest (9 files) | 53,668 | 77,824 | 24,388 | 22,029 | 20,900 |
| **Files other than levels** | 404,953 | 438,272 | 216,247 | 181,902 | 150,056 |
| 113 special levels, one file each | 156,792 | 462,848 | 31,283 | 31,283 | 37,484 |
| The levels as one archive | 156,792 | | 27,900 | 23,583 | 19,344 |

- **The archive.** With the levels as one archive, the whole RAM disk comes to about
  **244 KB in 4 KB chunks, against 901 KB of blocks today**: 3.7 times smaller. Most of the
  saving on the levels is the 4 KB blocks: 157 KB of levels take 452 KB of blocks.
- **The encryption.** On the file as stored, ZX0 gives 48,574 bytes for `quest.dat` (37,368
  decrypted), 23,031 for `rumors` (17,559) and 4,146 for `oracles` (3,205). It costs 23 to 30%.
  `xcrypt()` exists only so that a player reading the data files doesn't spoil the game. It
  keeps every line's length, so the files' offsets hold when it is undone.
- **Chunk sizes.** Smaller chunks cost ratio: all the other files come to 248,717 bytes in
  1 KB chunks, 229,806 in 2 KB, 216,247 in 4 KB and 204,194 in 8 KB.

**The code banks**, each compressed on its own as a loader would unpack it
(`compress_census.py --banks build/bank-c64-sq7h`):

| | Banks | Bytes used | ZX0, bank by bank | LZMA, all at once |
|---|---:|---:|---:|---:|
| Cartridge | 63 | 966,305 | 488,540 (0.51) | 345,768 (0.36) |
| REU | 92 | 1,181,864 | 579,905 (0.49) | |
| **All** | 155 | 2,148,169 | **1,068,445** (0.50) | |

Astra's panel answer found 1.34 MB after compressing every bank, with a simpler compressor;
ZX0's optimal parse does better. The REU's LZMA figure is left out because that run also
counted the far data files. The far data files compress to 28,786 bytes (a 160 KB image,
mostly zeros at the start of a game).

## What it changes in the panel's picture

- **The machinery is 435 KB, not 0.9 MB.** The panel's estimate of 150-500 KB for shrinking
  it without a new compiler now has a ceiling: 245 KB for the far spaces, 116 KB for the
  wrappers, 58 KB for the stubs.
- **A bytecode's base is 1.53 MB, not 1.22 MB.** Opus 5.6's ratio of 0.35-0.45 of near-native
  size puts the whole game's logic at about 535-690 KB, not 430-550 KB.
- **The RAM disk is worth doing first**: about 657,000 bytes come back with no change to the game's
  logic, only to how its files are stored, and none of the parity traps is new.
- **The REU banks are a fifth empty** (325 KB of 1.47 MB). Astra's route to a 2 MB REU fills
  those gaps with the archive; at 244 KB, the archive now fits them with room left over.
