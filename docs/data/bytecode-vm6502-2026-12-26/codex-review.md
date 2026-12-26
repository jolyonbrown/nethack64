codex
**Verdict: the slowdown is real, the headline numbers are reproducible, and the hybrid direction is sensible.** I would correct the Oscar64 comparison and fix two demonstrated runtime bugs before treating this as the baseline for optimisation.

I rebuilt and ran all three configurations independently in VICE. Every result row matched the saved JSON exactly. I also ran three additional control builds in temporary directories. No repository files changed.

## 1. Timing and fairness

**The CIA method is sound.** `vmbench.py:325–326` correctly chains B to A underflows, loads both counters, stops A before reading, and subtracts the empty measurement. SEI, screen blanking and waiting through a frame are appropriate. The measurements exceeding 65,535 cycles are credible.

**The Oscar64 calibration is mismatched.** `vmbench.py:396–408` calibrates in `__native main`, while the generated `caseN` functions execute as Oscar bytecode under `-bc`. Consequently the timer operations and call conventions differ. The identical custom interpreter costs 174–253 extra cycles per case in that build.

I changed only the generated case wrappers to `__native`, confirmed the measured functions remained `BYTE_CODE` in the map, and reran VICE.

| Column | Published | Controlled |
|---|---:|---:|
| Native | 37,514 | 37,514 |
| Ours | 636,934 | 636,934 |
| Oscar64 `-bc` | 391,122 | 387,380 |
| Oscar64 ratio | 10.4× | **10.3×** |

Adopt native wrappers throughout.

**Tiny-function ratios are misleading.** The generated `bench_null` is literally `RTS`. Oscar propagates the zero into the caller, which performs two volatile stores. The subtraction therefore removes more than call overhead. `letter('#')` takes 26 measured cycles before subtracting 20, producing the spectacular 120.7× ratio. Report unsubtracted totals alongside calibrated ones.

`vmbench.py:364–376` also includes native scalar argument loads inside timing while preparing the VM mailbox outside. Conversely, VM argument copying remains charged. Measure both end-to-end and with matched argument-count/return-type calibrations. The near-memory qualification is fair.

## 2. Correctness

`vmbench.py:380–392` is substantially good. Separate buffers, full-buffer comparisons, relative pointer offsets, string contents and separate trap reporting all matter.

There are three qualifications.

- **`dist2(0,0,200,5)` invokes signed overflow** in `port/src/hacklib.c:289–314`. The result 40,025 exceeds signed 16-bit range. Agreement on wrapped arithmetic proves little about C correctness. Use 150 instead, retaining the multiply path.
- Both `pmatch` cases succeed. `strncmpi` returns equality. Add failures, unequal strings, NULL searches, negative division operands and rounding boundaries. Use independent expected results.
- `vmtables.py:main` ignores `ok` and `err` and silently zips three datasets. Assert matching case identities, lengths, successful comparisons and zero traps before publishing. Make `run_bench` fail on mismatches.

## 3. Conclusions

- **17.0× and 78.8 cycles/instruction** reproduce arithmetically. The latter mixes calibrated cycles with unadjusted counts, including the two instructions removed by each null subtraction. Consistent subtraction gives 79.3.
- **Approximately 40 dispatch cycles** is reasonable. `next` costs 28 minimum. In this linked image, the dispatch tables start at `$B6CD/$B7CD`, so many indexed reads cross pages. Both advance branches cross a page too. Escapes cost another dispatch. Measure the dynamic distribution before claiming a precise fraction.
- **15,053 bytes** checks out. `vm6502.py:generate` counts templates, including seven 32-bit operations that jump to traps (`vm6502_rt.s:938–944`). Also, `vmbench.py:80` renumbers functions and addresses locally. The whole-game encoder actually assigns these 23 functions 1,025 bytes versus the bench's 1,010.
- **35–40 cycles is ambitious.** Eliminating all estimated dispatch already leaves about 39 cycles of body work. Reaching that target requires substantial handler improvements and/or fewer executed instructions. Eightfold is a scenario, not a forecast.
- **Hybrid is worth pursuing.** `strstri` alone consumes 31% of VM cycles. Collect exclusive execution cycles and boundary crossings alongside call counts.

## 4. Runtime defects

**Two confirmed in synthetic VICE tests**, with passing controls:

- `vm6502_rt.s:416–424`, sparse word switch. `ADC #3` followed by `ADC #1` double-counts carry and loses the page increment. A first entry at `$C1FE` failed to find the second key. Select the stride before a single addition. I found 211 sparse word switches in the game IR.
- `vm6502.py:off_y`, `_ld`, `_ldn`, `_st`, `_stn`. `LDW` at offset 255 wraps Y and reads the high byte from offset zero. Normalise offsets exceeding `256-width` into the pointer. No current offending operands found.

**Production blockers:**

- `do_call` consumes eight hardware-stack bytes per interpreted call. Fewer than 32 nested calls fit. Move continuations into checked frame storage.
- `do_call:267–280` ignores size-doubling overflow, subtraction borrow and the bottom address's low byte. Check all three. The benchmark has 2,801 frame bytes. `findtravelpath` alone needs 8,400.
- X has 240 evaluation cells and no bounds checks. Verify per-function peak including handler temporaries and check remaining capacity at calls.
- `fn_y` rejects indices above 255 against 2,432 directory entries. Implement wide lookup.

The signed comparisons' borrow propagation and overflow correction look right. The 32-bit multiply and signed divide/remainder logic also look sound on inspection. They deserve dedicated differential tests before wider use.
