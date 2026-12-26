# How dense could a NetHack bytecode be? A size model (2026-12-24)

Panel experiment 3 (`docs/FOOTPRINT-PANEL.md`, "Claude's view"): before anyone builds a
bytecode and an interpreter, model how many bytes NetHack's own code would take in one, and
set that against the native code it would replace. Opus 5.6's decision rule from the panel: at
or under 0.45 of near-native size a bytecode is worth building; over 0.55 it is not, and the
small hardware tiers go with it.

Host only. Nothing in the game changed; no code was generated or run.

## Method

- **The code being measured.** `tools/measure/bytecode_ir.sh` compiles the 104 game files that
  sq7h links (`port/src` and `port/win/tty`) to LLVM IR with clang 18. `--target=msp430` gives
  16-bit `int` and pointers, as on the C64. `-Oz -fno-inline` keeps every function separate,
  since a bytecode would not inline. The C64 build's headers and its non-Oscar64 defines are
  used. The platform files (`c64*.c`, `screen80.c`, `video.c`, `rng.c`, `sys.c`) are left out:
  they stay native under any design. That gives 2,317 functions.
- **The encoding.** `tools/measure/bytecode_model.py` prices each IR instruction in a compact
  stack bytecode with 16-bit cells. Its docstring is the specification. In outline:
  - 1-byte local loads and stores for the 16 busiest slots;
  - 1-3 byte constants and 3-byte globals;
  - 2-byte field loads (`LDF off`);
  - compares fused into 2-byte branches, and a jump to the next block costs nothing;
  - 2-3 byte calls, phi moves at the end of each predecessor, and a 2-byte header.

  The far translation, bank calls and string-argument copies live in the interpreter, so they
  cost nothing in the bytecode. That is what the design is for. Values used once, later in the
  same block, stay on the stack when the stack order allows it; everything else goes to a slot.
- **The baselines.** These are the native bodies in two maps of the same sources:
  - **sq7h** as linked (far data on): 1,761,824 bytes.
  - **near2**, the same sources with the far pragmas off: 1,518,161 bytes. Its link fails,
    but the map still sizes every function (`docs/FOOTPRINT-CENSUS.md`).

  Functions are matched by name, 2,046 of them. Oscar64 inlines small helpers into their
  callers, while the bytecode counts them separately (43 KB of them), so **only whole-game
  totals are fair**. The matched-only ratio is biased low.
- **Checks.**
  - Listings: `--list FUNC` prints every instruction's cost.
  - Codex (gpt-6.3-astra) reviewed the model adversarially and hand-encoded two real functions:
    - `unplacebc`, 110 IR instructions: 203 bytes by hand, 199 in the model now;
    - `use_towel`, 104 IR instructions: 330 bytes by hand, 332 in the model now.

    Its review is in `docs/data/bytecode-model-2026-12-24/codex-review.md`. Its line numbers
    refer to the model before the fixes below.

## Result

