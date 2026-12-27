# How small could it get? A panel of models (2026-12-22)

Jolyon asked: without changing anything yet, put the question to several models: how could
the game's footprint come down dramatically, with any trick available, and how close to a
stock C64 could it get? The brief was `docs/HOW-IT-RUNS.md`; the question and the five answers
are verbatim in `docs/data/footprint-panel-2026-12-22/`. Claude (Opus 5.5) ran the panel,
checked the contested claims and wrote this summary. Nothing here is decided.

| Model | How it answered |
|---|---|
| Fable 5.2 | read the repository and the sq7h map |
| Opus 5.6 | read the repository and the map |
| gpt-6.3-astra (Codex) | read the repository and **measured**: compressed the banks and data files, packed them into the REU's gaps, used a late w5 snapshot's RAM disk |
| Gemini 4 Neon (xhigh) | the brief only |
| Gemini 4 Carbon (high) | the brief only |

## What all five found

*Measured since (2026-12-23, `docs/FOOTPRINT-CENSUS.md`): the machinery is about 435 KB, not
0.9 MB; most of the difference is the per-file figure being too low. The RAM disk comes to
about 244 KB as an archive of 4 KB ZX0 chunks.*

1. **The linked code is about 0.9 MB bigger than NetHack's code.** The brief said 1.22 MB;
   the 155 banks hold 2,148,169 bytes (Astra summed them; Fable and Opus 5.6 got the same from
   the map; corrected in the brief). The difference is the cost of the machinery: far
   translations inline at every access (ADR-0010 counted 101,098 `(zp),y` accesses in banked
   code), 9,691 six-byte bank-call stubs (58 KB), 1,298 string-argument wrappers (about 90 KB),
   proxies, per-bank copies of literals. All five rank "find out exactly where those bytes go"
   as the first experiment, and shrinking them (translation and wrappers out of line in cold
   code, one-byte callee ids after a `JSR`, outlining repeated sequences) as one of the best
   ideas: 150-500 KB by their estimates, no rule broken, but compiler work in the fork, where
   the worst bugs have come from.
