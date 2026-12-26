# A real NetHack bytecode encoder: 0.36 of near-native (2026-12-26)

This follows `docs/BYTECODE-MODEL.md`. That size model priced each IR instruction and got
707,095 bytes, 0.466 of near2: just over the build line. It ended by naming the deciding
experiment: a real encoder with a verifier. This is that encoder. It emits actual byte streams
for the whole game, decodes them again from the bytes alone to check them, and runs them
side by side with the IR they came from.

Host only. Nothing in the game changed, and no bytecode runs on the C64 yet. The interpreter
and the native boundary are priced separately below, as the model's decision rule says.

## Result

| | Bytes | Share of near2 | Share of sq7h |
|---|---|---|---|
| Size model (2026-12-24) | 707,095 | 0.466 | 0.401 |
| **Encoder, whole stream** | **542,260** | **0.357** | **0.304** |
| Encoder, the 2,046 matched functions only | 508,032 | 0.335 | 0.288 |
| Build line (0.45 of near2) | 683,172 | | |
| Drop line (0.55 of near2) | 834,989 | | |

- 2,352 functions, 348,684 instructions, 4,830 bytes of headers.
- All 2,352 pass the verifier.
- Side-by-side test: **0 failures** in 12,397 passing runs. 2,176 of the 2,352 functions
  (92.5%) have at least one conclusive run, from 6 seeds each and 40 more for any function
  with none. The other 176 are mostly list walkers (`movemon`, `t_at`, the timer and light
  source chains) that follow random memory round a loop until the step budget stops them;
  a few read an uninitialised `bool` or shift too far in every run. Logs:
  `docs/data/bytecode-encoder-2026-12-26/difftest-shard*.log`.
- The baselines are the same as the model's: **near2** (the same sources with the far pragmas
  off, 1,518,161 bytes over 2,046 matched functions) and **sq7h** (as linked, 1,761,824).
  As in the model, only the whole-stream figure is fair: Oscar64 inlines small helpers that
  the bytecode keeps as functions (34,228 bytes of functions with no native match).

The stream is 141 KB under the build line. Codex's highest estimate of everything outside the
stream is 70 KB (below), which still leaves about 70 KB of margin.

## What the encoder does

`tools/bytecode/`, about 4,600 lines of Python. It reads the same IR as the model
(`tools/measure/bytecode_ir.sh`: clang 18, `--target=msp430 -Oz -fno-inline`, 104 game files)
and has its own parser, since llvmlite cannot read LLVM 18 IR.

- **The machine** (`isa.py`). A stack of 16-bit cells. Every value is one cell, or two for
  `long` and four for the few 64-bit bitfield words. A frame holds parameters and locals,
  with a block of frame memory for address-taken locals. Every load and store carries a
  far-space number (0 near, 1-8 the far spaces of the C64 build), so the interpreter can do
  the far translation that sq7h does inline.
- **Lowering** (`lower.py`). In order:
  - simplify;
  - narrow wide bitfield loads to the bytes actually used, and turn
    read-modify-write of constant masks into bit set/clear;
  - fold constant offsets into the memory operations;
  - turn phis into copies on the edges, hoisted onto a conditional branch when they are dead
    the other way;
  - track whether each `char` value is zero- or sign-extended, so most extensions cost
    nothing;
  - keep single-use values on the stack (WebAssembly's RegStackify, with memory and call
    conflict checks);
  - give the rest frame slots by liveness and copy-biased colouring.
- **Selection** (`select_.py`). Abstract instructions, peepholes (immediate forms,
  compare-with-zero, test-and-branch, store-then-load becomes tee) and a fallthrough layout.
- **The opcode map** (`asm.py`). Built from the whole game's instruction counts:
  - 175 single-instruction forms with operands fixed or in their smallest encoding;
  - 80 two-instruction forms (superinstructions), sweet spot measured at 80 of 255;
  - 138 general forms on an escape page;
  - branches relaxed per function, four switch-table shapes, and a 2-byte function header.

  Calls go through a directory ordered by call count, so the busiest 256 take one operand
  byte. Global addresses come from a list ordered by use; the first 256 take one byte. The
  map is built twice, the second time from the real branch displacements.
