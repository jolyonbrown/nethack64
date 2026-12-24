# Adversarial review of the bytecode size model

## Findings

**The model is more pessimistic than I expected about code density, and more optimistic about implementability.** Several substantial accounting errors inflate the estimate. Correcting those makes the 0.45 target credible, although the remaining implementation costs could still put it out of reach.

I reproduced the reported totals, inspected the IR and listings, hand-encoded two functions and ran modified accounting experiments entirely in memory. No files were edited.

Throughout this review, **+** means the bytecode needs more bytes than estimated, **−** means fewer. Sizes are for the whole corpus unless otherwise stated.

| Finding | Estimated effect | Confidence |
|---|---:|---|
| Folded field accesses charge fictitious slots | −10.3 KB | Measured |
| Nonzero compare-and-branch fusion is missing | −8.8 KB | Measured |
| Repeated switch destinations multiply phi costs | −3.3 KB | Measured |
| Global stores incorrectly cost four bytes | −1.5 KB | Measured |
| Free casts break use and stack accounting | +2.0 KB | Measured sensitivity |
| Missing phi operands and alloca handling | +0.8–1.2 KB | High |
| Branch displacement calculation | +0.9–1.2 KB | Measured sensitivity |
| Reusing non-overlapping local slots | −25–39 KB | Experimental |
| Stack ordering, phi moves and edge handling | +5–20 KB | Estimate |
| Wide values, byte semantics and opcode pressure | +5–25 KB | Estimate |
| Far-space identification and addressing | +3–20 KB | Estimate |
| Common global-load encoding | −15–17 KB | Measured opportunity |
| Dedicated bit-test operations | −8–16 KB | Estimated opportunity |
| Interpreter, call directory and interoperability | +15–40 KB | Estimate, separate from bodies |

The estimates overlap. In particular, opcode specialisation, field descriptors and bit-test instructions compete for the same opcode space.

### 1. Folded GEPs lose their base pointer and invent a local — −10,326 bytes

This is the largest straightforward accounting bug I found.

In `bytecode_model.py:306–311,380–381`, a constant-offset GEP folded into a load or store is skipped. But at lines 385–406, the consumer still pushes the **GEP result**, instead of its base.

Consider `unplacebc`, `build/bytecode-ir/ball.ll:348–353`:

```llvm
%20 = load ptr, ptr getelementptr inbounds (... @youmonst ...)
%21 = getelementptr inbounds %struct.permonst, ptr %20, i16 0, i32 16
%22 = load i32, ptr %21
%23 = and i32 %22, 4096
%24 = icmp eq i32 %23, 0
br i1 %24, label %47, label %25
```

The listing charges:

```text
3 +0 slot  %20 = load ptr ...
0 +0 slot  %21 = getelementptr ...
2 +1 slot  %22 = load i32, ptr %21
4 +0 slot  %23 = and i32 ...
0 +0 slot  %24 = icmp eq ...
2 +0 slot  br ...
```

There is no definition of the slot for `%21`. The pointer `%20` is already on the stack. The field load should consume it directly.

When the base is a real local, the model often gets the immediate byte count right by accident. It still allocates a separate fictitious slot for every field access, distorting the busiest-16 calculation.

I counted 11,938 folded GEPs:

| Base | Count |
|---|---:|
| Real slot | 9,400 |
| Stack-carried value | 2,391 |
| Alloca | 147 |

Changing just this operand substitution in memory reduced the total from **728,799 to 718,473**.

### 2. The advertised compare fusion mostly isn't implemented — −8,825 bytes

Lines 312–317 mark comparisons feeding branches as folded. Lines 447–450 nevertheless charge an arithmetic opcode unless the comparison is specifically against zero.

For example, `ball.ll:326–328`:

```llvm
%7 = load i8, ptr %6
%8 = icmp eq i8 %7, 3
br i1 %8, label %55, label %9
```

The listing charges two bytes for `%8`, one for the constant and one for equality, followed by two for the branch.

Under the documented encoding, this is `PUSH3; JEQ displacement`, three bytes.

There are **8,825** such nonzero fused comparisons in the original model.

This saving assumes the interpreter actually provides the relevant branch predicates. The opcode budget matters here, as discussed below.

### 3. Switch-to-phi accounting is quadratic in repeated destinations — −3,293 bytes