2. **The read-only RAM disk is the easiest big saving.** 583 KB of files sit in a 911 KB
   image, one 4 KB block each (the 113 special levels: 157 KB in 452 KB of blocks). One
   indexed archive (NetHack's own `dlb`, or ours) and LZ in independent 1-4 KB chunks: Astra
   measured a simple LZSS at 324 KB for the data files and 44 KB for all the special levels.
   Opus 5.6 and Carbon add that `makedefs` XOR-encrypts the rumours and quest texts
   (`xcrypt()`), which defeats LZ: store them plain, compress, encrypt again on reading. Two
   parity traps they name: `getrumor()` seeks to a random **byte** offset, and the quest pager
   seeks by stored offsets, so the archive must keep the files' logical offsets. No rule
   broken; the game reads the same bytes.
3. **Strings as compressed ids.** About 210 KB of literals (178 KB identifiable in the banks,
   Astra; exact duplicates only about 15 KB) through a word and digram dictionary to about
   half, decoded by `pline`, `You` and `sformat`. The second payoff matters as much: an id is
   valid in every bank, so most of the `nh_args` copies and string wrappers go too. Literals
   used as real pointers (compared, indexed, stored) need a materialising path.
4. **Read-only tables out of writable memory.** `mons[]` is constant in 3.4.3; `objects[]`
   has a small mutable part (`oc_name_known`, `oc_uname`, the shuffled description index); the
   name tables, `artilist[]`, roles and the like never change. About 80 KB of the 160 KB of
   far data could live in ROM, unpadded. It matters most in the tiers with little or no REU.
5. **A NetHack-specific bytecode for cold code is the big lever**, and the only one that
   reaches the small tiers. Not Oscar64's own bytecode (FITTING-TOOLBOX measured it only 11%
   smaller): a compact code whose single instructions mean "field n of the monster in local
   k", "call function number f", "print string id s", with the far translation, the bank call
   and the string marshalling inside the interpreter. Estimates: 0.35-0.45 of near-native size,
   so 400-600 KB for the whole game's logic, with a hot 5-15% kept native. Speed: 5-15 times
   slower in the converted code, 1.3-2 times per move overall by their guesses. ADR-0001 holds
   (still NetHack's C); ADR-0002 (Oscar64 as the compiler) does not if it has a new back end.
   Opus 5.6 notes a bytecode can be run by an interpreter on the PC against the whole replay
   set, which would test the code generator without VICE. Neon suggests Clang as the front end.
6. **Stock C64 with a 1541: no, not as this port.** All five: the live state does not leave
   room for code in 64 KB, so code pages from disk constantly (seconds a turn), over three to
   six disk sides. A cut-down game might, but it would not be NetHack 3.4.3 played as the host.
7. **The C128 has room the build does not use**: its RAM bank 1 (64 KB; the game does not use
   it, as far as a search of the HAL and the bank generator shows) and the VDC's spare RAM.
   Opus 5.6, Neon and Carbon all name **a stock C128 with a 1 MB cartridge and no REU** as the
   most interesting real-hardware destination, with bank 1 holding the mutable state.
8. **EasyFlash as writable storage** (Fable, Opus 5.6, Neon, Carbon): saved levels appended to
   spare 64 KB flash sectors as a log, through EAPI. It is what makes a no-REU tier conceivable.

## Where they differ

| Tier | Fable 5.2 | Opus 5.6 | gpt-6.3-astra | Neon | Carbon |
|---|---|---|---|---|---|
| EF + 2 MB REU | (on the way to 1 MB) | soon, no new compiler | **very plausible, measured** | | |
| EF + 1 MB REU | falls out of the archive and inflation work alone | | ambitious but credible | | |
| (a) EF + 512 KB REU | achievable, right target; needs the code compressed or the VM | about 60%, only with the VM | research target: about 560 KB short even with every bank compressed | fully achievable with the VM | doable without a VM |
| (b) EF, no REU | a different scale; about 25 KB of state too many | C64 15-25%; C128 about 50% | needs disk and a redesign | achievable, 40 columns | playable, tight; late game at risk |
| (c) stock + 1541 | no | no | possible, painfully slow | stunt | painful; parity likely lost |
| (d) sweet spot | EF + 512 KB REU | EF + 2 MB REU now; C128 + cartridge later | EF + 2 MB REU | stock C128 + cartridge + 1571 | stock C128 + cartridge |

The measured answer (Astra's) is the most cautious about tier (a), and the one to trust until
someone measures more: compressing all of today's banked code still leaves 1.34 MB, so 512 KB
of REU needs a denser code, not only a compressor.

## Astra's measured route to a 2 MB REU

- REU code banks are full only to 1.18 MB of their 1.47 MB: DMA only each bank's occupied
  pages and the gaps (84 of them, 371 KB) take **all 220 compressed archive chunks** (349 KB),
  with the code left where it is.
- The late w5 snapshot's 48 level files (357 KB) compress to 198 KB with a small on-machine
  LZ; 512-byte allocation instead of 4 KB.
- Total in 2 MB: code 1.19 MB, far spaces 256 KB, archive 349 KB, w5's levels 210 KB:
  2,014,464 bytes, 82 KB to spare, before directories and the save's peak.
- The codec can run from a ROMH bank tail with `$8000-$9FFF` as its RAM (`$01` = `$36`,
  `tests/spikes/loram.c` already shows the mapping).

## Claims checked, and corrections

- **The monster space is not leaking** (Neon and Carbon thought it must be: they took the
  space as 64 KB, 768 monsters). It is 127 pages (the upper half; ADR-0012), and at w5's
  command 2,611 it held 362 live blocks on Dlvl 47, a wizard-mode descent. A genuine peak.
- **GeoRAM** (Carbon: 256-byte pages at `$DE00` that match the far runtime's pages) is a good
  fit on its own, but its window `$DE00-$DEFF` is where the EasyFlash's registers are: not
  both at once without an expander.
- **The EasyFlash's 256 bytes of RAM at `$DF00`** (Neon) stay off limits while an REU is
  present (AGENTS.md).
- **40 columns** (Neon: frees about 11 KB and draws faster) breaks ADR-0004.
- **1764 vs 1750** (Carbon): a stock 1764 is 256 KB, the 1750 512 KB. The question's tier (a)
  wrote "1764/1750-class"; 512 KB means a 1750.
- The brief's other errors (code size, far space size, special levels' size, the LZMA figure
  and its wording) are corrected in `docs/HOW-IT-RUNS.md`.

## Claude's view

The panel agrees on the order of work more than on the destination, and the first steps cost
nothing in the game:

1. **A byte census of the sq7h link** (done 2026-12-23: `docs/FOOTPRINT-CENSUS.md`; host only): every banked byte attributed to function
   bodies, far translations, stubs, wrappers, literals and padding. It says how much of the
   0.9 MB can come back without a new compiler. All five ask for it first.
2. **A compression census** (done 2026-12-23 apart from the VICE timing; host only, one VICE timing): the archive with `xcrypt` undone,
   the string pool, per-bank code, Astra's packing into the REU gaps; and the decoder's cycles
   a kilobyte.
3. **A size-only bytecode model** (done 2026-12-24 for the whole game, not 40 functions: `docs/BYTECODE-MODEL.md`; about 0.47 of near-native, the undecided zone; then a real host-side encoder, 2026-12-26: `docs/BYTECODE-ENCODER.md`, 0.357 of near-native, about 0.40 with the interpreter and tables at Codex's highest estimate: under the build line) (Opus 5.6's decision rule: at or
   under 0.45 of near-native size it is worth building; over 0.55 it is not, and tiers (a)
   and (b) go with it).
4. **A working-set trace** of b1, w5 and q1: bank transitions both ways, far pages, heap and
   level-file peaks (Astra). It decides whether compressed code can stay playable.

The realistic near target is **EasyFlash + 2 MB REU** (Astra measured it as reachable with the
code where it is), then 1 MB. The no-REU destination worth aiming at is the **C128 with a
cartridge**, using its bank 1; the C64 without an REU needs both the bytecode and the flash
log, and still meets the live state's 25-40 KB. Each of these is Jolyon's to choose; each
change to the game's behaviour or rules would need its ADR first.

## Outside ideas, kept for later

- **FTLC** (rysana-os/ftlc, released 2026-12-25; looked at 2026-12-27, not installed): a fast
  C23/C++23 compiler for x86-64, arm64 and WebAssembly only, so no use as a compiler here. Its
  makers claim binaries 1.74 times smaller than GCC's at `-O3` (unconfirmed; most of that is
  likely its small runtime and less code growth than `-O3`'s, neither of which we have to
  lose). The trick worth keeping is its `--facts` report: for every function its size before
  and after optimisation, the calls it inlined, and why each call left was not inlined. An
  Oscar64 report like that would have shown at once that `pass_one`-`pass_three` live inside
  `mkmap` (docs/C64-PROFILE.md); `tools/bank/profarcs.py` now infers it from the link instead.
