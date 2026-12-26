# Codex's review of the play trace (gpt-6.3-astra, read-only, 2026-12-26)

The packet: docs/PLAY-TRACE.md as first written, the five tools, the replay.py and host-build.sh diffs. The responses are in docs/PLAY-TRACE.md, "Codex's review".


**The trace is useful evidence for pursuing a hybrid. I would not yet accept the quantitative C64 performance conclusions or the proposed multiply optimisation.**

The profile parsing and most of the optimisation machinery hold up well. The largest problems are in translating host execution into C64 costs, particularly where the port has already optimised away the operations being measured.

I reproduced the split from the eleven profiles, independently checked the greedy ranking, refitted the saved calibration cases, and ran sensitivity experiments in memory. No files were edited. I did not launch VICE or Valgrind.

## Findings, ranked by severity

### 1. High — `dist2` already has the proposed optimisation

**Evidence:** `port/src/hacklib.c:289–313`, `build/bank-c64-sq7h/src/hacklib.c:400–424`, `docs/RAM-PLAN.md:279–295`, `docs/PLAY-TRACE.md:86–88,177–180`.

The C64 implementation already uses a 128-entry square table. It falls back to multiplication only for differences outside the table's range. The host implementation still multiplies.

```sh
rg -n -A24 '^dist2\(' port/src/hacklib.c
```

Output includes:

```c
310:    if ((unsigned) dx + 127U < 255U && (unsigned) dy + 127U < 255U)
311-        return sq[dx < 0 ? -dx : dx] + sq[dy < 0 ? -dy : dy];
312-#endif
313-    return dx * dx + dy * dy;
```

The calibration takes these two fundamentally different C64 execution paths and gives them identical predictions.

| `dist2` inputs | Measured native cycles | Fitted |
|---|---:|---:|
| 3, 4, 10, 20 | 239 | 579 |
| 0, 0, 150, 5 | 1,403 | 579 |

These are the saved cases in `docs/data/play-trace-2026-12-26/calibrate.json:460–523`. The second exercises a fallback that ordinary map distances should virtually never need.

I reran the analysis in memory, substituting the measured 239 cycles per `dist2` call in each `Game.native`, then rebuilding `Merged`, `greedy` and the held-out curves.

| Result | Published model | 239-cycle sensitivity |
|---|---:|---:|
| `dist2` share across ten games | 10.64% | 5.32% |
| `dist2` share in s1 | 49.11% | 28.48% |
| s1 model native seconds | 5,497 | 3,912 |
| s1 model game share | 53.1% | 37.8% |
| s1 held-out slowdown at ~150 KB | 4.16× | 5.43× |
| Training slowdown at ~150 KB | 1.43× | 1.45× |

239 is a sensitivity experiment, not a measurement of sq7h's actual cost. Its square table is in far data (`build/bank-c64-sq7h/nethack.map:27777`).

**Recommendation:** Remove the multiply recommendation. Give `dist2` its own calibration using representative inputs and separate its near computation from its far access costs.

There is also a smaller factual error. s1 calls `dist2` 4,592,091 times in total. `can_reach_location` accounts for 4,291,887 of those calls, as confirmed by summing the edges at `build/trace/s1.cg:65821,65876,65982,66037`.

### 2. High — The instruction-class calibration is much less general than the write-up suggests

**Evidence:** `tools/measure/trace/calibrate.py:60–68,83–99`, `insclass.py:18–34`, `docs/PLAY-TRACE.md:29–46`.

The numerical fit itself is implemented correctly. I imported `calibrate.fit` under `python3 -B` and refitted the saved cases, without invoking its Valgrind-running `main()`.

```text
[6.131206, 172.398338, 277.270400, 772.973703, 0.000001]
```

But counting which calibration functions actually exercise each class gives:

| Class | Functions supplying observations |
|---|---|
| Base | 23 |
| Constant multiply | `ordin` only |
| Other multiply | `rounddiv`, `dist2` |
| Divide | `rounddiv` only |