- **The verifier** (`verify.py`). It decodes each function from its bytes and the map
  alone. On every edge it checks:
  - stack depth and cell kinds;
  - every branch lands on an instruction start, never inside a two-instruction form;
  - slots and frame-memory addresses lie inside the frame;
  - call arguments and results match the directory's signature;
  - every path returns, and no byte is unreachable.
- **The side-by-side test** (`irexec.py`, `difftest.py`).
  - A reference interpreter runs the IR with LLVM's semantics. A bytecode VM runs the
    encoded bytes, decoding them through the map.
  - Each function gets random arguments and hashed initial memory, with identical stubs for
    everything it calls.
  - The two runs are compared on every call's arguments, memory at each call and at the end,
    and the return value.
  - A run where the IR itself hits undefined behaviour (reading an uninitialised `bool`, say)
    or a step budget is counted inconclusive, not passed.

## What moved from the model

The model priced instructions one by one, over a fixed encoding. The encoder schedules them
and picks its encoding from the whole game's counts. The steps I measured on their own, each
against the encoder just before it:

| Step | Effect |
|---|---|
| 80 two-instruction forms (0, 32, 48, 64, 80, 96, 128, 176 tried: 80 is best; 176 is worse than none) | -17.3 KB |
| Boolean `select` lowered to AND/OR | -4.8 KB |
| Hoisting copies only where they are dead the other way (a correctness fix) | +0.1 KB |
| Far-globals table filled in (a correctness fix) | +3.9 KB |

The rest of the gap from the model, about 147 KB, was already there before these steps: the
encoder stood at 560,321 bytes (615,887 at its first full run, before the address table,
test-and-branch, sign-extending loads and the two-pass map). I did not measure those parts
one by one, so this note does not apportion them. The model's own docstring lists what it fixed by hand (one-byte slots for
16 locals, 3-byte globals, 2-byte field loads); the encoder chooses all of these from counts.

The biggest items left in the stream are local loads (75 KB), global addresses (43 KB),
constants (37 KB), local stores (34 KB) and calls (34 KB). Switch tables take 21 KB.

## Codex's review, and what changed

Codex (gpt-6.3-astra) reviewed the encoder adversarially, read-only, with the code in front
of it. Its review is in `docs/data/bytecode-encoder-2026-12-26/codex-review.md`.
Its verdict: "build the interpreter prototype. … The density result survives my challenges.
The correctness result does not." What it found:

| Finding | Done |
|---|---|
| The far-globals table was empty: the map parser missed the bank prefix (`6a:8000`) | Fixed. +3,897 bytes, now 542,260. Codex measured 542,259 |
| A `char` phi of -1 and 1 was classed as both zero- and sign-extended; a zero-extension of it returned 65535, not 255 | Fixed. Regression test `tests/bytecode/phi_i8_const.ll` fails without the fix, passes with it |
| The verifier accepted a branch into the second half of a two-instruction form | Fixed |
| `--profile` charged two-instruction forms wrongly (the headline total was unaffected) | Fixed |
| The IR was compiled without the far build's defines and C paths | Not changed. Codex's measurement with them: +3,640 bytes, 0.360 |
| Far spaces are not checked by the side-by-side test, which has one flat memory | Open, see below |
| 65 loads see a pointer from either of two far spaces | Open, see below |
| clang's struct layouts differ from Oscar64's (`level` 16,814 vs 20,173 bytes) | Open, see below |
| The VM's stubs get each call's return extension from the IR, which a real directory would have to carry | Open, see below |