`bytecode_model.py:498–518` iterates over every target of a terminator, then every incoming operand of every destination phi.

LLVM repeats phi inputs when multiple switch cases lead from the same predecessor to the same destination.

In `dbridge.ll:100–105,118`, `is_pool` has three cases going from `%5` to `%16`, with three corresponding `[1, %5]` phi entries. The model charges **nine** constant-and-store sequences. One shared assignment is sufficient.

The particularly relevant example is `lookaround`:

- `hack.ll:9263–9267` has three cases targeting `%336`.
- `hack.ll:9519–9524` has six phis each carrying repeated inputs from `%163`.

Deduplicating predecessor/destination assignments reduced:

| Function | Original | Deduplicated |
|---|---:|---:|
| `lookaround` | 1,637 | 1,541 |
| `m_move` | 6,936 | 6,792 |
| Whole corpus | 728,799 | 725,506 |

This explains part of the poor result for `lookaround`.

### 4. Several smaller accounting errors pull in opposite directions

**Global stores, −1,523 bytes.** At lines 428–439, `store i16 %value, ptr @global` costs four bytes because the parser has separated the operands into lists and the store classifier misidentifies the global as the stored value. There are 1,523 such stores. See `apply.ll:10277,10297,10356`.

**Missing phi inputs, approximately +800 bytes.** The regex at line 173 cannot parse incoming constant expressions containing commas. I found 182 missing inputs. For example, `allmain.ll:169`:

```llvm
%39 = phi ptr [
  getelementptr inbounds (%struct.dlevel_t, ptr @level, i16 0, i32 5), %37
], [ %40, %42 ]
```

The initial address of the monster list vanishes from the count.

**Free cast aliases, approximately +2 KB.** Lines 364–375 change uses after the producer has already been assigned to the stack or a slot. In `moveloop`, `allmain.ll:149–159`, `%27` is truncated to `%28`, which is used both inside and outside its defining block. At lines 220–245, the sign-extended `%74` has four uses. Neither is correctly classified when its original producer is processed.

I found 1,034 instances where a stack-resident value passed through a free cast into a value with multiple or cross-block uses. Resolving aliases before stack assignment increased my revised estimate by 1,993 bytes.

**Branches, approximately +1 KB.** Lines 524–533 calculate distances without slot bytes, use block starts instead of branch origins, and never iterate after widening branches.

I reconstructed block lengths including slot accesses and iteratively widened out-of-range relative branches.

| Accounting | Long branches |
|---|---:|
| Original model | 8,475 |
| Recalculated on original costs | 9,677 |
| Revised model | 8,349 |
| Recalculated on revised costs | 9,271 |

The aggregate error is fairly small, despite the incorrect algorithm.

### 5. The stack simulation is not sufficient to establish encodability — +5–20 KB

This is my biggest concern about interpreting `--optimistic`.

The test at lines 388–394 checks whether the **subset of operands already on the stack** appears in order. It doesn't establish that the remaining operands can be inserted in the right positions.

The parser has also discarded ordering between SSA values, constants and globals.

For example, `use_towel`, `apply.ll:10278–10282`, ends with an effective stack containing two computed strings, followed by a call equivalent to:

```c
Your(format, computed_string, selected_string);
```

The format address must precede the two computed strings in the usual stack calling convention. Pushing it immediately before the call gives the wrong order. A compiler can push it earlier here, but that requires scheduling.

Another example is `apply.ll:10302–10306`:

```llvm
%42 = load i32, ...
%43 = load i16, ...
%44 = zext i16 %43 to i32
%45 = sub i32 %42, %34
%46 = add i32 %45, %44
```

`%44` is above the operands of the subtraction. A scheduler can defer the second load, or use a spill. A simple last-in-first-out evaluation cannot consume these operands as written.

In the revised accounting I found approximately:

- 2,465 calls with constants or globals interrupting the stack operand prefix.
- 2,208 calls with non-stack SSA operands interrupting that prefix.
- 6,424 selects mixing stack values with constants or globals.

These populations overlap, and many cases can be scheduled for free.

There is a related phi problem. About 14,600 phi inputs originate in blocks with multiple successors. Some phi assignments can safely be executed unconditionally, others require edge splitting, parallel copies or temporary storage. The current model provides no interference analysis to decide which.