Removing any one of `ordin`, `rounddiv` or `dist2` reduces the design matrix rank from five to four.

Worse, the constant-multiply coefficient is derived from a different operation from the one dominating play.

```sh
objdump -d --no-show-raw-insn --disassemble=ordin \
    build/host-cg-install/nethackdir/nethack
```

```text
72903: imul $0x66666667,%rcx,%rax
7292e: imul $0x51eb851f,%rcx,%rsi
72942: imul $0x64,%esi,%esi
```

`ordin` performs remainder and division by constants (`port/src/hacklib.c:225–231`). The classifier puts the reciprocal multiplies in `mulk`, contrary to the description.

I joined the objdump immediates to the ten profiles' instruction counters:

```text
0xa8          10,444,117
0xcccccccd       319,774
all mulk      11,408,215
```

Thus 91.5% of these dynamic instructions have immediate 168, the host's map-column stride. The C64 specifically replaced `levl` indexing with column pointers (`port/include/rm.h:569–586`). Disassembly of `can_reach_location` confirms the `imul $0xa8` feeding an address of `level`.

This is a systematic error correlated across hot functions. More games will not average it away.

There are two further calibration issues.

- The observed minimum ratio, 0.28789, is an underestimate by **3.47×**. The range is an in-sample residual range, with no established bound for other functions.
- The calibration uses the raw native total of 51,797 cycles, including the 20-cycle empty call. The 16.2× ratio uses the adjusted total of 51,157 (`docs/BYTECODE-VM6502.md:40–45,91–92`). This deserves an explicit, consistent convention for call overhead.

Refitting with 20 cycles subtracted per native case gave:

```text
[4.554, 180.981, 266.064, 805.445, 2.666]
```

That experiment moved n5's estimated native time from 208 to 174 seconds and q1's from 1,520 to 1,242 seconds.

**Recommendation:** Calibrate some independently selected hot game functions, especially map indexing, monster movement, vision and small predicates. Validate on functions excluded from fitting. Describe the present coefficients as workload proxies.

### 3. High — The platform share is an unexplained residual

**Evidence:** `tools/measure/trace/split.py:94–131`, `docs/PLAY-TRACE.md:140–175`.

The arithmetic is correct. The interpretation overreaches.

I recomputed the figures directly from `split-final.json` and the three jiffy files using:

```python
share = all_native / 985000 / (sum(jiffies) / 60)
projected = 1 + share * (slowdown - 1)
```

| Game | Recomputed share | All bytecode | ~100 KB | ~150 KB | ~200 KB |
|---|---:|---:|---:|---:|---:|
| n5 | 0.1880 | 3.925 | 1.208 | 1.102 | 1.025 |
| q1 | 0.1706 | 3.607 | 1.239 | 1.155 | 1.068 |
| s1 | 0.5311 | 9.384 | 3.003 | 2.676 | 2.651 |

All agree with the document after rounding.

But the residual includes:

- Actual platform costs.
- Native cost-model error.
- Differences between host and target implementations.
- Omitted runtime work, including random-number generation.
- IRQ and display overhead.
- Differences in the profiling and timing windows.

For example, `split.py:107–116` correctly excludes the expensive host RNG logger, but supplies no replacement cost for the C64 generator. `docs/RAM-PLAN.md:297–300` records 1,178 cycles per `lrand48` call. n5 has 17,178 such calls, representing roughly 20.5 seconds at that rate.

The fixed-platform projection is a legitimate **conditional scenario**. Its useful simplified form is:

\[
S_{\mathrm{C64}} =
1+\frac{C_{\mathrm{hybrid}}-C_{\mathrm{native}}}
{985000\,T_{\mathrm{measured}}}.
\]

This also explains why correcting `dist2` barely changes the s1 hybrid projection. It is already selected native, so its estimated cost cancels.

Only n5 is an ordinary game among the three clocked games. q1 and s1 are wizard games. Counting q1's recorded keys also found **1,373 of 1,506 entries beginning with `Fl`**.

**Recommendation:** Replace the four-fifths platform claim with “the near-native model accounts for 17–19% of elapsed time in n5 and q1.” Directly instrument the platform before attributing the remainder.