Earlier side-by-side runs had already found and fixed: global addresses losing their offset,
32-bit copies overlapping in the frame, hoisted copies clobbering a value the other branch
still read (`shuffle_all`, `parseoptions`, `eos` and others; 18 failing functions in all), and indirect-call returns ignoring
sign extension.

## Not in the stream

Codex's ranges, with my notes:

| Part | Estimate | Note |
|---|---|---|
| Call directory, 2,432 entries | 9.7-12.2 KB | Entry: bank, address, argument cells, result kind and extension |
| Address table | 0.5-19.5 KB | 512 bytes if the 9,734 global addresses are relocated at link time; up to 19.5 KB if not |
| Interpreter, dispatch, wide arithmetic, far access | 10-25 KB | Resident. The panel's estimate was 4-6 KB for a minimal core |
| Native adapters and callbacks | 4-13 KB | 80 native callees (94 with the far C paths), 790 indirect call sites |
| **Total** | **24-70 KB** | **0.373-0.403 of near2 with the stream** |

So the answer to the deciding experiment is yes: the code stream for the whole game, with
everything outside it at Codex's highest estimate, comes in about 0.40 of near-native, against
the 0.45 line.

## What it would mean for the tiers (arithmetic, not a plan)

The model's arithmetic again, with the encoder's figure: 0.54 MB of stream, up to 0.07 MB
outside it, and 178 KB of literals (`docs/FOOTPRINT-CENSUS.md`) make about 0.79 MB of game
logic and text. The model had about 0.9 MB. The EasyFlash's 63 code banks hold 1,008 KB, so
all of it would fit the cartridge with about 220 KB to spare, and the REU would hold only
data: the far spaces, the level files and the RAM disk. Whether a REU-less tier is reachable
still turns on the live state (25-40 KB) and on how fast the interpreter is, which nothing
here measures.

## What a real build still has to solve

None of these changes the stream size by much. All of them are work before a bytecode
NetHack runs.

- **One data layout.** The IR's struct layouts are clang's, not Oscar64's, and the reference
  interpreter shares them, so the two can agree on a wrong offset. A real build needs one
  layout for both the native code and the bytecode, made by one compiler or checked
  field by field.
- **Pointers into two spaces.** 65 loads read through a pointer that can come from either of
  two far spaces, such as `&level.monlist` (space 3) or `&mon->nmon` (space 7) in `mon.c`.
  Another 513 have a partly unknown provenance, and 1,657 accesses have none and are treated
  as near. The far C paths in `port/` avoid the mixed cases; the bytecode needs either those
  paths or a tagged-pointer access, and a test with separate memories per space.
- **The native boundary.** The directory must carry each call's result extension, the four
  window-port callbacks that appear only in initialisers, and resumption after a call inside a
  two-instruction form (1,401 `CALL` + branch pairs).
- **Frames.** The largest frame is `findtravelpath`'s 8,400 bytes (1,818 with the far C paths).
  Big frames go in the REU or are rewritten the way the native build already does.

## Reproduce

```sh
tools/measure/bytecode_ir.sh                      # build/bytecode-ir/*.ll
python3 tools/bytecode/encode.py build/bytecode-ir --profile --out build/bytecode-enc
python3 tools/bytecode/encode.py build/bytecode-ir --difftest 6 --retry 40 --shard 0/2   # and 1/2
python3 tools/bytecode/encode.py tests/bytecode --map /dev/null --difftest 20
python3 tools/bytecode/encode.py build/bytecode-ir --list FUNC   # abstract code; --dis FUNC: bytes
```

About two minutes and 0.5 GB for an encode. Each side-by-side shard needs about 4 GB: two at a
time on a 16 GB machine (six at once took the laptop down). The result data are in
`docs/data/bytecode-encoder-2026-12-26/`: `results.json` (totals, statistics, every
function's size), `opmap.json` (the opcode map), `compare.json` (against near2 and sq7h) and
Codex's review.

Tools: clang 18.1.3, Python 3.12.4; the sq7h map (built 2026-12-18) and the near2 map (2026-12-23).