**The 2,697-byte `--optimistic` difference measures the particular spill heuristic. It does not bound the cost of a correct stack scheduler.**

### 6. The model substantially undervalues local-slot reuse — −25–39 KB

This is the most promising counterweight to the missing costs.

The model assigns short encodings to the 16 busiest **SSA names in the entire function**. A real allocator can reuse the same physical slot for values whose lifetimes do not overlap.

The original model charges 189,327 bytes for slot accesses, including 49,448 bytes of long-slot premiums.

I ran an experimental backwards-liveness and interference calculation on the revised model, followed by greedy slot assignment, allowing two cells for recognised i32 values and four for i64.

| Function | Original long-slot premium in revised model | After experimental reuse |
|---|---:|---:|
| `lookaround` | 211 | 4 |
| `m_move` | 1,366 | 344 |
| `readobjnam` | 2,479 | 1,015 |
| Whole corpus | 42,156 | 3,179 |

That is **38,977 bytes of potential saving**.

This is a sensitivity experiment. It does not implement complete phi coalescing, ABI constraints or address-taken local layout. I would budget 25–35 KB of the saving until a real allocation pass confirms it.

It also addresses a correctness problem. The original model has six functions exceeding 256 distinct slot names, with a maximum of 407. Its two-byte general local instruction cannot encode all of those directly.

## Independent hand encodings

I used the following conventions to resolve ambiguities in the docstring:

- One-byte arithmetic and fused compare predicates.
- The model's small-constant costs, including for wide values.
- Two-byte scaled indexing, as implemented in the model.
- One additional byte at variadic calls.
- All required local slots fit the short form in these two examples.
- I allowed simple scheduling of independent loads and constant-address pushes.

### `unplacebc` — 110 IR instructions

`build/bytecode-ir/ball.ll:317–468`

Representative hand encodings:

| Block | Operations | Bytes |
|---|---|---:|
| `%0` | Global load, 1, AND, long zero-test branch | 8 |
| `%4` | Global load, store local, load local, field load, 3, fused branch | 10 |
| `%9` | Local, call, global load, zero, equality, global load, store local, branch | 14 |
| `%15` | Local, field load, 207, fused branch and unconditional jump | 9 |
| `%19` | Global load, field load, 4096, AND, zero-test branch | 11 |
| `%35` | Two global loads, local accesses, two signed field loads, two scaled indices, indirect load and store | 22 |

Complete block counts in IR order:

```text
  0   4   9  13  15  19  25  27  31  35  47
  8  10  14   3   9  11   3   7   7  22  12

 55  60  62  66  72  74  78  82  94 102
 16   3   9  11   3   7   7  22  16   1
```

**201 bytes of instructions + 2-byte header = 203 bytes.**

The model reports **212 bytes**. Its listing allocates 22 slots and charges 33 slot bytes. The actual source needs seven ordinary saved values under this evaluation strategy.

### `use_towel` — 104 IR instructions

`build/bytecode-ir/apply.ll:10236–10382`

This exercises a switch, variadic calls, wide arithmetic, selects, global stores and ten incoming phi edges.

Representative costs:

- `%16`, lines 10264–10268: `PUSH3; CALL rn2; SWITCH`, costing `1 + 2 + 11 = 14`.
- `%18`, lines 10271–10283: 17 bytes through the global store, then 26 bytes for the message construction, phi assignment and long jump.
- `%32`, lines 10291–10308: 56 bytes, saving the earlier zero-extended value and delaying the second wide conversion until after subtraction.
- `%71`, lines 10353–10359: 21 bytes, including two saved wide inputs and a fused equality branch.

Complete block counts:

```text
  1   4   6  10  11  16  18  29  32  47
  5  14   5  11   8  14  43   7  56  21

 56  60  62  65  68  71  76  77  79  83
 23  20   5  19   7  21  18  13  16   2
```

**328 bytes of instructions + 2-byte header = 330 bytes.**

The model reports **337 bytes**. The seven-byte difference comprises three global stores, one missed comparison fusion, two avoidable spill accesses and one unnecessary long branch.

Both hand counts support the density of the proposed instruction set, subject to the assumptions about wide operations and opcode availability.

## Implementation costs and encoding realism

### 7. The IR contains much more wide arithmetic than the encoding suggests

I counted:

| Operation | i32 | i64 |
|---|---:|---:|
| Load | 9,294 | 1,433 |
| Store | 1,162 | 323 |
| AND | 3,656 | 2,154 |
| Compare | 8,820 | 1,890 |
| Phi | 330 | 350 |

The draft specifies two-cell i32 values. It never specifies i64.

There are **1,058 constants outside the representable range of a 32-bit literal** which `const_cost()` nevertheless prices at five bytes. Literal four-cell pushes would add about 4.2 KB for those alone.

However, implementing general-purpose i64 arithmetic would be a poor design choice here.

In `mb_trapped`, `monmove.ll:132–135`, setting `mtmp->mstun` becomes:

```llvm
%31 = load i64, ptr %30
%32 = or i64 %31, 2199023255552
store i64 %32, ptr %30
```

And in `dochugw`, `monmove.ll:184–188`, a monster-state test becomes an AND with `69805794224242688`.

These are primarily consequences of Clang's bitfield layout. `apply.ll:18` even describes a monster bitfield container as `i56`.

A NetHack-specific compiler should recognise these operations and lower them to byte masks, bit descriptors and tests. It must also respect Oscar64's actual structure layout if native and interpreted functions share objects.

I found **7,572** single-use constant-mask ANDs followed by comparisons with zero, including **6,416 single-bit masks**. The latter currently pay 16,196 bytes for their mask literals.

A compact bit-test instruction could plausibly recover **8–16 KB** here while avoiding much of the wide-operation problem.

### 8. Byte semantics are not uniformly free

`bytecode_model.py:302–305` treats almost all truncations and narrow zero extensions as aliases.

That works for a suitably typed load or store. It fails when an intermediate result must wrap before further computation.

Examples:

- `monmove.ll:2673–2676` contains an i8 decrement followed by an unsigned comparison.
- `monmove.ll:3462–3469` uses a 32-bit value both truncated and shifted.
- `objnam.ll:5375,6397` carries a truncated i8 into a phi in `readobjnam`.

There are 756 i16-to-i8 truncations, another 263 truncations from i32/i64, and 726 i8 additions.

The direct masking cost is probably only a few KB. The larger concern is supporting enough typed arithmetic, comparisons, loads, stores, conversions and local-access variants in the opcode space.

### 9. Far translation needs an address-space identity — +3–20 KB

The interpreter can centralise the **translation algorithm**. It still needs to know which translation to perform.

`build/bank-c64-sq7h/inc/c64conf.h:233–234` assigns monster and object pointers to spaces 7 and 8. Both spaces occupy overlapping logical address ranges. Other headers assign different spaces to `permonst`, `objclass`, `rm_s` and other structures.

A generic instruction such as:

```text
LD16 offset
```

cannot distinguish those spaces from the 16-bit pointer alone.

This is especially significant because LLVM uses opaque `ptr` operands, and optimisations can detach a memory operation from its original GEP.

There are 24,337 indirect loads and 5,189 indirect stores. One additional space byte on every one would cost nearly **30 KB**.

I would use the panel's descriptor-table approach. The folded accesses alone include:

| Structure | Folded accesses |
|---|---:|
| `obj_s` | 4,478 |
| `permonst` | 2,951 |
| `monst_s` | 2,883 |

A one-byte field descriptor can encode space, offset, width and bitfield information through a table. This looks much more attractive than a raw offset for the common structures.

### 10. Switch tables, function pointers and variadic calls

**Switches.** The IR has 1,150 switches and 5,104 explicit cases. The `3 + 4n` encoding needs a defined termination mechanism or case count. Opcode plus default displacement plus count normally needs four bytes.

Conversely, 2,220 cases are i8, so a three-byte case representation can recover more than the count overhead. Dense tables offer further savings.

There are also 11 i32 switches. For example, `wizard.ll:332–334,466–469` contains case values that cannot fit the proposed 16-bit representation.

Clang has already moved some switches into data. I found **46 `@switch.table` objects totalling 690 bytes** before alignment. See `do_wear.ll:237,4459` for a table of function pointers. These must appear in the bytecode image's data budget.

**Function pointers.** There are 790 indirect calls. `cmd.ll:309` has a 96-entry command table, and `allmain.ll:130–131` calls through `windowprocs`. A 16-bit function ID is perfectly reasonable provided native callbacks and interpreted callbacks share a defined dispatch mechanism. Native callers may need adapters.

