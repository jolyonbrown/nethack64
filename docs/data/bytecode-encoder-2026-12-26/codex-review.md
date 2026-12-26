# Codex (gpt-6.3-astra) adversarial review of the bytecode encoder, 2026-12-26

Read-only review of tools/bytecode/ as it stood at 538,363 bytes, before the far-globals fix. Line numbers refer to the encoder before the fixes listed in docs/BYTECODE-ENCODER.md. Reproduced verbatim.

**Verdict — build the interpreter prototype.** I reproduced **538,363 bytes, 2,352 functions, zero verification failures** from uncached IR. The density result survives my challenges. The correctness result does not.

### 1. Size risks, ranked

| Finding | Additional bytes | Ratio |
|---|---:|---:|
| Reported stream | — | 0.355 |
| Correct the far-global map parser | +3,896 measured | 0.357 |
| Also compile the far-enabled C paths | +3,640 measured | 0.360 |
| Remove all 80 superinstructions independently | +17,527 measured | 0.366 |
| Interpreter and associated machinery | +24–70 KB estimated | 0.375–0.406¹ |

¹ Against the far-enabled experiment. The superinstruction experiment is independent.

**The far-global table is completely empty.** `encode.py:26` expects an address where the map has a bank prefix, e.g. `6a:8000` (`build/bank-c64-sq7h/nethack.map:22940`). I found zero entries instead of 347. Correcting this in memory changed 2,405 memory operations from near to far and produced **542,259 bytes**, all verified.

**The source configurations differ materially.** `bytecode_ir.sh:28–31` omits the far defines and Oscar-specific paths. I recompiled all 111 modules in memory with those enabled, included `nhnear.h`'s additional space declarations and corrected the map parser. Result: **545,899 bytes, 2,376 functions, 94 native callees, zero verification failures**. This required suppressing Oscar-specific layout assertions, so it is a size sensitivity experiment only.

**The denominator holds up.** I independently recovered 2,046 matched names and 1,518,161 bytes using `bytecode_model.py:555–572`. The encoder includes 33,907 bytes of unmatched functions, appropriately retaining the potential inlining costs. All 2,352 IR definitions survived. The far-enabled experiment actually matches another 2,325 native bytes.

### 2. Correctness holes

**Critical — far provenance remains unsound even after fixing the map.** `lower.py:995–1005` discards unknown phi/select inputs before deciding whether the remaining spaces agree. In `mon.ll:2130–2147`, `%5` alternates between `&level.monlist` (space 3) and `&monster->nmon` (space 7). One static space cannot implement that load. The actual far C path deliberately avoids this (`port/src/mon.c:1229–1245`). There are also 1,656 accesses classified unknown in today's run.

**Critical — the shared data ABI is incompatible.** Measured sizes:

| Object | Clang IR | Oscar64 map |
|---|---:|---:|
| `level` | 16,814 | 20,173 |
| `u` | 1,386 | 1,381 |
| `youmonst` | 78 | 80 |
| `flags` | 130 | 127 |

The reference interpreter shares the encoder's layout calculations (`irexec.py:248–264`). Both can agree on the wrong address. Even enabling the far configuration gives Clang a 10-byte `spell_s` where `port/include/spell.h:19` requires eight. Data must be regenerated for the VM ABI or explicitly reconciled.

**High — calls get information unavailable to the real VM.** `difftest.py:146–147` supplies the reference execution's return conventions directly to `irexec.py:629–637`. The directory records only cell counts and result kinds. I found no direct defined-callee signature mismatches, but native and indirect calls remain untested. Four native callbacks in `wintty.ll:34` are absent from the directory altogether because they occur only in global initialisers. There are 790 `CALLI` sites.

**Confirmed i8 miscompilation.** `lower.py:566–574,620–631` can classify a phi of `-1` and `1` as both sign- and zero-extended. `select_.py:419–423` then emits the negative constant sign-extended. I constructed a tiny phi followed by `zext`: verification passed, IR returned **255**, VM returned **65535**. `dokick.ll:5791–5797` works by accident because `down_gate` wants a signed return. I found 18 phi/select candidates with this overstrong classification, without establishing a current game failure.

**Confirmed verifier hole.** `asm.py:696–697` gives the second half of a superinstruction a negative synthetic address. `verify.py:39,54–58` accepts that address as a branch target. I demonstrated acceptance of a branch to `-3`. Filter the target dictionary to nonnegative offsets.

### 3. Outside the stream

| Component | Budget |
|---|---:|
| 2,432 directory entries × 4–5 bytes | 9.7–12.2 KB |
| Address table | 0.5–19.5 KB |
| Interpreter, dispatch, wide arithmetic, far access | 10–25 KB |
| Native adapters, callbacks and marshalling | 4–13 KB |
| **Total** | **24–70 KB** |

The address range matters. There are **9,734 distinct addresses**. The advertised 512-byte table works if `a16` operands are relocated at link time. Today's VM instead resolves every address through `addrlist` (`asm.py:187–219`, `irexec.py:383–385`).

Strings are the biggest remaining architectural uncertainty. I counted 10,156 literal-address pushes, representing about 146 KB of distinct directly referenced strings. Their storage is common data, excluded fairly from the ratio. Their **pointer semantics** still need implementing. `dokick.ll:5790–5792` stores a literal pointer in a global for later use. A transient bank-local address is insufficient.

Resident RAM is a separate obstacle. Today's largest frame is `findtravelpath` at 8,400 bytes. The far-enabled experiment reduces the maximum to 1,818.

### 4. Opcode-map overfitting

**No fatal overfit.** Whole-program frequency optimisation is legitimate for a fixed cartridge image. The actual map has 255 primary and 138 escape forms. Rebuilding without supers yielded **555,890 bytes**.

Two implementation caveats:

- There are 1,401 fused `CALL+branch` occurrences. The interpreter must resume the second operation after the callee returns, including across bank changes.
- `--profile` is broken. It charges negative synthetic offsets as byte lengths (`encode.py:224–225`), reporting 7,639,361 bytes for `CALL` alone. The headline total uses actual blob lengths and is unaffected.

**Bottom line:** the far-enabled experiment leaves **137,273 bytes** before the 0.45 threshold. Even my high machinery estimate leaves about 67 KB. I would proceed, concentrating the next experiment on linked data, real cross-function execution and far pointers. A hybrid retaining substantial native hot code could still consume that margin.

All experiments were read-only. I did not rerun the full six-seed differential suite or test on VICE.