| | Bytes | Share of near2 (the decision rule's baseline) | Share of sq7h (what would be replaced) |
|---|---|---|---|
| First model | 728,799 | 0.480 | 0.414 |
| After Codex's measured fixes | **707,095** | **0.466** | **0.401** |
| `--optimistic` (every single-use value rides the stack) | 705,050 | 0.464 | 0.400 |
| Build threshold (0.45) | 683,172 | | |
| Drop threshold (0.55) | 834,989 | | |

The fixes, all of them Codex's findings, measured in its review and now in the tool:

| Fix | Effect |
|---|---|
| Folded field accesses used the base pointer, not an invented slot | -10 KB |
| Compares other than with zero fused into the branch | -9 KB |
| Repeated switch edges carry a phi input once | -3 KB |
| Global stores cost 3 bytes, not 4 | -1.5 KB |
| Cast aliases resolved before any stack or slot decision | +2 KB |
| Phi inputs that are constant expressions parsed | +1 KB |
| Branches widened iteratively from real block lengths | +1 KB |

Per function the spread is wide. Against near2:
- the median function of 64 bytes or more is 0.40;
- the worst large ones are `lookaround` 0.83, `readobjnam` 0.82 and `m_move` 0.75, all
  slot-heavy loops;
- struct-and-call code such as `stealgold` and `unplacebc` comes out at 0.23-0.40.

## What the model still leaves out (Codex's estimates)

Costs a real implementation would add:
- a correct stack scheduler and phi elimination: +5-20 KB;
- wide values, byte semantics and opcode pressure: +5-25 KB. Clang lays bitfields out as
  `i64` and `i56`: there are 1,058 constants that don't fit 32 bits;
- telling the far spaces apart: +3-20 KB. Monster and object pointers overlap in their 16-bit
  ranges, so an access needs its space: a field descriptor byte, not a raw offset;
- the interpreter, the call directory, native adapters and frames: +15-40 KB. This is a
  separate line and needs resident RAM, which is its own feasibility test.

Savings a competent design would take that the model doesn't credit:
- reusing slots whose lives don't overlap: -25-39 KB. An experimental liveness pass cut the
  long-slot premium from 42 KB to 3 KB;
- a table of the 256 hottest globals: -15-17 KB;
- bit-test instructions: -8-16 KB. There are 6,416 single-bit mask tests;
- dedicated opcodes for `pline`, `rn2`, `You`, `Monnam`, `rnd` and `newsym`: about -6 KB.

Baseline uncertainty is about ±1 point. The IR comes from `port/` without the far defines, so
a few C paths differ (`dmonsfree`, the monster-track walk), and functions are matched by name
(35 copies of `nh_isok`, two different `Fread`s).

Codex's forecast is an engineering range, not a confidence interval:

| Design | Size | Share of near2 |
|---|---|---|
| The design as written, with its correctness costs | 720-770 KB | 0.47-0.51 |
| With competent allocation, scheduling and NetHack-specific operations | 650-715 KB | 0.43-0.47 |
| The same, with the interpreter and its machinery | 670-755 KB | 0.44-0.50 |

## Verdict

**The undecided zone, close to the build line.** The bodies come out at about 0.45-0.47 of
near-native, and the machinery adds a couple of points. Against what would really be replaced
(sq7h's code, which carries the far translation inline), the bytecode is about 0.40, and that is
the figure that sets the saving: about 1.05 MB of the 1.76 MB.

Both reviewers say the same about the next step: the small tiers shouldn't be abandoned on
this, nor committed to. The deciding experiment is **a real host-side encoder**. It would emit
actual byte streams from this IR, with:
- a finite opcode map with escapes;
- ordered operands and real stack scheduling;
- physical slot allocation;
- far-space and bitfield descriptors;
- iterative branch relaxation and a call directory;
- a verifier for stack depth, widths and branch targets on every edge.

If that stream is at or under about 683 KB against near2, the bytecode is worth building. Its
interpreter and native boundary are priced separately.

Done 2026-12-26: `docs/BYTECODE-ENCODER.md`. The real stream is 542,260 bytes, 0.357 of
near2, well under the line; the model was pessimistic by about 165 KB.

## What it would mean for the tiers (arithmetic, not a plan)

At about 0.70 MB of bytecode plus 178 KB of literals (`docs/FOOTPRINT-CENSUS.md`), all of the
game's logic and text would come to about 0.9 MB. The EasyFlash's 63 code banks hold
1,008 KB, so the code alone would fit the cartridge, with the REU left for data:
- the far spaces, 256 KB as laid out today;
- the level files, about 200 KB at w5's peak, compressed (Astra);
- the RAM disk archive, about 244 KB, unless the cartridge has room for it.

That is the shape of tier (a), EasyFlash with a 512 KB REU, and it is tight. It also leaves
out the native hot path a playable speed needs, which is panel experiment 4's question.

## Reproduce

```sh
tools/measure/bytecode_ir.sh                       # build/bytecode-ir/*.ll
python3 tools/measure/bytecode_model.py build/bytecode-ir \
    --map sq7h=build/bank-c64-sq7h/nethack.map \
    --map near2=build/bank-c64-near2/nethack.error.map
python3 tools/measure/bytecode_model.py build/bytecode-ir --list stealgold   # per instruction
```

Results: `docs/data/bytecode-model-2026-12-24/model.json`. The near2 map is
`nethack.error.map` from the desktop's far-off compile (`docs/FOOTPRINT-CENSUS.md`).