**Variadic calls.** The model already charges an extra byte at 4,945 variadic calls. That is reasonable for an argument-cell count. It does not settle the representation of wide arguments or bridge to native `sprintf`, which occurs 576 times. `pline.ll:116–125` shows the actual `va_start` path.

**Struct copies.** There are only 43 `llvm.memcpy` operations and one `llvm.memset`, in addition to ordinary library calls. Some structs have already been scalarised. This is a modest direct code cost, though cross-space copying needs runtime support.

**`setjmp` and `longjmp`.** I found neither in the generated game IR. I would assign no speculative per-function cost for them in this configuration.

### 11. Interpreter, frames, call table and bank boundaries

These should be a separate line in the footprint calculation.

| Item | Working allowance |
|---|---:|
| Three-byte address per function definition | 7.1 KB |
| Interpreter and dispatch machinery | 4–10 KB |
| Native adapters, special operations and descriptor tables | 3–15 KB |
| Extended frame information, alignment and placement losses | 1–8 KB |

There are 1,044 allocas, including 315 buffers of 256 bytes. `files.ll:1008` allocates 1,024 bytes in `read_config_file`, and `mkmaze.ll:1744–1745` has two 421-byte buffers in `walkfrom`.

A two-byte header is plausible if it holds compact frame metadata with an escape for exceptional cases. A fixed one-byte frame size or universal one-byte frame offset is inadequate.

On bank boundaries, the largest modelled function is 9,412 bytes. Every function currently fits inside one 16 KB bank. I would exploit that and pack whole functions. Local branches then need no bank relocation at runtime. Any remaining cost is packing loss and the far call directory.

The call directory can itself carry native/interpreted identity, bank and offset. A two-byte function ID also leaves ample namespace.

The resident RAM footprint of the interpreter remains a separate feasibility test. Saving cartridge bytes does not establish that the interpreter fits alongside the existing resident code and working state.

### 12. Opcode space is a real constraint, but there is a better encoding available

The proposed encoding spends at least:

- 48 opcodes on short LDL/STL/TEE.
- 16 on small constants.
- Another substantial allocation on typed operations and short/long branch predicates.

After adding wide operations, field variants and special calls, the panel's proposed 60–100 superoperators look difficult to accommodate without escapes.

I would prioritise three opportunities.

**A hot-global table.** I counted 20,570 direct global loads. Even conservatively distinguishing globals by module and width, the 256 most frequent forms cover 17,237 loads. `@youmonst.data` alone accounts for 2,211.

Replacing three-byte loads with a two-byte `LDG8 id` could save approximately **16 KB net** after the descriptor table.

**Dedicated calls.** `pline`, `rn2`, `You`, `Monnam`, `rnd` and `newsym` account for 5,705 calls. Giving these six dedicated opcodes could save another **5.7 KB**, subject to the calling convention.

**Bit tests and field descriptors.** These offer the largest combined benefit for far-address identification, bitfield representation and wide-operation elimination.

These are better candidates for initial specialisation than choosing arbitrary frequent instruction pairs.

## Is the native baseline fair?

**Use near2 for the decision rule. Use sq7h when estimating actual storage savings.**

The distinction matters because the bytecode absorbs much of the far-translation overhead. Comparing it against far-enabled native bodies gives it credit for removing that overhead, which is a genuine benefit to the cartridge but obscures the instruction-density comparison.

I independently obtained:

| Baseline | Native bytes | Original bytecode ratio |
|---|---:|---:|
| Matched sq7h bodies | 1,761,824 | 0.414 |
| Matched near2 bodies | 1,518,161 | 0.480 |
| All near2 banked bodies from census | 1,527,787 | 0.477 |
| All near2 banked bodies plus banked proxies | 1,546,821 | 0.471 |

I would retain **1,518,161** as a conservative working denominator for this experiment.

There are four qualifications.

1. **The script counts names, not functions.** There are 2,352 IR definitions under 2,317 names: 35 copies of `nh_isok` and two distinct `Fread` functions. The latter have different signatures in `dungeon.ll:994` and `questpgr.ll:163`. Both have separate native bodies in `nethack.error.map:13377,13440`. Totals mostly survive the name aggregation, although call ranking and individual comparisons can be misleading.