### 4. High — The native size estimate is sensitive to the chosen map and inlining

**Evidence:** `split.py:156–171,222–237`, `tools/measure/bytecode_model.py:555–571`, `docs/BYTECODE-MODEL.md:30–37`.

The report discloses near2 as its baseline, which is good. That baseline disables far pragmas and does not link. The clocked build is sq7h.

I loaded both maps through `native_sizes()`, reran the greedy ranking with each and compared prefixes under an identical **150,000 native-byte cap**.

| Scored game | near2 sizes | sq7h sizes |
|---|---:|---:|
| Training | 1.43× | 1.57× |
| n4 held out | 1.37× | **5.05×** |
| n5 held out | 1.54× | 1.62× |
| q1 held out | 1.92× | 2.05× |
| s1 held out | 4.16× | 4.71× |
| b1 held out | 1.46× | 1.52× |

The published 257-function set itself costs 147,045 bytes using near2 and **170,657 bytes** under sq7h's sizing convention.

There are specific matching problems too.

- Of those 257 functions, 41 have missing or zero native sizes. The fallback supplies 18,616 native bytes, 12.7% of the total.
- Bytecode static names are correctly sought as `name@file`. Native sizes are matched only by name, and the map reader adds duplicate bodies together.

```sh
rg ' : Fread, NATIVE_CODE' build/bank-c64-near2/nethack.error.map
```

The two range entries are:

```text
30:a124 - a1b9 : Fread
30:b23b - b2f5 : Fread
```

They are 149 and 186 bytes. `size_of` assigns both `Fread@dungeon` and `Fread@questpgr` **335 native bytes each**.

- `isok` is particularly problematic. The C64 redirects it to a file-local inline `nh_isok` (`port/include/hack.h:131–147`). The encoder has 35 `nh_isok@…` entries. The host profile instead promotes a single estimated 31-byte `isok` for 8.4 million calls. Its actual native body costs may already reside in its callers.

The current size estimates are useful for exploration. They do not yet establish a linkable 150 KB hybrid.

### 5. Medium — Leave-one-out is implemented correctly, but the apparent stability hides sharp cutoffs

**Evidence:** `split.py:222–237,277–283`, `docs/PLAY-TRACE.md:105–125`.

I examined the n4 held-out ranking immediately around `getpos`:

```text
Native functions    Native bytes    Slowdown
255                 144607          4.9242
256                 146224          1.3906
```

One 1,617-byte function accounts for the difference. It consumes 23.17% of n4's estimated native cost.

This explains n4's 5.30× at ~100 KB and the large change under sq7h sizing. The document should discuss this alongside s1.

Also, the optimiser budgets **additional bytes over bytecode**, whereas the tables report native body bytes. That is a sensible optimisation objective, but the distinction needs to be explicit.

The published 147,045-byte selection consumes 94,063 additional bytes. Using the encoder's whole-stream estimate:

```text
542,260 + 94,063 = 636,323 bytes
```

Adding the 24–70 KB overhead estimate from `docs/BYTECODE-ENCODER.md:135–145` gives roughly 660–706 KB, spanning the separate 683,172-byte decision threshold. Hybrid viability still needs a footprint check.

### 6. Medium — Replay verification overstates what was checked

**Evidence:** `play_trace.py:69–96`, `tools/parity/replay.py:228–245`, `build/trace/n5.log:5–23`, `build/trace/n5-c64.log:29,83`.

```sh
rg -n 'Traceback|EOF|command 666|666 commands' \
    build/trace/n5.log build/trace/n5-c64.log
```

Output includes:

```text
n5.log:5:Traceback (most recent call last):
n5.log:23:pexpect.exceptions.EOF
n5-c64.log:29:command 666 ... did not come back to a key wait
n5-c64.log:83:666 commands, 66442 jiffies (1107.4 s at 60 Hz)
```

n5 has 667 host entries. Its profile includes the ending:

```text
build/trace/n5.cg:79533:cfn=done
build/trace/n5.cg:79534:calls=1
build/trace/n5.cg:79535:... 703879
```

Its last matched ordinary entry ends at draw 17,086. The trace's `draws.txt` ends at 17,179. The C64 clock excludes the terminal command.

The current `play_trace.py` catches EOF in `drain`, but still breaks before checking `eof` or `stuck` entries and reports the full requested length as matched. Six ordinary logs have an EOF entry without an RNG state. b1 also ends in an EOF entry.

Additionally, 16,589 adjacent b1 entries have unchanged RNG state. Matching the state alone cannot establish that those individual commands completed, particularly as `scr` is populated but never compared with the recorded screen.

**Recommendation:** Distinguish submitted, verified and timed entries. Use the same prefix for both sides of the n5 comparison. Qualify the exact-replay claim.

### 7. Medium — Recursive calls are omitted from greedy gain

**Evidence:** `split.py:124–130,178–194`, `build/trace/s1.cg:65920–65922,66081–66083`.

`Game.cost()` charges a recursive bytecode call `BB_CALL`. Promoting its function removes that cost. But `gain()` skips self-edges entirely.

The merged s1 edge counts are:

```text
can_reach_location -> can_reach_location    429161
can_reach_location -> dist2                 4291887
can_reach_location -> isok                  4291887
```

The omitted marginal saving for that recursive edge is 85,832,200 cycles at the default rate.

It should contribute `n * BB_CALL` **once**, taking account of the fact that `out_e` currently adds a self-edge twice.

I implemented an independent greedy calculation in memory, maintaining marginal gains directly and scanning for the best function at every step.

```text
Published greedy reproduced: True
Correcting recursion: 15 changed training-order positions
Changed published headline training points: 0
Changed published headline held-out points: 0
```

Only one non-headline leave-one-out point changed appreciably, r1 at the 24,576-byte additional budget, by 0.0111×.

This is a real bug of limited consequence for these results.

### 8. Medium — The interpreter and call-cost sensitivity claims need qualification

**Evidence:** `docs/BYTECODE-VM6502.md:57–92,174–177`, `split.py:100–116,119–131`, `docs/PLAY-TRACE.md:127–138`.

16.2× is a valid aggregate bench ratio. The individual adjusted ratios range from 2.8× to 120.5×. Applying one multiplier to the remaining cold functions assumes their instruction mix resembles that bench.

There is also no explicit crossing charge for calls from bytecode into external native runtime functions. The game edge list includes only game-to-game calls. The host platform functions inside the executable stay native, while libc execution is omitted altogether. The write-up currently conflates these treatments.

The training-set call-cost sensitivity table reproduces. Held-out s1 is considerably more sensitive.

```sh
python3 -B tools/measure/trace/split.py \
  --train build/trace/{n4,n5,n6,n9,n12,n14,s1,q1,r1,r2}.cg \
  --loo --cross 100 --bb-call 100 --quiet
```

```text
s1.cg (chosen on the others): ... 142K 3.61 ...
```

The default is 4.16×. The fixed-platform projection changes from 2.68× to 2.38×.

The s1 `can_reach_location → isok` crossing alone contributes 0.285× to the modelled slowdown, despite the C64's inline implementation.

The statement “call costs hardly matter” holds approximately for the training average near the proposed operating point. It does not hold generally.

### 9. Low — The clock window is sound, but rollover handling is wrong

**Evidence:** `tools/parity/replay.py:60–110`, `tools/vice.py:107–140`.

Given the stated VICE checkpoint behaviour, **the timing window is correct**.

- The checkpoint command stops emulation before `t0`.
- Buffer writes happen while stopped.
- `idle_c64()` resumes execution and returns with the emulator stopped at a key wait with an empty buffer.
- The end clock is read before resuming.
- Time spent in Python checking screens and RNG state is outside the measured interval.
- Multi-chunk input does not add host-side waiting time.

The clock measures emulated elapsed time between input boundaries, including platform work, IRQs and synchronisation commands. It is not a direct CPU-cycle counter.