2. **Renaming is handled reasonably well.** The `__bN` suffix stripping recovers 267 near2 objects totalling 172,924 bytes. The matched near2 figure includes 2,868 resident bytes, while 12,494 banked body bytes fall outside the matched names. Much of the latter is platform and runtime code.

3. **Inlining makes matched-pair comparisons unsafe.** The unmatched IR functions account for 43,958 bytes. They include substantial functions such as `find_defensive`, `get_compopt_value` and `dochugw`. Using matched bytecode alone would give 0.451 and would be misleading. Your whole-corpus approach is preferable.

4. **The source configurations differ more than the IR script suggests.** `bytecode_ir.sh:28–31` omits the far defines in `build/bank-c64-sq7h/compile.args:134–139` and uses the original `port/` source. This changes actual C paths. For example, `port/src/mon.c:1229–1265` has different implementations of `dmonsfree`; `mon.ll:2125–2148` contains the near implementation. `port/src/monmove.c:914–922` similarly changes the monster-track walk.

That last discrepancy requires a source-configuration audit before treating the ratios as precise. I would allow roughly ±1 percentage point for the baseline, configuration and attribution uncertainties combined.

Oscar64's proxies are legitimate native implementation costs. The census identifies 19,034 banked proxy bytes in near2, including some associated with wrappers and runtime code. Including appropriate game proxies moves the ratio down slightly. It does not change the verdict by itself.

## Error bars and verdict

### What the accounting experiments establish

I combined the folded-GEP, compare fusion, store classification, phi parsing, duplicate-edge and cast-alias corrections in memory.

| Stage | Bytecode bytes | Ratio to matched near2 |
|---|---:|---:|
| Original | 728,799 | 0.480 |
| Original `--optimistic` | 726,102 | 0.478 |
| Revised accounting | 707,500 | 0.466 |
| Revised with branch relaxation | 708,422 | 0.467 |
| With experimental slot reuse | approximately 669,445 | 0.441 |

The last row is an opportunity measurement. It is not a verified executable encoding.

At this denominator, the panel's thresholds are:

| Decision | Byte budget |
|---|---:|
| Build at 0.45 | 683,172 |
| Drop above 0.55 | 834,989 |

The corrected model needs another **25 KB of net savings** to reach the build threshold. The experimental slot allocation alone offers nearly 39 KB, leaving about 14 KB for unmodelled costs before additional instruction-set improvements.

### My forecast

These are engineering judgement ranges, not statistical confidence intervals.

| Design | Whole-game size | Near-native ratio |
|---|---:|---:|
| Literal implementation of the current design, with correctness costs | 720–770 KB | 0.47–0.51 |
| Competent allocation, scheduling and NetHack-specific operations | 650–715 KB | 0.43–0.47 |
| Same, including interpreter and associated machinery | 670–755 KB | 0.44–0.50 |

My central estimate for a reasonably optimised implementation is **about 0.45 for bodies, 0.47 including implementation machinery**.

That excludes common game data and literals, which need their own comparison, and assumes complete conversion for the purpose of measuring density. A shipping hybrid retaining 5–15% native code will occupy more space. The exact increase depends on which functions stay native.

## Recommendation

**Proceed to a real host-side encoder. Do not commit to the 6502 interpreter yet.**

The present result falls in the panel's undecided region. The evidence for reaching 0.45 is sufficiently strong to justify another experiment, particularly because the model misses substantial savings available from ordinary compiler techniques.

I would make the next experiment produce actual byte streams with:

1. A finite opcode allocation, including escapes.
2. Correct ordered operands, stack scheduling and phi elimination.
3. Physical local-slot allocation.
4. Explicit far-space and bitfield descriptors.
5. Iterative branch relaxation and a real call directory.
6. A verifier checking stack depth, operand widths and branch targets on every control-flow edge.

Report the encoded corpus with and without specialised instructions, then separately price the interpreter and native boundary.

**I would not abandon the small hardware tiers on the strength of 0.48.** The model contains enough measurable pessimism to make that premature. Equally, 0.41 against sq7h is insufficient evidence that those tiers are reachable.

The next decisive measurement is whether the corrected, verifiably decodable stream fits in **683 KB against near2**. That would answer the panel's question much more convincingly than further refinement of an additive size model.