There is one definite bug in line 102. KERNAL's clock resets at approximately 24 hours, rather than wrapping at \(2^{24}\).

```sh
xxd -s 0x1690 -l 65 /usr/share/vice/C64/kernal-901227-03.bin
```

The ROM shows the comparison against `$4F1A01`, followed by clearing `$A0–$A2`. A command spanning rollover would incorrectly acquire about 53.7 extra hours.

The saved data is unaffected by an error of this magnitude:

| Game | Jiffies | Median | Maximum |
|---|---:|---:|---:|
| n5 | 66,442 | 36 | 3,689 |
| s1 | 621,017 | 179 | 14,884 |
| q1 | 534,630 | 342 | 11,139 |

The reported times and medians reproduce.

## What holds

### Callgrind parsing and address matching

I found no consequential parsing error in the supplied profiles.

I checked the declared `totals:` against parsed self costs and instruction counts, independently matched raw `calls=` destination addresses to the functions owning those addresses, and compared executed addresses with `objdump`.

```text
Profiles checked                         11
Total parsed Ir              19,716,334,604
Self-total mismatches                     0
Unrecognised game instruction addresses   0
Extra/missing game callee counts           0
Unresolved game callees                   0
Unique-symbol entry votes              9436
Votes for offset zero                  9436
```

In particular:

- **Self versus inclusive cost:** correct for these files (`cgparse.py:54–69`).
- **`cfi`/`cfl`:** the handling and subsequent resolution produce the correct game targets in these profiles.
- **Recursion:** merging the suffixed levels correctly preserves instruction and call counts.
- **Instruction addresses:** parsing hexadecimal is correct for the recorded format.
- **PIE offset:** every eligible vote is zero. The profiles already use executable-relative instruction addresses. The detector works here, although its explanation about live load addresses is misleading.

### Greedy heap, weighting and leave-one-out

The following command reproduces the published training curve:

```sh
python3 -B tools/measure/trace/split.py \
  --train build/trace/{n4,n5,n6,n9,n12,n14,s1,q1,r1,r2}.cg \
  --test build/trace/b1.cg --loo --quiet
```

| Native bytes | Functions | Slowdown |
|---:|---:|---:|
| 29,195 | 92 | 5.36× |
| 57,695 | 131 | 3.26× |
| 103,362 | 213 | 1.93× |
| 147,045 | 257 | 1.43× |
| 205,660 | 347 | 1.15× |
| 304,794 | 530 | 1.03× |

The independent checks also establish:

- The lazy heap selects the same complete 1,276-function order as an exhaustive marginal-gain scan under the existing scoring rule.
- Adding directed edges to both endpoints is correct. Either endpoint's promotion can change the edge cost.
- The crossing-cost signs are correct for non-recursive edges.
- `Merged` produces the arithmetic mean of the individual slowdowns. The maximum numerical discrepancy was \(1.51\times10^{-14}\).
- Every saved leave-one-out row reproduced exactly. Reusing the full size dictionary introduces no leakage because sizes are independent of observed game costs.
- BotHack is genuinely excluded from training.

One secondary CLI issue is that `--pool --loo` still trains the leave-one-out rankings with `Merged`, even when the main ranking uses pooled counts (`split.py:272,278–282`). It does not affect the published run.

## Recommended conclusion for the write-up

I would retain the split and leave-one-out tables, clearly labelled as model results, and replace the main conclusion with something like:

> Under the current host-to-C64 cost model and near-native size estimates, keeping approximately 150 KB native gives a 1.43× training slowdown. Most held-out games remain below 2×, although workload-specific hot spots can produce substantially larger slowdowns. The measured C64 replay times suggest considerable scope for a hybrid, but its platform overhead, actual linked size and end-to-end performance remain to be measured.

**The strongest result here is the concentration of execution and the usefulness of selecting a relatively small native set.** The weakest results are the attribution of four-fifths of elapsed time to the platform, the precise 10–15% C64 forecast, and the claimed opportunity to accelerate `dist2` with a square table that the port already has.
