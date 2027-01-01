# Tasks — next up

Small, verifiable tasks for the next sessions. Take the top unclaimed one,
put your agent name and date next to it, tick it when its check passes.
Add new tasks at the bottom of the right section.

## Setup (first session on a new machine)

- [x] T0.1 Run `tools/setup-arch.sh` (or `setup-ubuntu.sh`), then `make && make test` → 5/5 PASS
      — 2026-11-09 Claude (toolchain already installed and checked instead: Oscar64 v1.32.273, VICE 3.7.1, gcc 13.3)
- [x] T0.2 `make repros` → 11 repros, all BROKEN on v1.32.273 (baseline) — 2026-11-09 Claude
      (r12-r35 added since: 35, all BROKEN, 2026-11-12; r28 and r29 hang until run.py's
      120 s timeout, so a run now takes about 4 minutes)
- [x] T0.3 Commit the bundle — github.com/jolyonbrown/nethack64 (old 2020 import kept as tag `upstream-3.4.3`), 2026-11-08 Claude
- [x] T0.4 `make port-tree`, `tools/host-build.sh`, `tests/host_smoke.py` → all ok;
      `port/` committed as the baseline, 2026-11-08 Claude

## Phase 1 — compile everything

- [x] T1.1 Create `port/include/c64conf.h` + hook in `global.h`/`config1.h` (model:
      `pcconf.h`). Define away signals, fork, uids, `TTY_GRAPHICS`; compile out the
      Unix-only services (SHELL, SUSPEND, COMPRESS); keep MAIL, NEWS, WIZARD and every
      gameplay option (cutting any of them is an ADR).
      Check: host build still works with `UNIX` (the C64 config is opt-in).
      — 2026-11-09 Claude, ADR-0006 (not MICRO; host-parity RNG and messages)
- [x] T1.2 Re-run `python3 tools/measure/measure_oscar64.py` with the C64 config; record
      the new baseline in NETHACK-SURVEY.md (dated section). — 2026-11-09 Claude:
      `--config c64` 41 placed / 63 error / 2 crash / 1 hang (UNIX 36/68/2/1)
- [ ] T1.3 Error class "Term starts with invalid token 'else'": find the macro,
      repro or fix, re-measure.
- [ ] T1.4 Error class "Pointer expected" (column 227): reduce one instance to a repro.
- [x] T1.5 "Undefined variable type" for incomplete extern arrays: repro. — 2026-11-09 Claude:
      not a compiler gap; the defining file is missing from the harness (compiles when
      present). Harness fix in T1.10.
- [x] T1.6 `makemon.c` compiler hang, `mhitm.c` abort, `shknam.c` segfault: bisect by
      deleting functions until each compiles; repro; upstream issue. — 2026-11-12
      Claude: gdb on v1.32.273 puts the `shknam.c` segfault in
      `InterCodeBasicBlock::LoadConstantOperand` from `ConstSingleLoopOptimization`
      (compile-time evaluation of a loop over a constant table); start the reduction
      from the file's loops over `shtypes[]` and friends. The ADR-0007 compiler does
      not change it. — 2026-11-12 Claude: all three reduced. `mhitm.c`
      is r26 (#30, fixed by pin commit 8); `shknam.c` is r27 (#11b), the `shkgeneral`
      count in `nameshk()`; `makemon.c` is r28 (#11), a struct copied onto itself, reached
      only through the harness's pointer stubs (r34). Fixes: fork PRs #17 and #18 (T1.9)
      and the pin candidates `pin-shknam-crash` and `pin-makemon-hang` (T1.25).
- [ ] T1.7 Parenthesise the nested `?:` sites (r2) — list them with a grep first.
- [x] T1.8 Work around r15 (`union T *` does not convert to `const union T *`), which
      stops every `add_menu(..., &any, ...)`: NetHack is const-correct here, so this is a
      compiler workaround, not const-correctness fixes. One cast in `winprocs.h`'s
      `add_menu` macro would cover all 87 calls (the 2026-11-09 review saw `apply.c`,
      `pager.c` and `spell.c` reach placement with it in a scratch copy). check_ansi +
      host_smoke; re-measure.
      — 2026-11-14: not needed: the compiler is fixed instead (pin commit 48, T1.40);
      `apply.c`, `artifact.c`, `dungeon.c`, `pager.c` and `spell.c` reach placement.
- [ ] T1.9 Upstream Oscar64 fixes. — 2026-11-12 Claude: instead of issues, 14 fixes
      were written on a local clone of upstream main, reviewed twice each and revised;
      they wait for Jolyon's per-PR decision (`docs/OSCAR64-UPSTREAM.md`, one page per PR
      in `docs/oscar64-upstream/`, patches in `tools/oscar64-upstream/patches/main/`).
      Already fixed on main: r1, r4, r9, r14, r17, r18. Not wanted upstream: r5/r6
      (#438), r11, r13 (#90). — 2026-11-12 Jolyon's decisions (decision page; recorded
      in OSCAR64-UPSTREAM.md): every PR on hold, #14 (r13) not to be sent; fork created
      (github.com/jolyonbrown/oscar64), #1-#13 queued there as `fix/<id>` branches;
      attribution one `Co-Authored-By: Claude` line, no session link. #15-#18 (repros
      r26, r29, r27, r28) are queued there too. Next: when Jolyon approves a PR, rebase
      if upstream moved, do its page's "Before submitting" items, open it, record its
      number in OSCAR64-COMPAT.md.
- [x] T1.10 Measurement harness fixes, then re-measure both configs and re-baseline both:
      find definitions in preprocessed text (`files.c` `close()`, `mon.c` `impossible(`,
      duplicate stubs in `cmd.c`/`end.c`/`mkmaze.c`); variadic stubs with a body that has a
      side effect, e.g. `nh_vl = 0;` (r14: an empty or `va_start`/`va_end`-only body still
      fails); definitions for referenced extern arrays (error 3010); count files that compile
      without referenced code (`dlb.c`, `mkmap.c`, data tables) as compiled, not as errors.
      — 2026-11-12 Claude: also run each compile under a memory cap and report a kill by
      signal 9 (or `std::bad_alloc`) as "compiler-oom", not "compiler-crash": Oscar64 can
      grow without bound (PR #440 on `explode.c`), and on this 15 GB machine the kernel's
      OOM killer then picks the compiler, or something else. — 2026-11-12 Claude: also
      the pointer stubs. `return (T)nh_vp;` (`mkstubs.py` line 58) is not opaque: Oscar64
      merges two such reads (r34), which is what hangs `makemon.c` (r28).
      `return (T)(unsigned)nh_vl;` keeps every read; `makemon.c` then gets through
      v1.32.273 and the pin (fits-not, once a `monstr` table is defined) and measures
      about 1.3% bigger, so the present stubs understate sizes a little. — 2026-11-13
      Claude: three more. (a) The map regex (`measure_oscar64.py`, the `NATIVE_CODE`
      line) takes only four-digit addresses and silently skips a function whose map
      line holds garbage (`fffffffe - 0828 : dodip` in `potion.c`); an unparsable
      `NATIVE_CODE` line should be an error. (b) v1.32.273 and the eight-commit pin
      emit heap-dependent listings and sizes for files that do not fit (#40, #41's
      cause: `potion.c` measures 16,137, 13,257 or 18,227 bytes), so until the T1.21
      commits are in, measure under a zero-filled compiler heap (an `LD_PRELOAD` shim
      that zero-fills each allocation; the round-six runs used one) and compare
      reports only between runs made that way. (c) The `vault.c` "compiler-crash" of
      2026-11-12 (1 in 77 runs) is most likely not the compiler: at 14:06:39Z another
      agent ran `pkill -INT -f "pin/bin/oscar64 -rmp -Os"`, which matches the
      harness's own compile command, while `vault.c` was being compiled
      (reconstructed from timings; the signal was not recorded then). 190 runs since,
      with and without heap fills, never crashed. The harness now records the signal
      of a crash; agents must not `pkill` by a pattern that matches other compiles.
      — 2026-11-14 Claude: done, but for two arrays (T1.35). Definitions come from the
      preprocessed file (`name ( ... ) {` at file scope, in its own lines), and
      `measure_oscar64.py` counts exactly those functions' code. Variadic void stubs
      have a body (r14) and pointer stubs return `(T)(unsigned)nh_vl` (r34): the old
      empty stubs let Oscar64 delete calls, so sizes were low (+4.6% for the files
      placed both times, C64). Unsized extern arrays a file uses are defined from the
      file that has them. Every error 3034 counts as fits-not (also `dlb.c`, `mkmap.c`,
      `vis_tab.c`, and `hack.c`'s static stack); a malformed map line is a map-error.
      The heap-fill item is moot: T1.21's commits are in the pin. C64 61/107, UNIX
      51/107; three files crash the compiler (T1.11).
- [x] T1.11 `files.c` (C64 config) segfaults Oscar64 at `-Os` once `close()` is stubbed
      (`-O0` places it): bisect by deleting functions; repro; upstream issue. Same for
      `questpgr.c` (C64 config), which crashes Oscar64 once the r14 stubs get a body
      (scratch harness, 2026-11-10). — 2026-11-12 Claude: the shknam-crash agent saw
      `files.c` crash the patched pin in `NativeCodeBasicBlock::SplitAt` (native code
      generator), not in any of the r27-r35 paths; no log was kept, not re-checked.
      — 2026-11-14 Claude: both reduced. `files.c` `get_uchars()`, and `mkobj.c`
      `dealloc_obj()` once T1.10's stubs keep calls, are r49 (`SplitAt` on a function's
      exit block), fixed upstream by 46e60d6 (T1.34). `questpgr.c` `load_qtlist()` is
      r50, a `LoadStoreForwarding` crash still on main 16acc53 (T1.33).
- [x] T1.12 Work around r12 (`decl.c` `occtxt = DUMMY` → `= 0`) and r13 (`mail.c`
      `junk[]` → `const char *`) in `port/`; check_ansi + host_smoke; re-measure.
      — 2026-11-14: done, each with a comment naming its repro; check_ansi 108 clean,
      host build and smoke pass. `allmain.c` and `mail.c` compile; `cmd.c` met r12 as
      its second error.
- [x] T1.13 **r18, wrong code:** Oscar64 reads the `char`/`boolean` result of a call
      through a function pointer from `ACCU` while the callee leaves it in A, with no
      diagnostic: at `-Os`/`-O2` once the target is unknown at compile time, at `-O0`
      always. Every `yn(...) == 'y'` (`win_yn_function` returns `char`) and every
      `boolean` callback is at risk. Before game code runs: file upstream (T1.9), check
      whether a newer Oscar64 fixes it, then decide between a fixed or patched compiler
      and a port-side workaround (an ADR if it changes window-proc signatures).
      — 2026-11-12 Claude: fixed on upstream main by 1169268 (2026-09-21), not in a
      release; the ADR-0007 compiler (accepted 2026-11-12) carries it, and the build
      uses that compiler since 2026-11-13 (T1.20). Settled: no port-side workaround.
- [x] T1.14 Work around r16 (`windows.c:113` function pointer `==` function name) and r17
      (`do.c:688` `?:` over two functions), with repro-backed changes in `port/`. The
      obvious r17 workaround, a pointer variable, runs into r18 for `boolean` functions,
      so do it after T1.13. (r17 is fixed on upstream main, c8da6bd; r16 has a fix
      branch, PR #6 in OSCAR64-UPSTREAM.md. Both stay port-side work while we build
      with v1.32.273.)
      — 2026-11-14: r18 is fixed in the pin, and both fixes are pin candidates instead
      (T1.43): r16 is the first error of eight files, r17 of two. No `port/` change.
      Both are in the pin since 2026-11-14 (commits 49-51).
- [ ] T1.15 **Wrong code to settle before game code runs** (OSCAR64-COMPAT.md #22-#28):
      r19 (`p == 0` on a pointer initialised to 0), r20-r22 (negative initialised data
      read as unsigned), r23 (a call through `windowprocs.win_*` overwrites the
      caller's locals), identical functions with stored addresses merged, and r24
      (compile-time evaluation of a pointer test, no fix yet). The ADR-0007 compiler fixes
      all but r24, and the build uses it since 2026-11-13 (T1.20). Then: count NetHack's exposure to each (which files change code with
      each fix; read those diffs), and fix or work around r24. — 2026-11-12 Claude: three
      more (OSCAR64-COMPAT.md #32, #34, #35): r30 (an array element forwarded past an
      overwrite; NetHack not searched), r32 (`t[k]` of a `const` pointer table points 2k
      bytes too far: `sounds.c:83` `throne_msg[2]`, `pager.c:680`) and r33 (`k[c + n]`
      with 2c + 1 elements; no site found). Each has a candidate pin commit (`pin-r30`,
      `pin-1ae3216`, `pin-charidx`; T1.25). r34 and r35 (#36, #37) do not reach game
      code: T1.18, T1.19.
- [x] T1.16 Decide the compiler nethack64 builds with: ADR-0007 (v1.32.273 plus five
      backported wrong-code fixes) or another option it lists. Jolyon. — 2026-11-12
      Jolyon (decision page): ADR-0007 accepted, v1.32.273 plus eight commits.
      — 2026-11-13 Claude: the pin is final. `nethack64/v1.32.273-pin` is at f001eba,
      commit 8's final form, which changes only comments and its test (built in one
      worktree, the c2f5cab and f001eba compilers differ only in 81 `assert` line
      numbers). `tools/oscar64-upstream/patches/pin/` was regenerated with `git
      format-patch --no-signature` (8 patches), and `build-pin.sh` (now `JOBS=N`)
      reproduces f001eba's tree. With f001eba: autotest 1,241 emulations, none failing;
      `corpus_diff` against c2f5cab 726/726 identical; repros r1-r35: 8 pass
      (v1.32.273: 0); NetHack harness: identical reports and listings in both configs.
      Checked again by a second agent. Using it in the build is T1.20; the further
      candidates are T1.25.
- [x] T1.17 r31 (OSCAR64-COMPAT.md #33): at `-Os` Oscar64 aborts (assertion, SIGABRT) in
      `BlockSizeCopyReduction`, which builds `LDY #-1` for the same value stored to three
      or more bytes from offset 0 through a pointer. Hit by `invent.c` `display_pickinv()`
      once `invent.c` gets past its first error (T1.4). Not fixed anywhere: write the fix
      (probably `(mIns[si + 0].mAddress - 1) & 0xff` where the `LDY` is built) for upstream
      main and the pin, with an autotest, or work around it in `invent.c`.
      — 2026-11-14: Codex wrote that fix and a test (`indirectfilltest.c`): r31 and an
      11-line reduction of `display_pickinv` pass in all ten configurations, autotest 1,501
      runs all 0, corpus 960 of 960 identical. In the pin as commits 56-57 (T1.43);
      `invent.c` compiles.
- [ ] T1.18 r34 (#36): two reads of a `volatile` pointer through a pointer cast are merged
      (wrong code on v1.32.273, the pin and main). No game code reads a volatile pointer
      through a cast; the harness's pointer stubs do (the stub change is in T1.10). Write
      the fix for upstream (the pointer-to-pointer `EX_TYPECAST` branch in
      `InterCodeGenerator.cpp` drops `DTF_VOLATILE`) with an autotest.
- [ ] T1.19 r35 (#37): `PropagateVariableCopy` keeps a stale struct copy after a `volatile`
      struct copy (wrong code on every version). NetHack is not exposed (no volatile
      struct copies), so low priority: put the review's trial fix (move
      `ltemps.SetSize(j)` in front of `if (!ins->mVolatile)`) through the autotest and the
      corpus, with an autotest of its own, for upstream.
- [x] T1.20 Switch the build to the ADR-0007 compiler. `tools/setup-ubuntu.sh` and
      `tools/setup-arch.sh` build it with `build-pin.sh` (`JOBS` for the `make -j`, and a
      way to get the plain release for comparisons); the Makefile, AGENTS.md ("pinned:
      v1.32.273"), TOOLCHAIN.md, README and OSCAR64-COMPAT.md's header say "v1.32.273 +
      nethack64 patches (ADR-0007)". Then `make`, `make prg`, `make test`, `make repros`
      (r1-r35: 8 pass) with it, re-baseline the measurements (T1.10) and update the
      workaround column of the rows it fixes.
      — 2026-11-13 Claude: done. Both setup scripts tested on scratch copies (both modes).
      Here `oscar64` -> `~/src/oscar64-pin` (tree 7de21ef), `oscar64-plain` -> the
      release. `make -B`: `nethack-ef.crt` byte-identical to the release build
      (sha256 fbc83167...); `make prg`; `make test` 5/5; `make repros` 8 of 44 pass
      (r18-r23, r25, r26; r40-r44 broken as recorded). Re-baselined both configurations
      (NETHACK-SURVEY.md, 2026-11-13 section): 44 of 107 (C64) and 39 (UNIX) reach
      placement. Rows #22-#27, #29, #30 updated.
- [x] T1.21 Heap-dependent output and two wrong-code bugs (OSCAR64-COMPAT.md #40, #41;
      r38, r39). v1.32.273 and the pin read members nothing has set: `LinkerObject`
      addresses of objects never placed, `LinkerSection` start/end,
      `InterInstruction::mRemove` (r38: a caller loses its call frame; `teleport.c`
      `u_teleport_mon`), `NativeRegisterData::mFlags`, `IntegerValueRange` min/max,
      `InterCodeBasicBlock` entry counts and `InterCodeProcedure::mStoresIndirect` (r39).
      Six commits on the local branch `scratch/heap-init-pin` (on f001eba): 03a460a
      (upstream fbca293, `mRemove`), d7c9e1b, 3fe242d, c9589f6, 8286734 (the
      `DestroyingMem` test upstream got in 4969258), 11ef264. Measured 2026-11-13 and
      checked by a second agent: autotest 1,241/1,241; corpus against the pin 729 of 735
      byte-identical (the six: `opp_streamtest.cpp` `-n -O3`, whose output on the pin
      itself depends on the heap, and r39, which the commits fix); 45 non-fitting
      NetHack files identical under six heap fills; r38 and r39 FIXED. Before they can
      be offered: 8286734's message and its patch credit 963b29c (2026-09-28) where
      4969258 (2026-10-18) is right (963b29c added `ModifiesIndirect()`; 4969258 made
      this test use it), and all ten commits on the two branches carry a
      `Claude-Session` trailer, which upstream-bound commits must not. Reword them
      when the T1.25 candidates are finalised, so their ids change once. Candidates
      for the pin (T1.25). For upstream: the
      four commits on `scratch/heap-init-main` (on 4da3147; autotest 1,541/1,541).
      — 2026-11-13 Claude: in the pin as commits 18-23, reworded as above (ADR-0007).
      With them the C64 measurement gives identical listings with the heap filled with
      0xA5 (NETHACK-SURVEY.md). The four commits for main wait with the other PRs (T1.9);
      their messages still need the same rewording.
- [ ] T1.22 r36 and its family (OSCAR64-COMPAT.md #38, #42-#45; r36, r40-r43). r36: `InnerLoopOptimization` moves a loop-invariant
      assignment in front of a loop that reads the old value first (wrong code at every
      level but `-O0` on v1.32.273, the pin and main). No NetHack site: an instrumented
      pin logged none in the 44 files that reach code generation nor in `src/`; 63 files
      do not compile yet and were only searched by hand, so measure again as they start
      to compile. Our fix with an autotest: `scratch/r36-fix-pin` 26a9c12 (pin autotest
      1,251 emulations, none failing), `scratch/r36-fix-main` 550e9a3 (full autotest not
      run on main). The same work found, each with a repro, its own row and a local fix
      (2026-11-13; repro claims re-measured by Codex, headers corrected):
      r40, the native-code twin (5997864 on the pin, 3ac93dd on main; 2bede01, 8cae5da
      and 7a4f9ff on top of 5997864 cure a parameter form it leaves wrong, and r43);
      r41, a compiler abort in `SingleBlockLoopOptimisation` (e5b8d38, 8affaca); r42, an
      unsigned char read back unwrapped behind a loop (`scratch/r42-backport-pin`:
      upstream 57655c5's hunk plus a guard: upstream's hunk alone zeroes a pointer
      compared with a pointer conditional, which main 4da3147 does, NetHack's
      `known_hitum()` included); r43, a native pointer form (67d2908, 6f811e3, or
      7a4f9ff). No NetHack site for any of them in the files that compile. Open: an
      autotest for the r43 fix; full autotests of the main builds; signed narrowing
      (`gs = 126 + (i & 3)`) wrong everywhere, no repro yet; which join the pin (T1.25).
      Also seen, not exposed: a `long` accumulated in a loop is wrong in bytecode at
      `-O2`/`-Os`/`-O3` on v1.32.273 and the pin (main right; NetHack is native code).
      — 2026-11-13 Claude: r36, r40 and r41 are in the pin (commits 24-28); r42 and r43
      joined on 2026-11-14 (commits 29-32). Still open: signed narrowing (no repro yet)
      and full autotests of the main builds.
- [x] T1.23 r37 and its sibling (OSCAR64-COMPAT.md #39, #46; r37, r44). r37: the native
      peephole pass forwards a stored byte past a call that overwrites the register it
      came from, so the low byte of the call's result is read from the stored byte
      (v1.32.273, the pin and main). No NetHack site in the files that reach code
      generation (also with `__noinline` stubs); `mhitm.c` and `mkobj.c` unchecked. Our
      fix (17 lines) and autotest `callresultforwardtest.c`: `scratch/r37-backport-pin`
      (c9f86f6, 3eef9b8; autotest 1,251/1,251), `scratch/r37-fix-main` (feff01f; full
      autotest not run on main). r44, found by its verifier: the walk also passes a
      callee that writes the global through a pointer (`STA (zp),y` is not counted as
      a store), native code, v1.32.273, the pin and main. In the harness's listings
      `make_hallucinated()` (`potion.c:248`) tests `old` as `HHallucination` behind
      `set_itimeout(&HHallucination, xtime)`; without the harness's address-taking the
      pin inlines `set_itimeout` there and gets it right, so check the game build's
      listing once `potion.c` links. Our fix and autotest: `scratch/r44-fix-pin`
      (8890301, cf8dd6f; autotest 1,261, none failing; verified by a second agent).
      Not covered: calls through a function pointer (`JSR bcexec`); with the fix one
      probe turns wrong at `-O0`: that is r45 (T1.26), which the pin already gets wrong
      at `-O2`/`-Os`/`-O3`. — 2026-11-14 Claude, under Jolyon's go-ahead: in the pin as
      commits 35-38, after r45's fix (33, 34); together the `-O0` probe gives 0 in all ten.
      The main-branch form (`scratch/r37-fix-main`) waits with the other PRs (T1.9).
- [ ] T1.24 Wrong code at the default optimisation level only, native code (mutual
      recursion; a local's address passed on is taken at the wrong stack offset): on
      v1.32.273, the pin and main; right at `-O0`, `-O2`, `-Os`, `-O3`, so nethack64's
      `-Os` build is not affected as tested. Unreduced:
      `tools/oscar64-upstream/cases/default_level_mutual_recursion_local_address.c`.
      Reduce, find the cause, report upstream when PRs resume.
- [x] T1.25 Decide what joins the pin (Jolyon, on the decision page; each then goes
      through ADR-0007's checks and a new patch export). — 2026-11-13 Jolyon: "Add" on
      ten rows; Claude: they are commits 9-28 of the pin (ADR-0007): the six candidates
      (`nethack64/pin-1ae3216`, `pin-shknam-crash`, `pin-makemon-hang`, `pin-charidx`,
      `pin-walks-display`, `pin-r30`), the heap-initialisation commits (T1.21) and our
      fixes for r36, r40 and r41 (T1.22). Messages as planned: no session links,
      upstream's c5ac062 without our trailer, b52c9fe and 8286734 corrected. Five of the
      first eight patches keep their session links: rewording them would change every
      commit id from commit 2 on. r42 and r43 joined on 2026-11-14 as commits 29-32, once
      their reviews were done (ADR-0007). r37+r44 went back to Jolyon (its `-O0` probe was r45,
      T1.26); on 2026-11-14 Claude added r45's fix with r37+r44 as commits 33-38, under
      Jolyon's go-ahead ("You go ahead ... push what you need"). No candidate is left;
      new ones get tasks of their own.
- [x] T1.26 r45 (OSCAR64-COMPAT.md #47): a `char` result made from two values read
      before a direct call to an address-taken function is never computed (native code;
      the pin and main at the default level, `-O2`, `-Os` and `-O3`; v1.32.273 at the
      default level only). The pin's commit 3, upstream bf42402 (the r25 fix), exposes
      it; the r44 fix extends it to `-O0`. Find the cause in the native back end, fix it
      (ours first; upstream when PRs resume), and search NetHack for the shape with an
      instrumented build, as for r36. Until then: the repro's workarounds. Then decide
      r37+r44 (T1.25).
      — 2026-11-14: cause found by Codex and checked by Claude (OSCAR64-COMPAT.md #47):
      `MoveCLCLoadAddZPStoreUp` moves an add and its store into `$1b` above a call that
      writes `$1b`. Fix and autotest on `codex/r45-fix` (e8207f5, b7d5ea1): 0 in all ten,
      autotest 1,351 with no failure; no NetHack site in the 45 files that compile.
      In the pin as commits 33-34 (2026-11-14), with r37+r44 (T1.25).
- [x] T1.27 r46 (OSCAR64-COMPAT.md #48): a pointer argument kept in a parameter
      register is reused after a call whose callee advanced it through its address
      (`sscanf` then `strcmp` with the same literal; native code at `-Os` only, on
      v1.32.273, the pin and main). Found by Codex reviewing r42. Find the cause and
      search NetHack for callees that advance a pointer parameter through its address.
      — 2026-11-14: cause found and fixed by Codex, checked by Claude (OSCAR64-COMPAT.md
      #48); in the pin as commits 39-40 under Jolyon's go-ahead. No NetHack site goes wrong.
- [x] T1.28 `tests/host_smoke.py` types keys on a fixed 0.1 s clock and never waits for the
      game: on 2026-11-14 a CI runner missed the restore greeting (run 43536929831, green
      on re-run, nothing host-related changed). Wait for each screen with pexpect instead.
      — 2026-11-14: rewritten. After each command the driver types `v` and reads up to the
      version line, answering --More--, menus, y/n and naming prompts on the way; both
      sessions must then exit by themselves with status 0, so a crash shows as a signal.
      0.6 s; the old test took 47-109 s (three timed runs). Its fixed clock let the first
      --More-- swallow the rest of the walk and, at times, the scripted quit. That CI
      failure was not a slow runner: no key is read during a restore, and its restore
      ended inside `dorecover()` with no message. Not reproduced (NETHACK-SURVEY.md:
      `tools/smoke_stress.py`, and `tools/host-build.sh --sanitize`). CI now uploads the
      transcripts when the job fails.
- [x] T1.29 The sanitizer host build reports three over-reads, all in NetHack 3.4.3 itself
      (NETHACK-SURVEY.md). `savefruitchn()` writes its 48-byte terminator from the
      40-byte `nul`, and `free_window_info()` reads `wins[WIN_MESSAGE]` once the message
      window is gone (`wins[-1]`, at each death): host-only (`struct fruit` is 36 bytes
      on the C64, and `wintty.c` is not in the C64 build). `makeplural()` tests
      `strcmp(spot-7, "shuriken")` for names of 5 letters or more, so it reads up to 3
      bytes before `bufs[0]`: on the C64 too, harmless unless `bufs` follows the
      `$DF00-$DFFF` page. Fix all three in `port/`; no fix changes behaviour.
      — 2026-11-14: fixed, with a fourth read found by checking every `spot-N` in
      `makeplural()`: `strcmp(spot-5, "matza")` under `len >= 5`, which can never match
      (six characters against five). `nul` is sized to the longest record save.c
      writes from it (48 bytes on the host; still 40 under Oscar64, `struct fruit` 36,
      `struct trap` 11), `free_window_info()` checks `WIN_ERR`, and both plural tests
      have length guards. Old and new `makeplural()` agree on 105,034 words under 7
      fills of the 4 bytes before the buffer, except where those bytes decided the old
      answer ("riken", "uriken", "huriken" after "shu", "sh", "s"). C64 assembly and
      map of `decl.c` unchanged.
- [x] T1.35 Harness arrays still undefined: `SAVEF` (its size, `SAVESIZE`, is defined
      only in `files.c`; `save.c`'s first error) and the generated `monstr[]` (`makemon.c`,
      `wizard.c`, `pray.c`, `muse.c`): have `--generate-only` run `makedefs -m` as it does
      for `vis_tab.c`, and give the harness `SAVESIZE`.
      — 2026-11-14: done. `monstr.c` is generated into `port/src` (108 files measured);
      array definitions are copied from the defining file's preprocessed text, so
      `SAVEF[(32 + 13)]`. With 44 commits: C64 68/108, UNIX 55/108, no compiler crash.
- [x] T1.34 Jolyon: add upstream 46e60d6 (r49's fix) to the pin? On the decision page
      since 2026-11-14. If added: ADR-0007's checks, as for the earlier rounds.
      — 2026-11-14: added on his go-ahead ("you go ahead") as commits 41-42; ADR-0007's
      checks passed (results there). It fixes r9 as well.
- [x] T1.47 r63 (compat #65): **wrong code** from a call with constant arguments, evaluated
      while compiling, to a function with a parameter it never reads: the unused parameter is
      renumbered as a local and takes a used parameter's index, so `pick(7, 2)` of
      `int pick(int a, int b) { return a; }` folds to 2 (-O2, -Os, -O3; the pin and upstream
      main alike). Found 2026-11-15 in the banked whole-game compile (`fqname()` folded to
      `SCOREPREFIX`); invisible to the per-file measurement, whose harness takes every
      function's address. Fix and test written here (`fix/r63-unused-param`, 50193ec and
      aaaff45: the interpreter binds nothing for an unused parameter). r63, the fqname-shaped
      variant and the nested-call variant fail on the pin and pass with it in every
      configuration; autotest 1,531/1,531; corpus 985/993 identical, the 8 that differ being
      r63 and the new test where the bug fires (-O2, -Os, -O3, bytecode -O2). In the pin as
      commits 66-67 (2026-11-15, Jolyon's go-ahead; ADR-0007).
- [x] T1.48 r64 (compat #66): `PropagateVariableCopy` forwards a load to a struct copy's
      source without its memory base, so the load claims a local with index -1 and
      `LoadStoreForwarding` aborts at the next call (and alias analysis is misled before
      that). Found 2026-11-15 in the whole-game compile with linker bank stubs
      (`dungeon.c` `lev_by_name()`); the pin, v1.32.273 and upstream main alike. Fix and test
      written here (`fix/r64-copy-memory-base`, 9f46cee and 893f954): autotest 1,581/1,581;
      corpus 1,022/1,022 identical; r64 and the test crash -> ok everywhere; NetHack C64 listings
      324/324 identical. In the pin as commits 70-71 (2026-11-15, Jolyon: "add both to the pin").
- [ ] T1.46 r61 (compat #63): a function-like macro's name with no `(` after it is expanded.
      — 2026-11-15: Codex's fix and test (`fix/r61-macro-name`, 51d2c27 and a6ed6bb; the
      scanner looks past white space and comments for the `(` before treating the name as an
      invocation). Codex: autotest 1,531, no failures; corpus 983 identical, r61 and its test
      fail -> pass; reviewed here (diff and test). Still to do: the NetHack listings with it,
      then a pin candidate for Jolyon. Codex also noticed, not yet checked here: stringizing
      leaves a trailing space, and `##` beside a parameter written with spaces misbehaves.
- [x] T1.45 `mhitm.c` aborts the compiler since the stubs became `__noinline` (T1.42):
      "mIndex == 1000 || mNumEntries == mEntryBlocks.Size()" in
      `NativeCodeBasicBlock::RemoveUnusedResultInstructions`, compiling `mattackm()`, with
      the 59-commit compiler. Codex found the cause (`codex/r60-mattackm`, uncommitted):
      `JoinEntryLoadStoreZP` moves an entry block to a new block without decrementing
      `mNumEntries`; with `mNumEntries--;` added, `mhitm.c` compiles and 911 autotest runs
      pass. Its run was then cut off by the service ("flagged for possible cybersecurity
      risk") before a minimal repro, the full autotest or a test. Finish those, then a pin
      candidate for Jolyon.
      — 2026-11-14, later: a second Codex run committed the fix (b2a7090 on
      `codex/r60-mattackm`) and was cut off the same way while reducing `mattackm()`, which
      may itself be what the filter dislikes (monster combat code). Repro, test and checks
      left to Claude.
      — 2026-11-15: done, as pin candidate commits 60-61 (branch `codex/r60-mattackm`, 85030a2;
      Codex's fix, Claude's test `joinentryzptest.c`), for Jolyon's decision. Repro r60 (34
      lines; compat #62) aborts on v1.32.273, the pin and upstream main (7a37b06) at every
      native level. With the fix: autotest 1,531 emulations, none failing (1,521 before, plus
      the new test's 10); corpus 984 of 984 programs identical, the new test and repro crash
      -> ok; the other 107 NetHack files' listings, maps and labels identical; `mhitm.c`
      compiles (23,380 B); `.crt` 875297a7 and `.prg` 2a6c8dfd unchanged; `make test` 5/5.
- [x] T1.44 Two compiler aborts left in the C64 run, both in the native code generator
      at `-Os`: `muse.c` (`rnd_defensive_item`: an index assertion in
      `NativeCodeBasicBlock::BinaryAddCarry`, with the 48 commits; it showed once the
      stubs kept the calls' arguments, T1.42) and `invent.c` (`display_pickinv`, once
      T1.43's candidates let it compile that far): r31, known since 2026-11-12 (T1.17).
      Codex is reducing the first and writing a fix and a test (`build/oscar64-wt/r60-fix`);
      then a repro, a compat row, and a pin candidate if the fix holds.
      — 2026-11-14: r31 fixed by Codex (`codex/r59-fix`), as T1.17 proposed. The `muse.c`
      abort is r59 (compat #61): a byte constant plus booleans,
      `rn2(8 + (difficulty > 3) + ...)`, at every native level; Codex found the cause and
      fixed it (`codex/r60-fix`). Both fixes and their tests are pin commits 56-59 (T1.43).
- [x] T1.43 Jolyon: add seven commits to the pin as 49-55? Our r16 fix (fork draft #6,
      compat #20), upstream's c8da6bd for r17 (compat #21) with our test, our fold of
      `!` on constants (r53, compat #55) with a test, and our r52 fix (`!!x` folded to
      `x`, wrong code, compat #54) with a test. Branch `nethack64/pin-cand-49c`
      (`build/oscar64-wt/pin-c49c`); ADR-0007's checks are running. With them 11 of the 12
      remaining C64 files compile; `invent.c` then aborts (T1.44).
      — 2026-11-14: added as commits 49-55 on his go-ahead ("add all of them to the pin"),
      with T1.44's two fixes as 56-59; ADR-0007's checks passed (results there). C64
      108/108 (1,252,234 B), UNIX 97/108. r53's `options.c` workaround is undone.
- [x] T1.42 The harness's stubs (T1.10) let `-Os` delete every call to an empty void stub
      and drop arguments nothing read, so each file's code was under-counted; a `?:`
      argument for such a parameter also hit r58 (`timeout.c`, `do.c`). Make stubs read
      their parameters; also stub `extern.h`'s two prototypes without `E` and functions a
      file declares itself (`sp_lev.c`), reference non-static functions no header declares
      (`mkmap.c`), and copy the static arrays a copied array names (`shk.c`).
      — 2026-11-14: done. Code measured ×1.33 for the same files (C64; UNIX ×1.34), and the
      code-size estimate is ≈ 1.0 MB, not ≈ 0.85 MB (NETHACK-SURVEY.md, ARCHITECTURE.md).
      With 48 commits: C64 95/108, UNIX 86/108; `muse.c` now aborts the compiler (T1.44).
      — 2026-11-14, later: and the stubs are `__noinline`: Oscar64 had inlined the smallest,
      so their stores were measured in place of calls, and the calls were missing from the
      listings. Code ×0.947 (≈ 1.19 MB in all); `mhitm.c` now aborts the compiler (T1.45).
- [x] T1.41 The first errors of the 23 C64 files left with 48 commits, sorted out: r16 (8
      files) and r17 (2) have fixes (T1.43); new repros r52 (`!!x`, wrong code), r53 (`!`
      of a constant in an initializer), r54 (comma expression as a condition), r55 (`const
      static`), r56 (`default:` in a nested block), r57 (several function declarators in
      one declaration), r58 (harness only; T1.42), compat #54-#60; and harness gaps in
      `shk.c` and `sp_lev.c` (T1.42).
      — 2026-11-14: r53-r57 worked round in `port/` (the normaliser for r54 and r55, one
      commented edit each in `options.c`, `trap.c`, `mkroom.c`), and r12/r13 (T1.12).
      check_ansi 108 clean, host build and smoke pass, `make test` 5/5 with the `.crt` and
      `.prg` unchanged. All seven are on upstream main (16acc53) too; issue texts drafted
      in the session note.
- [x] T1.40 Jolyon: add our r15 fix (a8ecf65, fork draft #7; compat #19) to the pin as
      commit 48? On the decision page since 2026-11-14, checked on top of the 47 commits
      (`build/oscar64-wt/pin-r15`): autotest 1,461, corpus 910/910 identical, NetHack
      unchanged where it compiled; C64 85/108, UNIX 71/108.
      — 2026-11-14: added as commit 48 on his go-ahead ("add the r15 fix to the pin too").
- [x] T1.39 Codex's r51 work found two more compiler bugs, not yet reduced into repros:
      calling a conditional function-pointer expression directly crashes the compiler
      (also with an explicitly cast null), and taking the address of a scalar `const
      int` is rejected (`build/oscar64-wt/r51-fix/r51-evidence/existing-*`). Reduce, check
      NetHack for the shapes, file as repros.
      — 2026-11-14: Codex's reductions are already minimal (4 and 2 lines). NetHack has
      neither shape (no direct call of a `?:`; no address taken of a file-scope `const`
      scalar), so they are recorded in OSCAR64-UPSTREAM.md's list of bugs found on the
      way, not as repros.
- [x] T1.38 Jolyon: add upstream 160c92b (r1, the cast before `->`: the "Pointer expected"
      class) and the r51 fix as commits 45-47? On the decision page since 2026-11-14,
      checked as a stack on top of the 44 commits (`build/oscar64-wt/pin-cast`): C64
      73/108 with 160c92b, 80/108 with both.
      — 2026-11-14: added as commits 45-47 on his go-ahead ("yes, add both to the pin").
- [x] T1.37 r51 (OSCAR64-COMPAT.md #53): `c ? p : 0` is rejected ("Incompatible
      conditional types"), the null pointer constant not being taken for a pointer; the
      first error of `pray.c`, `muse.c`, `shk.c`, `mon.c`. A compiler fix (Codex, own
      worktree `codex/r51-fix`), then a pin decision for Jolyon; a `port/` workaround
      would mean a cast at every site.
      — 2026-11-14: Codex's fix (`codex/r51-fix` ffa7192, test c41f07e) turns an integer
      constant expression of value 0 opposite a pointer into a typed null, in
      `ParseConditionalExpression`, and keeps a flag through constant folding so `const`
      variables and float zeros do not qualify. Checked by Claude (enum/macro/sizeof
      zeros accepted; `const int` 0, 1 rejected). Decision: T1.38.
- [x] T1.36 Jolyon: add the r50 fix (T1.33) to the pin as commits 43-44? On the decision
      page since 2026-11-14, checked on top of commits 41-42.
      — 2026-11-14: added on his go-ahead ("add the r50 fix to the pin too").
- [x] T1.33 r50 (OSCAR64-COMPAT.md #52): Oscar64 segfaults in `LoadStoreForwarding` on
      `g = fopen(...); f("x");` (`f` storing to a global) at `-Os`/`-O2`/`-O3`:
      `questpgr.c` `load_qtlist()` under the C64 configuration. Release, pin and main
      16acc53 alike. Find the cause and a fix on a branch (a pin decision for Jolyon).
      No port-side workaround yet: it needs Oscar64's own `fopen()`, which the C64
      file layer (T2.4) may replace.
      — 2026-11-14: cause found by Codex, checked by Claude. `SimplifyIntegerNumeric`
      copied a folded address's variable index into an indirect store or load but not
      its memory base; once `fopen()`'s filename buffer is promoted to a global, a store
      keeps `IM_LOCAL` with the global's index and `LoadStoreForwarding` reads a null
      `mLocalVars` entry. Two-line fix and a test on `codex/r50-fix` (cf729e1, 44421bb),
      cherry-picked as candidate commits 43-44 (`build/oscar64-wt/pin-r50`): autotest
      1,411 all 0; corpus 878 of 879 identical, the other a block reordering with the
      same result (`opp_hashmap.cpp`, `-bc -O2`); NetHack listings and maps unchanged,
      `questpgr.c` compiles; repros 28 of 50. Decision: T1.36.
- [x] T1.32 r48 (OSCAR64-COMPAT.md #50): `a ? b ? x : y : z` is rejected ("':' expected"),
      `pray.c`'s first compile error. — 2026-11-14: the middle operand is parsed as a
      logical-OR expression (also on upstream main). Parentheses at the 3 sites a token
      scan of `port/` finds (`pray.c` 789 and 791, `shk.c` 2668). Issue text drafted.
- [x] T1.31 r47 (OSCAR64-COMPAT.md #49): an `else` after a braceless `if (c) goto L;` is
      rejected; it was the first compile error in seven files (artifact, bones, detect,
      hack, mklev, shk, sp_lev). — 2026-11-14: the `TK_GOTO` case of
      `Parser::ParseStatement` leaves its `;` (also on upstream main). `oscar_normalize.py`
      wraps such a goto in braces: 10 sites. Issue text drafted in the session note.
      `detect.c` (both configs) and `mklev.c` (C64) now reach placement: C64 47/107,
      UNIX 41/107 (NETHACK-SURVEY.md).
- [x] T1.30 `tools/oscar_normalize.py` parenthesizes `sizeof x` (compat #6) but not
      `sizeof` of a string literal: five sites (`invent.c` 2553, `objnam.c` 1166 and
      1190, `options.c` 303, `pline.c` 196). It is the first compile error in `objnam.c`
      and `pline.c`. Extend `SIZEOF_RE`, re-run it on `port/`, re-measure.
      — 2026-11-14: done; r3 now covers the literal too. The re-run changed those five
      sites and a comment in `you.h`; a second pass changes nothing. Both configs:
      `objnam.c` now stops at line 2146 instead of 1166 (`else` after a braceless
      `if (...) goto x;`, a new compiler gap), `pline.c` only at the harness's own stub
      for `pline` (defined through `VA_DECL`, T1.10), `invent.c` and `options.c` at
      their earlier errors as before. Totals unchanged: C64 45/107, UNIX 40/107.
- [ ] T1.49 Compiler speed for NetHack's idioms, after T2.10 (Jolyon, 2026-11-15: "the compiler
      fixes afterward as you see fit"): constant multiplies by shifts and adds, byte-index
      tables up to 256 entries, division by constants, narrowing of promoted `xchar` loop
      variables (RAM-PLAN.md, the brainstorm); pin additions with an explanation each.
      — 2026-11-16: per-factor multiply routines measured on paper first: 1,551 calls of
      `mul16by8`, 35 factors, 26/126/55/42 = 87%; about 2.5x faster each, but 1-2 KB more
      resident code; the hottest (126, 42) went to column tables in the source instead
      (T2.10). Kept for later, with the resident budget.
      — 2026-11-16: the padding (T2.11, ADR-0009 point 5) made 26 and 55 shifts: 320 calls gone
      from the files' own functions. What is left of `mul16by8` is small (0.2% of `mfndpos`).
      The emulator's profile by address points elsewhere: `mfndpos` saves and restores 46 bytes
      of zero page each call, 1,244 cycles, 10% of its time; over the whole game, by the listing
      and the bot's call counts, about 259,000 cycles a turn go to such saves (`m_move` 55,000,
      `mfndpos` 46,000, `newsym` 33,000, `dochug` 31,000). First T1.49 change: save only what
      the callers need.
      — 2026-11-16: done, pin commits 79-80 (`-Ot` in `-Os`; `-xb`, which our builds now pass,
      for programs that never return to BASIC): `mfndpos` 6.8% faster in the harness; the whole
      game's saves 12% fewer cycles a turn (277,000 -> 243,000), banked code 3.7 KB smaller.
      Most of what stays is owed to address-taken functions (command handlers, callbacks),
      which keep everything; next, group calls through pointers by type (RAM-PLAN.md).
      — 2026-11-16: grouping by type tried, no gain: all 17 types need the whole area, from the
      unions over their many call sites (RAM-PLAN.md). Dropped. Next: the multiply/divide items.
      — 2026-11-16: the other items measured (Oscar64's emulator, -Os, pin 80): `rn2()`'s 32-bit
      modulo 1,354 cycles a call, about 18 calls a turn, 24,000 cycles a turn; a 16-bit division
      or modulo by 10 about 440; multiplies now 0.2% of `mfndpos`. Each is 1-2% of a turn while
      the game cannot run yet, so the rest of T1.49 waits behind ADR-0008 and T2.12. First when
      it resumes: a 32-bit modulo with a 16-bit divisor in the runtime (`rn2`).

- [x] T1.50 Zero page past $8F (compat #72, r69): Oscar64 gives a function the temporaries it
      needs past the end of its area, unchecked, where the KERNAL's IRQ changes them.
      — 2026-11-16: the pin warns (commit 74: warning 2025, with the function and its highest
      address; `#pragma warning(error: 2025)` makes it an error; `make repros` counts r69 as
      diagnosed). `tools/check_listing.py` runs in `build_c64.py` (the whole game: `m_move`'s
      $8B highest, T1.54) and `calibrate.py` (the harness now within $8F,
      re-published). Spilling what does not fit is compiler work for ADR-0009 (with all four
      types far, `mfndpos` needs $90). Upstream's own `mmultest.c` reaches $99/$A0 at -O3.
      The per-file C64 measurement (each file alone, more inlined) puts `m_move` at $9D and
      `dog_move` at $98 (2026-11-16; $9C and $95 before T2.10): T1.54.
- [x] T1.51 A branch out of range in a folded copy loop at -Os (compat #73, r70): fixed in the
      pin, 2026-11-16 (commit 75, test 76): a loop takes the copies that fit in 128 bytes and
      the rest get a loop of their own. None in the game's listing (2026-11-15).
- [x] T1.52 ~~Oscar64 hangs at -Os~~ on a line reducer's candidate of the speed harness
      (`mfndpos` with `wantpool = FALSE; goto nexttry;` inside the position loop): not the
      compiler (2026-11-16). Without `-e` the pin compiles it at -Os in 8.4 s (368 MB, the
      "hang"'s figure) and writes the program; with `-e` that program runs on in the
      emulator, since the loop never ends and writes past `poss[9]` and `info[9]`, undefined
      behaviour that the -O2 build happens to stop on (-1). The reducer's check runs in the
      emulator, so it timed the program, not the compile.
- [x] T1.53 A copy loop's branch one byte short at -Os (compat #74, r71): the folding of #73
      counted an absolute address below 256 as three bytes, which the assembler writes in two
      (a constant pointer into the zero page, the parameter registers), and the BPL landed in
      the `LDX`'s operand. Found by `check_listing.py` in `hmon_hitmon()` of the C64
      measurement's `uhitm.c` listing; none in the whole game's 2026-11-15 listings. Fixed in
      the pin, 2026-11-16 (commit 77, test 78).
- [x] T1.54 The whole game with the pin of 78 commits, after T2.10 (2026-11-16, on the desktop,
      stub mode, the game's own `main()`: 615 s, 12.8 GB): no warning 2025, and
      `build_c64.py --check-only` passes, `check_listing.py` included: highest temporary $8B
      (`m_move`; $8D before T2.10), then `readobjnam` $87, `mfndpos` $82, `dog_move` $80; no
      branch to no instruction; every bank check clean. The per-file listings' $9D is the
      per-file build inlining more, not the game.

## Phase 2 — spikes (after Phase 1 is mostly green)

- [x] T2.1 Banking spike A (EF execute-in-place, trampolines) with hack.c + apply.c + zap.c
      — 2026-11-14: measurements, coupling, constant data, hardware and Oscar64's 64-bank
      limit in docs/BANKING-SPIKE.md; a first simulation from gprof call counts
      (`tools/profile_play.py`, `tools/measure/bankpart.py`): about 80 calls a turn leave
      their bank with an 8 KB resident core; next a wider profile, prototypes, ADR-0008.
      — 2026-11-14: VICE prototype `tests/spikes/bankcall.c`: a bank switch through a C
      trampoline costs 34 cycles; an REU fetch about 1,090 cycles per KB.
      — 2026-11-15: `tools/bank/bankgen.py` rewrites the source for a bank plan (pragmas,
      a renaming macro for calls within a bank, resident trampolines); the whole game
      built from it on the host (`tools/host-build.sh --banked`, 2,142 functions in 84
      banks) passes the smoke test and a 6,000-command bot game with every banked
      function checking its bank on entry. Oscar64 past 64 banks: Codex's patch, in the
      pin as commit 62 (2026-11-15). Next: the
      Oscar64 build of the rewritten source, literals kept by callees (`killer`).
      — 2026-11-16: ADR-0008 proposed: the 63 banks entered most in place on the EasyFlash, the
      rest (40, about 600 KB; first counted as 62 and 42) from a REU of 1 MB or more through a 16 KB window at $8000 with
      the cartridge off; about one window load a turn in a wide profile (`profile_play.py
      --wide`, 13 roles; `tools/measure/bankplace.py`).
      — 2026-11-17: ADR-0008 accepted (Jolyon), with an REU of 1 MB as the minimum. Next: the
      REU window in the bank call routine, and the bank plan re-made from the wide profile.
      — 2026-11-17: the bank call routine fetches REU banks (64 up) into the window, checked in
      VICE (`tests/spikes/bankreu.c`, 14 checks; 361 cycles a call with the bank in the window,
      17.1 ms with a fetch); `bankgen.py` writes it; `tools/bank/crt_split.py` makes the REU
      image; the plan renumbered by the wide profile (`bankplan-2026-11-17-reu.json`); the REU
      size probe no longer overwrites the REU (self-test 7). The whole game from the renumbered
      plan passes every check (desktop, 621 s), 828 B less resident code than before
      (`nh_unstash`). Next: the .crt + REU image once the data fits (T2.12).
      — 2026-11-26: done. The banked game runs on the C128 (fc50): 137 banks, 63 in place on
      the cartridge, 74 from the REU (`docs/data/bankplan-2026-11-26-c128fc50.json`).
- [x] T2.2 Banking spike B (REU overlays) with the same files (BANKING-SPIKE.md)
      — Superseded by ADR-0008 (2026-11-17), which uses both: banks in place on the cartridge
      and REU banks copied into the same window.
- [x] T2.3 RAM map for dynamic state; BUFSZ policy ADR
      — 2026-11-15: measured (docs/RAM-PLAN.md): what NetHack reaches through plain
      pointers is about 155-170 KB (mutable alone 62-77 KB, corrected the same day: Oscar64
      overlays the static frames, 3.2 KB not 11.5; `mons[]`, `objects[]` and
      `level` 49 KB), against 34-55 KB of RAM a C64 can show the CPU. Banking the code does
      not help: the data needs wider pointers (the DOS builds use far data, `-mh`/`/AL`) or a
      restructuring. Direction is Jolyon's to choose.
      — 2026-11-15: Jolyon: explore far data in the compiler (option 1). Measured since
      (RAM-PLAN.md): a far access through an REU page cache costs 21 cycles on a hit, 600 on a
      fault (`tests/spikes/fardata.c`, VICE); a turn touches 28-31 KB of far data, 38-41 KB
      over ten turns (`tools/measure/trace/`); far data would cost 0.25-0.5 s a turn on
      average, against about 1.8 s for the game itself on a C64 (`tools/measure/speed/`:
      about 10 cycles for each x86 instruction of NetHack's code). Two speed wins found:
      `levl[x][y]` multiplies by 126 through `mul16by8` (a third of monster movement's
      cycles), `dist2()` squares through `mul16`. Next: the far-data design (an ADR).
      — Done as ADR-0009 (typed far spaces, accepted 2026-11-16) and ADR-0010 (far characters,
      built 2026-11-21, accepted 2026-11-27). No BUFSZ ADR was needed: BUFSZ stays 256 and no
      game buffer was shrunk. fc50's near heap: 1,240 of 2,828 bytes free on Dlvl 2.
- [ ] T2.4 REU RAM-disk file layer with an AUTOTEST
      — 2026-11-24: built in `port/sys/c64/c64sys.c`; on the C128 it holds the save file
      (17,173 B) and the level files (Dlvl 1 to 2 and back). Left: the AUTOTEST.
- [ ] T2.5 Compress `data`/`quest.dat`/`rumors` three ways; table of ratios + decode speed
- [ ] T2.6 Host build variant with `COMPRESS` off, so `host_smoke` exercises the
      RLECOMP/ZEROCOMP save code the C64 uses (ADR-0006); before Phase 5 saves
- [x] T2.8 Oscar64 compiles the whole game in one run (the banked build has to):
      — 2026-11-15: it did not finish in an hour (`tools/bank/build_c64.py`). Two global
      analyses walk every path through the call graph's cycles (r62, compat #64): NetHack's
      direct calls form one cycle of 279 functions, and with calls through pointers one of
      2,465. (a) `MarkRecursions`: Tarjan's search, exact: the same recursive functions in
      308/308 programs, corpus 983/983 identical, NetHack listings 214/214 identical; commit
      ab12523 on `fix/scc-recursion`, for the pin together with (b) and one test, since the
      two blow up on the same graphs. (b) `CheckFastcall`: done, exact. Each function is
      walked once in the old order; what the old walk read from a stack-parameter function
      after walking it again is found by a search, and kept once its strongly connected
      component is complete (`fix/fastcall-dfs`, d0e133e; test `callcycletest.c`, 2fd059f).
      A temporary check running both walks agreed on every function in 1,088 compiles and in
      1,600 random call graphs; corpus 988/988 byte-identical; autotest 1,531/1,531; 20 rungs
      take 0.77 s (30.1 s with the old walk, 46.6 s on the pin). (A first rewrite,
      `scratch/fastcall-scc-v1`, changed 29 corpus programs and was dropped.) With (a) and (b)
      the whole game gets through the analysis and into code generation; both are in the pin
      as commits 63-65 (2026-11-15). (c) It then stopped on r63 (T1.47) at 136 s and 4.5 GB;
      with that fixed it ran out of a 6 GB cap here, and of 16 GB on Jolyon's 31 GB desktop
      (his suggestion), in intermediate code. Most of it
      was the per-block data flow sets over all statics, kept after each procedure is
      optimized: freeing them (`scratch/whole-game-v2`, f982b52, an experiment; corpus
      1,017/1,017 identical) let **the whole game compile in one run** on the desktop: 619 s,
      peak 13.2 GB, through native code generation, stopping in the linker on "Cannot place
      stack section" (the data does not fit yet, T2.3). The set release is in the pin as
      commits 68-69 (2026-11-15, Jolyon's go-ahead; a test that checks the code depending on
      what is kept, since the saving cannot show at a C64 program's size). (e) The check of
      that build: its 57 "crossings" were trampolines calling their own function at $8000,
      which the listing names after bank 1's object there. `build_c64.py` now resolves a call
      into the window in the caller's bank through the map, and checks the intermediate code
      too, which names every callee: 0 of 41,068 listing calls and 0 of 25,985 direct calls
      cross a bank without a trampoline, no banked function writes the bank register, and no
      banked function's address is taken (722 calls through pointers from banked code can
      only reach resident code). (f) The banks are full by design (the plan packs code to a
      median 14 KB of each 16 KB, `bankplan-8k` meaning an 8 KB resident budget), but the link
      left 342 KB of banked code and 33 KB of banked literals unplaced: the banked content is
      about 1.69 MB against 1.15 MB of planned code. The plan counts no literals (167 KB);
      the functions come out 1.24x their per-file size, mostly argument copying, because the
      harness's table of every function makes every trampoline address-taken and so a stack
      call; trampolines take 73 B each (130 KB); `mhitm.c`'s functions, which did not compile
      when the plan was made, stay resident. (g) With the game's own `main()`: 1.55 MB of code
      (1.37 MB banked, 114 KB of trampolines, 66 KB other resident) plus 166 KB of banked
      literals, so about 100 banks, and 150 KB of resident data (BANKING-SPIKE.md). (h) A plan
      from the whole game's own sizes fits: 103 banks, every banked object placed, checks
      pass, host build plays to level 6 (`docs/data/bankplan-2026-11-15.json`;
      `tools/measure/wholesizes.py`, `tools/bank/planfix.py`, bankgen's `noinline`). Left: the
      resident part, 137 KB of code (trampolines 1,555 x 71 B) and 116 KB of data, for a
      64 KB machine: a smaller trampoline (a shared bank-call routine) and T2.3; then where
      103 banks live (more than EasyFlash's 64: the REU), for an ADR. (d) The harness's `nh_refs[]`
      takes every function's address, which makes Oscar64 give them all stack parameters:
      measure code size with calls instead, since 1.19 MB is probably high.
      — 2026-11-26: done. The C128 game links in one run (fc50: exit 0, peak 13.7 GB, desktop).
- [x] T2.9 Smaller bank calls: the C trampolines took 124 KB of resident code in the whole
      game, 85% of it for functions that take stack arguments, which a trampoline copies.
      — 2026-11-15: the Oscar64 fork's linker makes 6-byte stubs instead
      (in the pin as commits 72-73 since 2026-11-15, Jolyon: "add both to the pin"): a call into
      a bank from outside it, or a banked function's address, goes through
      `jsr nh_bankcall; .byte bank; .word function`. VICE: 13/13 checks
      (`tests/spikes/run_bankstub.py`), 142 cycles a switch. `bankgen.py --linker-stubs`
      keeps trampolines for the 295 string-handling functions only. Whole game: checks pass,
      resident code 65 KB (156 KB with trampolines); host build plays. The stack (r64 + stubs,
      4 commits): autotest 1,591/1,591, corpus identical except the new test and #67.
      Next: the string trampolines (26 KB), stubs in the callers' banks, and T2.3.
      — 2026-11-26: done for now. The C128 game links and runs with the stubs; the string
      trampolines are left for the C64's squeeze.
- [ ] T2.7 RNG + clock ADR before Phase 3 first light: which generator implements
      `lrand48`/`srand48` (exact, for seed-for-seed replays vs the host, or faster), seed
      width, clock source for seeding, moon phase, Friday 13th and `night()`/`midnight()`
      — 2026-11-15: the generator: bit-exact `lrand48` in assembler (Jolyon, with the
      `#ifdef C64` changes, T2.10); in C it would cost about 0.2 s a turn (RAM-PLAN.md).
      Done the same day: `src/hal/rng.c`, 1,178 cycles a call; `tools/check_rng.py` (7 seeds
      x 20,000 numbers agree with glibc 2.39) and a `make test` check. Open: seed width and
      the clock source for seeding, moon phase, Friday 13th, `night()`/`midnight()`.
- [x] T2.10 Speed amendments behind `#ifdef C64` (Jolyon, 2026-11-15: "i love the changes
      behind #ifdef C64 - yes lets make those"): `levl` through a table of column pointers,
      `dist2()` through a table of squares, `isok()` inline; identical results (host build,
      smoke test, the calibration harness's checksums), cycles re-measured.
      — 2026-11-15: done (RAM-PLAN.md): `is_pool`/`is_lava` 2.8x, `mfndpos` 1.4x, `dist2`
      2.1x, `isok` 2.9x faster; all 108 files compile for the C64. Then the object and
      monster grids through column tables too (their macros and `sobj_at()`): `mfndpos` 1.54x.
- [x] T2.11 Far-data experiments: 3-byte far pointers against typed far spaces with 16-bit
      pointers (RAM-PLAN.md, the brainstorm), `mons[]` first; then the far-data ADR.
      — 2026-11-16: `farify.py` + `calibrate.py --far` (RAM-PLAN.md): `mons[]` far costs
      `mfndpos` 4%, `mons[]` and the heap 13%, on a warm cache, without reusing translations;
      typed 16-bit spaces keep the layouts and saves. Next: translation reuse, faults, the ADR.
      — 2026-11-16: ADR-0009 proposed (typed far spaces, identity window for near objects,
      translation at far -> `void *`/`char *`, allocators per space, reuse and pinning).
      — 2026-11-16: compat #72 was zero page, not the optimiser (T1.50): the counting build's
      `main()` had temporaries on the emulator's jiffy clock. Published numbers re-checked
      with the clock off: the same. Then the harness kept within $8F (`setup()`/`touch()` out
      of line, a second call of `mfndpos()`) and re-published
      (`docs/data/speed-far-c72-2026-11-16.txt`): `mfndpos` 12,025, +4% and +13% far, as
      before; with all four types far `mfndpos` itself needs $90. Next: translation reuse,
      faults.
      — 2026-11-16: reuse (`farify.py --expand/--reuse/--reuse-all`, `calibrate.py
      --far-reuse`): all four far 13.4% -> 8.7% (one translation at each single-definition
      variable; `mfndpos`'s own far cost -60%, its zero page back to $88), `mons[]` far 3.7% ->
      3.4%; a list walk (`t_at`) needs a compiler's lazy reuse: about 6% estimated. Faults
      (`nh_trace.c` `NH_TRACE_FAR`, run C): for `mons[]`, `objects[]` and the heap, 36 pages a
      turn (63 at most), CLOCK 64 no faults, 121 ms of translations a turn before reuse. A
      layout rule for ADR-0009: far objects keep to a page (slabs; tables padded, `permonst`
      to 64 bytes). ADR-0009 amended (points 4-6). Next: Jolyon's decision on ADR-0009.
      — 2026-11-16: ADR-0009 accepted (Jolyon: "I've reviewed ADR-0009 and happy to proceed";
      "go ahead with the padding"). Padding done in the C64 build: `struct permonst` 64 bytes,
      `struct objclass` 32 (`static_assert`; Oscar64 accepts a negative array size, compat #75,
      r72): every named field the same, 320 fewer multiply calls, 88 bytes less code, the tables
      6,051 bytes bigger (RAM-PLAN.md). The implementation is T2.12.
- [ ] T2.12 Far data in the compiler, as ADR-0009 decides: a far qualifier on struct types and
      constant tables, translation through the space's page table at each access, reuse and
      pinning, conversions to `void *`/`char *`, allocators per space, the REU page cache and
      its fault handler; `mons[]`, `objects[]` and the heap first. Checked by `farify.py`'s
      checksums, then the game.
      — 2026-11-17: first version on the fork's `feature/far-spaces` (2 commits on the pin,
      `tools/oscar64-upstream/patches/far-spaces/`; RAM-PLAN.md "Built: far spaces"): the
      pragmas, the front end's tags, the late translation pass, `farxlN`/`farxoN`, warning
      2026, built-ins. Autotest 1,626/1,626 with `farspacetest.c`; corpus identical; VICE
      spike with REU faults 9/9 (`run_farspace.py`); the speed harness with the compiler
      translating (`calibrate.py --far-cc`): same checksums, `mfndpos` +3% with `mons[]` far,
      +32% with all four types (every access through a `jsr`). Next: inline hit path, reuse
      with pinning, then the game (`mons[]` first, allocators, the REU image).
      — 2026-11-17: all of port/src with the `mons[]` types far (`NH_FAR_SPACES`, measurement
      only): no warning 2026 in the game's files; +52 KB of code (+4.4%). Reuse first.
      — 2026-11-17: groups within a block, pinned (fork commit 3): VICE 10/10 with a check
      that fails without the pins; harness +2.6% / +30%. Next: groups across blocks.
      — 2026-11-17: groups across blocks (fork commit 4): harness +2.3% / +17%; port/src with
      the `mons[]` types far +49 KB (+4.2%). Next: per-function pin slots (reuse across calls),
      a shorter call sequence; then the game.
      — 2026-11-17: `mons[]`, `objects[]` and `level` in far sections (measurement only,
      `NH_FAR_SPACES`); the 15 game sites warning 2026 found rewritten, `struct rm_s` 8 bytes in
      that build; one harmless warning left; code +6.4%. Next: the whole-game link with them.
      — 2026-11-18: the whole-game link (desktop, `docs/data/wholegame-far-2026-11-18.txt`):
      the three sections place, resident data unplaced 128.6 KB to 73.2 KB, bank checks pass;
      banked code +5.0%, 33 banks overflow (36 KB), `seffects` 16,473 B outgrows a bank.
      `planfix.py`: `--add-banks`, best fit. Next: denser far accesses in the compiler (shorter
      call sequence, per-function pin slots), then repair the plan and link again.
      — 2026-11-18: denser accesses (fork commit 5, dac0840: page form for slotless groups,
      `farxzN` 5-byte calls, `NCIF_ZP_16`): `port/src` +6.4% to +5.4% over near, whole game
      +5.0% to +4.3%, `seffects` 16,374 B. Plan repaired (`bankplan-2026-11-18-far.json`,
      banks 104-105 new, `planfix.py` slack per bank): every banked object places. Next:
      the resident side (47.7 KB code, 73.2 KB data unplaced), reuse across calls.
      — 2026-11-19: the whole game's warnings, first seen (the desktop's log wrapper had
      dropped them): two real cross-bank reads, compat #78 (code inlined into another bank),
      fixed with #77 and warning 2024's detail as pin commits 81-83 (ADR-0007). Plan repaired
      again (`bankplan-2026-11-19-far.json`, 36 moves out of bank 5): every banked object
      places, checks clean (`docs/data/wholegame-far-2026-11-19.txt`). Next: as above.
      — 2026-11-19 (2): the resident side, bank call glue first. Fork commit 6 (c0c33b1): a call
      from a bank goes through a stub in that bank; bankgen.py splits the string trampolines
      (f__tA copies arguments in the calling bank onto a stack it releases, f__xN copies a
      result in the callee's); `vpline`/`vraw_printf` resident (they format `%s` arguments).
      Resident code 65.1 KB -> 29.6 KB; banked code +164 KB, which the repaired plan does not
      yet fit (planfix.py counts no stubs or wrappers). Compat #79 (r76). Codex's review found
      four real defects, all fixed (`tests/spikes/run_bankstr.py`).
      `docs/data/wholegame-far-2026-11-19b.txt`. 2026-11-20: REU minimum 2 MB (ADR-0008);
      smaller wrappers, planfix.py --glue, fork commit 7 (resident glue for seffects' bank):
      every banked object places again (far19, 116 banks), resident code 31.4 KB
      (`bankplan-2026-11-20-far.json`). Next: the resident data (72 KB).
      — 2026-11-20 (2): the resident data (RAM-PLAN.md "the data",
      `docs/data/wholegame-far-2026-11-20.txt`): read-only tables in their readers' bank
      (bankgen.py `bank_data`, `tools/bank/tables.py`); the names of `mons[]` and `obj_descr[]`
      far, read through `NH_MNAME()`/`NH_ONAME()` (`tools/farnames.py`, ADR-0009 amended; the
      host's ring test under AddressSanitizer); fork commit 8 (proxies in the calling banks);
      far space 4 (`rooms`, `gbuf`, `mvitals`) and `obj_descr` with `objects[]`. Resident data
      99.6 -> about 63 KB, code 31.4 -> 25.9 KB. The page cache traced at 8-64 pages: 4 KB costs
      about 125 ms a turn. Next: the cache size into the budget, the vision grids far, the
      hot set and libc out of resident code, then strings.
      — 2026-11-26: the far-spaces series, 22 commits on pin 99
      (`tools/oscar64-upstream/patches/far-spaces/`), builds the C128 game that plays. Left:
      whether and when the series joins the pin. 2026-12-01: its union fix (commit 23) joined
      the pin as 100-101; the series is 23 commits on pin 101, the same compiler sources as
      far32. 2026-12-02: r95, r97 and r98's fixes (the fork's commits 24-26) joined the pin as
      102-107; the series is 23 commits on pin 107, the same compiler sources as far35.
      2026-12-03: upstream's switch cascade fix (r99, the fork's commit 24) joined the pin as
      108-109; the series is 23 commits on pin 109, the same compiler sources as far36.
      2026-12-08: r101-r105's fixes (the fork's commits 24, 25, 27, 29, 30) joined the pin as
      110-119; the series is 25 commits on pin 119, the same compiler sources as far43.
      Then r100's fix joined as 120-122 (a branch in `__asm` takes its block's own label, a
      test, upstream's error line); the series replayed on pin 122 (far45) is unchanged, and
      fc87, linked with it, is byte-identical to fc85.
      2026-12-12: r109's and r107's fixes (compat #119, #117) joined the pin as 123-126; the
      series is 26 commits on pin 126 (far48: far47's compiler sources plus r107's fix); fc94,
      linked with it, is byte-identical to fc93.
- [ ] T2.13 The C128 platform (ADR-0003, amendment of 2026-11-21: the whole game runs first on
      a C128 + Magic Desk 128 + REU in x128, the C64 build kept working): a `-tm=c128` build of
      the banked game with its banks on a Magic Desk 128 image (16 KB at `$8000`, `$DE00`) and
      the REU; the VDC for the 80 columns; the keyboard; 2 MHz; `make test` cases for it.
      Evidence so far: `tests/spikes/c128.c`, `c128ef.c` (HARDWARE.md). 2026-11-21: bank calls
      on a C128, `bankreu128.c` 14/14 (`tools/bank/c128_images.py`); `bankgen.py`/`build_c64.py
      --target c128`; the far36 plan links for the C128, every bank placed, 18.6 KB of resident
      data over 36.6 KB of regions (`docs/data/wholegame-c128-2026-11-21.txt`). Far characters
      laid out for the C128 (ADR-0010): the character space in RAM bank 1 at `$C100-$FBFF`,
      under bank 0's code; `tests/spikes/farchar128.c` 7/7; the speed of `doname()` and of a
      message (`tools/measure/speed/fcbytes.py`, `docs/data/farchar-checks-2026-11-21.txt`):
      about 3 ms and 2 ms more at 1 MHz. Built the same night: far characters in the far fork
      (commit 11, `autotest/farcharstest.c` 15/15), the far runtime `tools/bank/farrt.py`
      (REU paging for every space; `tests/spikes/farrt128.c` 7/7 in x128,
      `docs/data/farrt-c128-2026-11-21.txt`), `build_c64.py --far-chars`; and an upstream
      miscompile of list walks (COMPAT row 81, r78), fixed in the fork's commit 12. Next: the
      C128 whole-game link with far characters on the desktop; the pin fix (Jolyon); the farxz
      form's lost carry; the I/O out by default (+4 KB), `$0400-$1BFF` (+6 KB).
      2026-11-22: the C128 hardware layer for Phase 0's demo, `make prg128`: `src/hal/vdc80.c`
      (screen80.h on the VDC, the project's font doubled, `tools/mkfont4x8.py --vdc`),
      `src/hal/sys128.c` (no KERNAL: keys from its buffer, which VICE feeds, and from the
      matrix), `reuprobe.c` shared; `make test` 6/6 with the new `c128-reu512` case (x128).
      Then: the fork's commit 13 (farxzN's lost carry, fixed); `build_c64.py --far-runtime`
      (`farrt.py --from-headers`) and `--io-out` (`bankgen.py --io-out`, bankreu128 -dIO_OUT
      14/14; frames in `$0B00-$1AFF`); `build/bank-c128-fc` generated for the desktop.
      2026-11-22 (later): the C128 link with far characters, 617 objects unplaced
      (`docs/data/wholegame-c128-fc-2026-11-22.txt`); then the resident side fitted step by
      step (`bankgen.py`: the code regions above the window first, the glue's buffers at
      `$0400-$0AFF` and `$1B00-$1BFF`, a plan's `char_space`; planfix for C128 sizes;
      resident functions called from one bank moved into it), in
      `docs/data/wholegame-c128-fit-2026-11-22.txt`. 2026-11-22 (night): more near data far
      (option tables, grownups, doors, artilist, shtypes), the plan repaired (planfix, REU banks
      added, warmplan: 11 REU copies a key), readobjnam() split: fc13 links, every object
      placed (heap 1,144 B, 4 KB stack). First boot in x128 stops at once (BRK near `$0007`).
      Next: that crash, then the boot.
      — 2026-11-23: the first level plays (9c127a4). 2026-11-24: saves, restores, level
      changes (78f6511). 2026-11-25: the VDC's text no longer black on black (r92, fc49).
      2026-11-26: the keypad, ESC, HELP and a joystick in port 2 (fc50). 2026-11-27: 2 MHz,
      each REU DMA at 1 MHz (fc51; self-test check 10; `docs/data/speed-c128-2026-11-27.txt`):
      the first level 1.3 times as fast, the same replay to Dlvl 2. Then fc52: the port's own
      code on cartridge banks (a ring of the C128's bank loads, `bankgen.py --load-log` and
      `tools/measure/trace/loadlog.py`, showed the RAM disk's two REU banks made 77% of them;
      `docs/data/loads-c128fc51d-2026-11-27.txt`): start-up 2.6 s, the first level 29.0 s.
      fc53: the save path and small hot callees as well: 1.9 s, 24.5 s, the Dlvl 2 replay
      408 s (653 on fc50). The plan's "cartridge" list (bankgen.py refuses a plan that puts
      it in the REU; planfix.py and warmplan.py leave it on the cartridge) keeps the host
      profile's blind spot from undoing this. The near heap peaks at 2,344 or more of 2,808
      bytes (`docs/data/heap-c128-2026-11-27.txt`). Left: the loads in play, the near heap's
      margin, a `make test` case for the whole game, the stick on real hardware.
- [x] T2.14 The heap far (ADR-0009 point 7: "`mons[]`, `objects[]` and the heap first"). The
      C128's fc3 link leaves the resident side 2 KB over with no heap, and the near heap peaks
      at 11-24 KB in C64 bytes in host games (`docs/data/heap-peak-2026-11-22.txt`: up to 201
      monsters, 175 objects; a shopkeeper's block is 2,378 B). Monsters and their extensions
      in far space 7, objects in far space 8 (`c64conf.h`, `NH_FAR_HEAP`); allocators per
      space; names in the blocks (`NAME()`, `ONAME()`) read through a copy, as `NH_MNAME()`
      does; `struct bill_x` and `struct fakecorridor` padded so that no entry crosses a page;
      what stays near (windows, message history, quest index, about 3 KB). 2026-11-22: the
      spaces declared for measurement (`far_meas.c` spaces 7-8; `measure_oscar64.py` now
      gives `mkstubs.py` the `MEASURE_DEFS`): 202 warnings 2026, 72 of them harmless
      (`docs/data/farheap-warnings-2026-11-22.txt`). 2026-11-22 (later): built, under
      `NH_FAR_HEAP` (host code unchanged at every site): `sys/c64/c64heap.c` (slabs of
      8-byte classes, larger blocks on whole pages), names through a ring of copies and
      setters, block copies and file transfers a byte at a time (`nh_farmove()`,
      `nh_farbwrite7/8`), the corpse's monster through a near copy, list walks without
      pointers into far blocks, `askchain()`'s proxy, the shopkeeper's strings and the
      extensions' d_levels; `bill_x` and `fakecorridor` padded (static_assert);
      `build_c64.py --far-heap`. Linked in fc13 (T2.13); the quest index far too. Its
      translations grew banked code by about 60 KB (more banks).
      — 2026-11-26: done. Monsters and objects in far spaces 7 and 8, the menu items and the
      message history too (2026-11-24); fc50's near heap has 1,240 of 2,828 bytes free.
- [ ] T2.15 The near heap's peaks, and the special levels (found 2026-11-27). The C128's
      near heap is 2.8 KB, and a failed malloc() is a panic. Measured with
      `tools/measure/trace/loadlog.py record` (it walks Oscar64's free list) and a block
      dump: at rest about 1.5 KB in use, 950 B of it the special levels' and branches' lists
      (`docs/data/heap-c128-2026-11-27.txt`). Found: the long help text ("?", "a") panicked
      (a tty text window keeps its page's lines on the heap); the Oracle's level panicked
      ("cannot get 14 bytes", loading its description). Fixed in fc57: text and menu
      window lines on the far heap (wintty.c, as the menu items and message history were);
      the special levels' and branches' lists on the far heap (`dungeon.h` NH_DGNALLOC,
      far space 8, near copies wherever a d_level or a name was handed on). fc57: at least
      2,036 of 2,768 bytes free over a new game; the whole help file pages through; the
      Oracle (9) and Dlvl 18 load, with 2,100 bytes free at rest. Also: raw prints (the
      panic's lines) each on a row of their own (`video.c` xputline).
      2026-11-28: Medusa's level (24), the first maze-type special level reached, failed
      three ways (a panic, "reading special level with ysize too large"; a `BRK`; MMU in the
      ROMs). Two bugs, found with a canary on `nhio`'s code polled through the monitor, the
      load ring and the listing: (1) compat #100, Oscar64 specialised `nh_farfill4()` for its
      one call (`Map`, 1,680 bytes of far space 4) into a block fill translated once, which
      cleared the RAM after Map's first cache frame (the far runtime, the bank call routine);
      `decl.c`'s far fills now go a page at a time (fc58). (2) `c64scanf.c` called Oscar64's
      own `fgetc()`, which reads through the KERNAL and so maps the C128's ROMs over the game:
      the first `fscanf()` of a file (`tt_oname()`, naming Medusa's statues from the record
      file) crashed; it uses the file layer's `nh_fgetc()` now (fc59), and the heap gained
      176 bytes with Oscar64's I/O gone. fc59: Medusa's level loads (2,308 bytes free).
      2026-11-29: the castle's panic (class 'a') was compat #101 (r93): Oscar64 drops a signed
      char's sign in `tab[-(c + 1)]`, so `robjects[]` was read 255 bytes early; `sp_lev.c`'s
      six such indexes (objects, places, monster classes, alignments) use `tab[-1 - c]` (fc61).
      Minetown then ran the near heap out ("cannot get 11 bytes" in `minetn-1.lev`, nothing
      free, 1,664 bytes of it the level's sixteen rooms): `sp_lev.c`'s rooms are filled near
      and kept on the far heap (space 8, fc62). fc62 in x128, wizard-mode teleports: the castle
      (26), the Valley (27), Sokoban's first level (9) and Minetown (7: 2,372 bytes free at
      rest; watchmen, gnomes, doors) load. Also: the game's end no longer drops into the
      monitor (`nethack_exit()`: the score list, a key, the KERNAL's reset; fc60). Open: a
      panic in wizard mode writes an error save first, and after the heap ran out that save
      reset the machine. Then the wizard-mode level menu on fc62 repeated letters and left out the
      Mines' stair: compat #102 (r94). A call through `windowprocs.win_add_menu` did not count
      `tty_add_menu()` as a callee, because Oscar64 compares two files' copies of a union by
      identity (#83). So `tty_add_menu()`'s own call overwrote `print_branch()`'s `lchoices`
      parameter, and every `add_menu()` caller was exposed. Fixed in the far-spaces fork,
      commit 23 (far32); commit 24's `OSCAR64_PTRCALLS` lists the whole game's 852 calls
      through pointers: none reaches no function, and each reaches its tty function. fc63
      (fc62's sources and plan, far32): the menu is as on Linux, and the Mines' end (13), the
      Valkyrie quest's home ("Home 1"), Fort Ludios (21), Vlad's Tower (35), the Plane of Earth
      and the Astral Plane load, with 2,188-2,364 bytes of the near heap free.
      2026-12-01, fc63, a Tourist teleported to Minetown (Bazaar Town, minetn-7): Izchak's
      lighting store greets her ("Aloha, shopper!"), prices 4 candles at 68 zorkmids, takes 68
      gold for them ($920 -> $852) and buys one back for 3 ($855). On the way, monkeys stole
      items and a watchman in the way asked "Really attack the watchman?".
      The same day, a save and restore inside the shop: 7 candles picked up unpaid ("You owe
      Izchak 107 zorkmids"), `S` there, VICE quit; a new run from the build's REU with only
      the save carried over (save/1shopper, 26,922 bytes) restored her in the shop with the
      same bill, and `p` paid it ($920 -> $813, "Thank you for shopping in Izchak's lighting
      store!").
      The panic path (fc63 and fc64, wizard mode by the monitor): `#panic` gives "Oops...",
      "Suddenly, the dungeon collapses.", the message and "Press a key to reset the C128.",
      with the error save (`save/NAME.e`) and `paniclog` written on the RAM disk. A panic
      within a panic went to `NH_abort()`, Oscar64's `abort()`: `exit(-1)`, which on the C128
      returns into whatever started the program (the monitor, as #quit did before fc60).
      fc61's reset at Minetown's out-of-heap panic is not reproducible since fc62; this is
      its likely way out. `end.c`: on the C64 port `NH_abort()` is `nethack_exit()`. fc64,
      with that path forced (panic's guard patched in RAM): "Press a key to reset the C128.",
      then BASIC. Also found: the wizard-mode commands (`#panic` and nine others) were never
      found by name on the C128. `cmd.c`'s `debug_extcmdlist` was a bank's read-only table
      (bank_data) whose entries `add_debug_extended_commands()` copies whole into the near
      `extcmdlist`, their names pointers to literals in that bank. bankgen leaves near (far
      default) a struct table an element of which is copied whole ("element copied"; only
      this table in the plan). fc64: `#panic` by name; near heap at the first level 2,340
      bytes free (fc63: 2,332); 852 pointer calls, none reaching nothing.
      2026-12-01, the C128 against the reference (ADR-0011, `tools/parity/`): the host build
      with clang (left-to-right arguments, as Oscar64) and the C64's clock plays the same game
      for the same keys. A bot game's keys typed into fc64: 222 commands to a death on Dlvl 1
      and 88 to a death on Dlvl 2, every screen and the generator's state the same. A third
      parted at command 70 by one draw: `trap.c` records a trap type with `1 << (tt-1)`, an
      `int` 1, so a C64 monster never learns types 17-22 (ADR-0011, accepted 2026-12-02:
      `1L`, the reference's behaviour). Found with a stopping checkpoint on `lrand48`'s stub (`tools/parity/brk.py`)
      and gdb on the host.
      2026-12-02: a wizard-mode bot game, 2,001 commands to Dlvl 18 (`host.py --descend`),
      parted at command 136 on fc64: killing a lichen took the host to experience level 2, not
      the C128. `newuexp()` returned $0202732f for levels 0-9, so no level was ever gained on
      the C128: an Oscar64 bug at -Os (r95, compat #103), fixed in the far-spaces fork's commit
      24 (far33: `make check` 1,791 emulations all 0; corpus 1,251 of 1,254 identical, the three
      the fix, all passing). fc65 (fc64 with far33): the same 720 commands as the host, to Dlvl 6
      and experience level 5; command 721, the level teleport to Dlvl 7, draws 2,419 numbers
      to the host's 2,477: the C128's random engravings were never rumors. The port's
      `ftell()` came back right in its low byte only (67 as $00050043), so the rumors file's
      offsets were wrong and every read missed: an Oscar64 bug at -O1 and up, a result's store
      moved above reads still made through the same register (r97, compat #105), fixed in the
      fork's commit 25 (far34: `make check` 1,801 emulations all 0; corpus 1,256 of 1,259
      identical, the three the new test). fc66 = fc65 linked with far34: the host's game to
      command 1,203 (Dlvl 12, Exp:6). Then "The forest centaur puts on a food ration.": a
      `switch` on a `long` compared its cases in 16 bits, so `m_dowear_type()`'s amulet case
      (0x10000) never matched (r98, compat #106); fixed in the fork's commit 26 (far35: `make
      check` 1,811 emulations all 0; corpus 1,259 of 1,264 identical, the five the new test).
      fc67 = fc66 linked with far35: the host's game to command 1,283 (Dlvl 12, Exp:7). At
      1,284 the hero dies and the bot's ESC answers "Die?"; after it the host's owlbear hugged
      (7 draws) and the C128's did not (3), and from there the draws were shifted: a scorpion's
      sting poisoned on the C128 only. Not the harness: on the C128 `mattacku()` had no
      `AT_HUGS` case at all. The native code generator's `CompressSwitchCascade()` merged
      "up to 6" (`AT_CLAW` to `AT_STNG`) and "exactly 7" into one compare (r99, compat #107):
      every compiler we have, fixed upstream in 322d7d4 (found by bisecting upstream on a small
      test). The fork's commit 24 takes that fix (far36: `make check` 1,821 emulations all 0;
      corpus 1,288 of 1,304 identical, the others the new test and `sscanf()`'s switch, 6 bytes
      shorter and right). Also found: r96 (compat #104), bytecode -O2 cuts a `long` product to
      16 bits; not used by the game.
      2026-12-02/03: ADR-0011 accepted, `trap.c` fixed: fc68 = fc67 with it. fc68 plays the
      seed-2 game (89 commands, to the end; it had parted at command 70) and a new seed-3 game
      (209 commands, to the end) as the host does. fc69 = fc68 linked with far36: the whole
      2,001-command wizard-mode game, to Dlvl 18 and Exp:8, the same screens and generator
      state as the host's, and a new seed-11 one (2,001 commands to Dlvl 18; on fc68 it had
      parted at 1,290, the same missing hug).
      2026-12-03/04: eight normal (not wizard-mode) games, seeds 4-6, 8-10, 12 and 14, 222 to
      667 commands each, 3,967 in all, play to the bot's death as on the host (fc69; seed 5 and
      the seed-7 wizard game again on fc70). A 4,001-command wizard-mode game (seed 13,
      `--descend 100`, down to Dlvl 35) matched to command 1,607; at 1,608 the hero fell into
      the water on Medusa's level and the C128 hit a BRK at the start of `water_damage()`.
      REU page 0, the first page of bank 64 where it starts, had been overwritten at start-up:
      the far runtime's fault handler had an `__asm` label `free`, NetHack declares `free()`,
      and Oscar64 assembled `beq free` as a branch to the next instruction (r100, compat #108),
      so every free frame's first use was written back as space 0, page 0. Found with VICE
      tracepoints on the REU's command register (`-moncommands`); the label is `vacant` (fc70:
      no stash to REU bank 0, page 0 intact). fc70 plays that game past the drowning to
      command 1,700; at 1,701 a level teleport to Dlvl 23, a filler maze, ends in "mazexy:
      can't find a place!" after the host's first 404 draws of the level.
      `tools/parity/replay.py`: `--patch ADDR:HEX` for traps, and one REU copy per VICE_PORT.
      The first random maze a C128 game made. Two causes. (1) `mkmaze.c`'s `move()`: an
      `int` incremented through a pointer in each case of a switch got its high byte from its
      low byte (r101, compat #109; upstream's bb4ee04, bisected), so `walkfrom()` carved
      nothing; the far fork's commit 24 takes upstream's fix (far37: `make check` 1,831
      emulations all 0; corpus 1,291 of 1,324 identical, the rest library code at -O3, 27
      bytes smaller in all, and the new test). (2) With that fixed, the recursive `walkfrom()`,
      one call per maze cell through a bank call each, overflowed the 6502's stack (the C128
      in its monitor, SP $08). MICRO's iterative version carves a different maze (a host build
      with it parts from the host's game at command 1,716, its maze's walls differ), so the
      port has its own (`NH_ITERATIVE_MAZEWALK`, c64conf.h): the recursive one step for step.
      A host build with it plays the 4,001-command game and a 2,665-command one to Dlvl 47
      exactly as the host does. fc73 (far37, plan fc72: `walkfrom` to bank 153) plays the
      4,001-command game through the mazes of Dlvl 23-25 to command 2,000; at 2,001 the
      castle (Dlvl 26) has the same draws but some of its maze walls are stone on the C128.
      fc71 plays w3 (2,001), n12 and n4 as before.
      2026-12-04, the castle: `load_maze()`'s `y % 2` shifted the register that still held
      `y`, so odd columns were written in row y/2 and 113 walls were stone (r102, compat #110:
      `CheckCrossBlockZPFlood()` took a read-modify-write for a copy's last use; upstream main
      has the same code). The far fork's commit 25 refuses it (far38), a candidate for the pin
      (TO-DECIDE). fc74 (far38) builds the castle as the host does and plays on to command
      2,100; at 2,101, a level teleport into the Valley, the generator parted from the host.
      Every irregular room had been its first square: far globals were missing from a
      procedure's summary of what it changes, so `sp_lev.c` carried `min_rx` ... over
      `flood_fill_rm()` (compat #111, far-spaces fork only; commit 26, far39,
      `autotest/farglobalcalltest.c`: `make check` 1,846 emulations all 0, no new failures;
      corpus 1,335 of 1,338 identical, the rest the new test). fc75 (far39, plan fc75: `dosit`
      to bank 175, bank 119 overflowed) then filled the Valley's graveyards as the host does,
      and a grave's epitaph ran the near heap out ("Memory allocation failure; cannot get 80
      bytes" from `make_engr_at()`; the C128 reset after the panic). The engravings now live
      on the far heap (`engrave.h`, the text read and written through near copies in
      `engrave.c`). fc76 (plan fc76: the two copy helpers in bank 4, `addupbill` to bank 5,
      bank 2 overflowed) garbled a trap niche's engraving at command 750: a call from another
      bank copies a `char *` argument that points into the bank window out of it first (the
      trampolines' care for the banks' literals), and the far text's address was such an
      argument; it goes as an `unsigned` now (fc77). fc77, with the engravings in space 8
      beside the objects, panicked making the castle's kelp ("Object space full; cannot get
      48 bytes"): its storerooms and garrison had filled all 128 pages of space 8, while the
      monsters' space 7 had 93 free; the generator had matched the host's for all 4,516
      draws up to the panic. The engravings went to space 7 (fc78).
      `tools/parity/drawlist.py` names the callers of draws made through a bank's own stub;
      `brk.py` honours `VICE_PORT`. fc78 plays n4-n14 to their ends and w1 and w3 through
      2,001 commands as the host does, and w4 through 2,972 commands, past the castle and the
      Valley to Dlvl 35. At 2,973 a spellcaster out of sight summons nasties on the host and
      not on the C128: `castmu()`'s `rn2(18)` gives `MGC_SUMMON_MONS` on both, and the C128's
      `spell_would_be_useless()` says yes. 2026-12-05: it could not see the hero across a
      tunnel an umber hulk had dug, because `mdig_tunnel()` had passed `unblock_point()`
      (y, y): at -Os the compiler made the copy of x and y two bytes down the zero page a
      loop that copies the last byte first (r103, compat #112; upstream main too). Found with
      the vision tables read from the C128's RAM and REU (`brk.py`'s `BRK_HOLD`, `common.py`'s
      `REU_WRITE`). The far fork's commit 27 makes no loop of an overlapping copy (far40,
      `autotest/blockcopyoverlaptest.c`: `make check` all 0; corpus 1,343 of 1,348
      identical, the rest the new test, r103 and three cautious copies at -Os); TO-DECIDE:
      into the pin. fc79 (far40) passed 2,973
      and panicked at 3,607 killing a gnome zombie on Dlvl 9: "Object space full; cannot get
      128 bytes", its corpse with the monster's traits. Space 8's tables, read from RAM: every
      page given to a size class, ten classes holding free blocks, none for 128 bytes. The far
      heap now gives a class's pages back when all their blocks are free and the space runs
      out (`c64heap.c`: a byte a page, in space 7's first page; freed large blocks back to the
      same table, no list of runs to lose pages from; a double free panics). Tested on the
      host first (fill with 48-byte blocks, free, refill with 128; 400,000 random calls a
      space, no overlap). fc80 (far40, plan fc80: `dosave0` to bank 174, bank 48 overflowed)
      plays all 4,001 commands of w4 as the host does (6,751 s), and n4-n14, w1 and w3 as
      before.
      `host.py --role` records other roles: r1 (gnome Wizard, to Mines' End), r2 (Samurai,
      to Dlvl 35), r3 (dwarf Archeologist, to Dlvl 15), 3,000 commands each.
      2026-12-06: w5 on fc80 parted at 1,516 (a vampire's potion of healing added to a page
      already faulted out: a far translation moved above calls, compat #113, far41); r2 at
      2,206 (a rolling boulder with 256 squares to go: `MoveStoreYUp()` put a store above the
      call that read it, upstream's 6b9d95d backported, r104, compat #114, far42, fc82); r2 at
      2,519 (a horned devil's `pctload` overflowed a 16-bit `int`: `monmove.c` multiplies by
      `100L`, ADR-0011, fc83). fc83 plays all 3,001 commands of r2 and of r3 as the host does.
      w5 matches to 2,610; at 2,611 space 7 is full ("Monster space full", Dlvl 47, 362
      blocks in its 127 pages; the host's level held 344 monsters, then 353): ADR-0012
      proposes no new monster when the space is full (TO-DECIDE). r1 (gnome Wizard) parted at
      command 0: the hero's attributes were the role's bases and the race added no hit points
      or energy. `races[]` is in far space 4 with 52-byte entries, and the gnome's crossed a
      page ($FDF4-$FE27), which `role_init()`'s copy of an entry reads through one
      translation. `struct Race` is now 64 bytes and `races[]` and `urace` aligned to it; the
      5-byte `struct spell_s` 8 (`dovspell()` swaps whole entries of `spl_book[]`, entry 25
      crossed a page): fc84. The other tables in space 4 keep each entry to a page (the
      map's arrays are of bytes; `rndmonst_state`, one 329-byte struct, is read a byte at a
      time).
      2026-12-07: fc84 on the set: r1 parted at 2,997 (a unicorn left an aquamarine alone)
      and w5 at 2,533 (a storm giant left a boulder alone; fc83's `100L` made its `pctload`
      right, which showed it). Both were giants' gems made as scrolls and spellbooks with the
      same number of draws: `rnd_class()`'s second loop started at 304, not 391, because
      `ReplaceFinalZeroPageUse()` put a shift's copy of the loop counter in the counter's own
      register, judged on liveness from before its other replacements (r105, compat #115).
      Found by walking the floor objects and the giant's inventory with checkpoints. The
      far-spaces fork's commit 30 fixes it (far43, built locally: the compiler's 1,866 test
      runs the same before and after, `autotest/paramloopshifttest.c` new); the C64
      configuration's code does not change. `brk.py --watch` (store watchpoints).
      fc85 (fc84 linked with far43): r1 matches all 3,001 commands; w5 matches to 2,610 and
      stops at 2,611 as before (space 7 full, ADR-0012). The rest of the set on fc85: r2 and
      r3 match all 3,001 commands, w4 all 4,001, w1 and w3 all 2,001; n4, n5, n6, n8, n9,
      n10, n12 and n14 match to where the host's game ends.
      2026-12-08: ADR-0012 accepted (Jolyon: option 1 now, option 5 to follow) and option 1
      built: `nh_montry()` (`c64heap.c`) returns 0 where `nh_monalloc()` panics, and
      `makemon()`, `clone_mon()`, `cloneu()`, `m_initgrp()`, `tamedog()`,
      `christen_monst()`, `get_mtraits()`/`montraits()` and `make_engr_at()` go on without
      the monster or engraving. fc89 (far45, the pin with 120-122 plus the far series): w5
      plays all 434 chunks of commands 2,611-2,664 with no panic (the random numbers part
      from 2,611, as they must; a confused level teleport at 2,641 lands on Dlvl 2, the
      host's on 38); r1 matches all 3,001 commands. The C64 configuration's code +64 bytes.
      2026-12-09: option 5 scoped and deferred (Jolyon) to the C64 squeeze: a ninth far
      space needs the compiler fork changed (spaces 1-8 only), and it buys mostly a
      shopkeeper's ten pages (ADR-0012).
      2026-12-09/10: shops and the quest, two scripted wizard-mode games
      (`tools/parity/README.md`; `host.py` gains `--bot-after`, `--shop` and
      `--yes-after`). s1: a Tourist teleported to Minetown (Dlvl 8) and into Lahinch's rare
      books buys a scroll for 533 ($946 -> $413), sells it back for 100, then the bot runs
      up and pays bills of 6 and 336; 1,007 commands. q1: a Tourist at experience level 14
      teleported to the quest's home beside the leader, who gives her the quest (wizard
      mode's alignment "adjust?"), then down to Home 2; 1,506 commands. Wizard mode's ^T
      could not be typed into the C128: `tools/vice.py` feeds the KERNAL's key buffer, whose
      PETSCII 20 the HAL reads as DEL, so INST (148) is ^T there now (`src/hal/sys128.c`,
      a self-test in `src/main.c`; the game's own matrix scan gives CTRL-T as before). fc90
      (fc89 with that, far45): s1 and q1 match the host for every command, as does r2
      (3,001).
      Next: the C64 squeeze's plan (ADR-0003), or more of T2.15's ground if Jolyon wants it:
      a longer quest (the locate and goal levels), the castle's wand, Vlad's, the endgame.
      2026-12-10: the squeeze's plan written for Jolyon (`docs/C64-SQUEEZE-PLAN.md`,
      TO-DECIDE); a bot for longer games proposed (BotHack against the host build, its games
      replayed on the C128; TO-DECIDE). A video of n5 played on fc90 at real speed
      (`tools/parity/record.py`): all 666 commands to the hero's death, the generator's state
      before the last command the host's; a plain move answers in about 0.43 s (the median),
      character creation and Dlvl 1 take 30 s, a new level up to 30 s; 21.5 minutes in all.
      2026-12-11/12 (Jolyon: "go ahead with squeeze steps 1 and 2, and try BotHack"):
      - The C64 squeeze, steps 1-2 (`docs/C64-SQUEEZE-PLAN.md`): the memory-map spike passes
        (`tests/spikes/c64map.c`); the whole game linked for the C64 (`build_c64.py --hal
        c64`), 16,699 bytes short unsqueezed, 11,950 with L1 (the screen's data under the I/O,
        `src/hal/screen80.c`, by Codex and corrected) and L4 (8 frames). L3 worth about 0.4 KB;
        L6: `nh_args` peaks at 488 of 1,024 bytes in n5, 52 in s1, 102 in q1.
      - Compiler: compat #116-#118 (r106-r108: volatile accesses dropped or reordered; a value
        kept in A across a call to an `__asm` function; a pointer used in `__asm` split), fixes
        written and reviewed, a pin addition for Jolyon (TO-DECIDE).
      - BotHack plays on the host build (12 bot-side patches, none to the game; its keys logged
        and replayed exactly on the host). Its first game replayed on fc90 matched the host for
        1,295 commands (`replay.py --symbols`), then found two C128 display faults no
        comparison game had reached: a top-line message longer than a row ran on along row 0
        (`port/sys/c64/video.c`'s `xputc('\n')` moved nothing), and the `O` menu listed 17
        window-port options the host hides: compat #119 (r109), an upstream optimiser bug
        (a caller's parameter shares a callee's slot although the callee changes it; the
        far-characters `strcmp()` writes its parameters), in the pin too, up to 314 sites in
        fc90. Fixed in the far fork (far46, far47 after Codex's review; patches 0026-0027).
        fc91 (fc90's plan, the `video.c` fix, far46; the RAM disk taken from fc90's REU
        image): n4 matches the host to its end, and b1 now matches past its options entry
        (typed with the host's keys) and past command 1,295. fc92 (far47; 13 banks differ
        from fc91): s1, q1, r1, r2 and r3 match every command, n4-n14 to where the host's
        games end, w5 to 2,610 (ADR-0012's full monster space at 2,611, as before); b1 to
        2,991. At 2,992 a shopkeeper's name: "Massis'" on the host, "Gheel's" on the C128,
        the generator's state the same. `shknam.c` divides the game's start time by 257 into
        an `int`, which a 16-bit `int` wraps; `shk.c` (unidentified glass prices) and
        `read.c` (a worn T-shirt) cut the same clock to 16 bits. All three made `long`
        (ADR-0011's Done). fc93 (fc92 with them): b1 matches all 19,744 commands to the
        game's end (the bot's Valkyrie, fainting with hunger, died on Dlvl 3 after 4,359
        moves; `replay.py` now counts the C128's reset prompt where the host's program exits
        as the end); s1, q1, r1, r2 and r3
        match every command, n4-n14 to their ends, w5 to 2,610.
      - Squeeze step 3 started (Jolyon, 2026-12-12: "Happy to follow your recommendations"):
        the inventory of sq2's near memory (`docs/C64-SQUEEZE-PLAN.md`); Codex traced the 35
        resident trampolines; sq3 gives bank 108 its callers' string wrappers (bankgen's
        `glue_wrappers`), 10,644 bytes short (11,950 before).
        Codex generated sq4 (ten more resident bodies, 608 B in sq3's map), checked the
        changed files individually with far48 and compared the C128 sources with fc93.
        sq4 linked: 10,090 bytes short (554 B net). r110 (Codex): a cast string literal's
        address lost in a folded result; not in the game's code.
        Codex generated sq5 with `shared_trampolines` for all 13 remaining entries.
        The changed files compile individually with far48. The reduced VICE test passes
        14/14 with both wrapper forms. Repros r111-r113 cover nested dispatch, a saved
        global and the argument stack's overflow path. sq5 linked: 9,224 bytes short (866 B net).
        - [x] 2026-12-12 Codex generated sq6, moving the object name ring, cold tables and
          eight resident functions (5,483 B gross in sq5). Individual far48 compiles passed,
          as did a reduced VICE test of the ring. Four shared sources change on the C128.
        - [x] sq6 linked (far48): about 3,800 bytes short (3,754-3,827: gap.py now counts what
          moved out of near RAM as unplaced, so the count takes names absent from the whole
          map; on sq5 it gives 9,297 against gap.py's 9,224). `bufs` at $C700-$D2FF in the
          character space, which ends at $FC00 now. The same banks past $C000.
        - [x] Near heap low-water marks (`NH_HEAPWATCH`, fc96h, 2,808-byte heap, all 15
          games to their ends): r2 416 bytes free (largest free block 320), w5 420 (368),
          r1 592 (456), q1 (the quest's home level) 624 (368); s1 1,528, r3 1,596, the
          n-series 1,736-1,844, b1 1,912. The heap cannot shrink: the 1-2 KB lever is gone.
        - [x] 2026-12-13 Codex generated sq7 for the C64 and the fc80 plan for the C128.
          The C64 targets 4,869 B gross from character buffers, numeric conversion,
          dungeons, nine tables and 13 functions. The reduced cartridge passed in x64sc.
        - [x] 2026-12-14 sq7 linked short by one 7-byte stub: bank 56 (level creation) full,
          `makelevel` and `mktrap` 79 B larger reading the far `dungeons`. sq7b (`mineralize`
          to bank 54): bank 22 full, the quest pager 240 B larger. sq7c (`getbones` to bank
          50) **links: exit 0, 555 warnings, 13.7 GB peak**. Near: code to $D000, BSS to
          $4FA4, glue to $53A4, the low section $5400-$5FFF, the heap $6000-$6FFF (4 KB),
          the stack's static frames from $7D51. 4,856 B left near RAM against sq6.
          Five banks have under 120 bytes free (29, 63, 4, 2, 8).
        - [x] fc98 (the C128 with sq7's shared sources) links: exit 0, 549 warnings.
        - [x] fc98 replays: stopped after 30 minutes in favour of fc99, which has sq7 and the
          alignment fix both (fc98's build kept for a bisection).
        - [x] 2026-12-14 Codex, step 4 first light. `tools/bank/c64_images.py` and
          a monitor load in x64sc brought sq7c to the title and Dlvl 1 twice. Agent the
          Valkyrie walked five steps, picked up 28 gold pieces and opened inventory.
          [Screens and link handoff](sessions/2026-12-14-codex.md). The intermittent
          C128 speed self-test lost its timing loop (r114, compat #124), now in assembler.
        - [x] 2026-12-14 sq7d links (exit 0, 555 warnings) and fc99, the C128 with the same
          five source changes, too (exit 0, 549). sq7d in x64sc: the role, race, gender and
          alignment menus read right (a human Priestess, female, neutral), Dlvl 1, and ^X's
          attributes give her gender, alignment and gods.
        - [x] fc99 replays (2026-12-14, x128): s1, q1, r1-r3 all commands, the n-series to
          the host's end, w5 to 2,610 and b1 to the end of the game (19,744 commands), as fc93.
        - [x] 2026-12-14 Codex added C64 boot, symbols, keyboard wait and shadow to
          `tools/parity/replay.py`. sq7d's first s1 difference is command 1, the wizard
          level menu (r115, compat #125). [Screens and trace](data/c64-sq7d-s1-2026-12-14.md).
        - [x] 2026-12-14 Codex generated sq7e. One near object for all 13 shared entries
          and adapters (r115). All passed in a reduced x64sc test. C128 output matches fc99
          apart from the generation path comment.
        - [x] sq7e (with INST as ^T on the C64) links: exit 0, 555 warnings. **s1 matches
          the host for all 1,007 commands on the C64** (2026-12-14, x64sc, 5,817 s), the
          first comparison game on it.
        - [x] The rest of the comparison set on sq7e (closed by sq7g below). So far (x64sc): q1, r1, r2 and r3 all
          commands; n4, n5, n6, n8, n9, n10, n12 and n14 to the host's end, at the same
          commands as on the C128. **w5 parts at command 2,582** (Dlvl 47, the hero at 1 HP
          dies on the C64, not on the host), 29 commands before the C128's full monster
          space: a C64-only difference, being traced. b1 still to run.
          — 2026-12-15: traced to the compiler (compat #126, r116). Oscar64 inlined
          `m_monnam__b5()` into its result wrapper and read `mtmp` from the stack pointer
          after the inlined call's frame push had moved it, so `x_monnam()` got a stale
          word; `priestname()` then read a code byte as the god's alignment ("unknown
          alignment", "Program in disorder") as the minion priest of Moloch killed the hero.
          The C128's stale word happened to be harmless. Fixed in the far fork's far49
          with two more Codex found in review (#127, r117; #128, r118). Closed by sq7g below.
        - [x] 2026-12-15 far49 (far48 plus fork commits 27-30, patches 0027-0030): 1,906
          autotests pass. sq7g (sq7f linked with it, exit 0) and fc100 (fc99 likewise, exit
          0); the diagnostic names the same three functions in both (`doputon`,
          `m_monnam__x5`, `makelevel`), no argument permutations. **w5 on the C64 (sq7g)
          now matches the host to command 2,610** and stops at 2,611 in the same generator
          state as the C128 (ADR-0012's full monster space).
        - [x] fc100 replays (x128): s1, q1, r1, r2, r3 all commands; the n-series to the
          host's end; w5 to 2,610; b1 to the end of the game (19,744 commands), as fc99.
        - [x] **b1 on the C64 (sq7g) plays the same as on the host to the end of the game**
          (19,744 commands, x64sc, 13,205 s to command 19,725): the bot's Valkyrie killed by
          a coyote on Dlvl 3, 3,766 points. The one difference was the last screen's "Press
          a key to reset the C64.", which `replay.py` now accepts as it did the C128's.
        - [x] The rest of the set on sq7g (x64sc, 2026-12-16): s1, q1, r1, r2 and r3 all
          commands; n4, n5, n6, n8, n9, n10, n12 and n14 to the host's end, at the same
          commands as on the C128. With w5 and b1 above, **the C64 plays the whole
          comparison set as the C128 does.** (`replay.py` now exits 0 at the host's end on
          the C64 too, as on the C128; it had exited 2.)
        - [x] 2026-12-18 pin 131 (Jolyon, 2026-12-17: "I agree"): #125's fix (127-128) and
          #126-#128's (129-131) join the pinned compiler (ADR-0007); far50 is the far series
          on it (27 commits). sq7h (C64) and fc101 (C128), linked with far50, replay the
          whole set as sq7g and fc100: s1, q1, r1-r3 all commands; the n-series to the
          host's end; w5 to 2,610; b1 to the end of the game.
        - [x] 2026-12-20 **A self-starting cartridge**: `tools/bank/c64_images.py` puts a
          start in bank 0 (`tools/bank/c64_boot.py`) that runs the KERNAL's start, copies
          the resident PRG's 16,750 nonzero bytes from bank 0 and the tails of banks 1-5,
          and enters it, so the game starts at power-on with no monitor. sq7h's images with
          it (`build/bank-c64-sq7h-boot`) replay s1, q1 and the n-series as sq7h.
          `tests/c64_boot_test.py`, in `make test`, checks the copy on a synthetic program.
        - [ ] The REU's half of the game on real hardware: VICE preloads it (`-reuimage`);
          a real machine needs it loaded, from disk or a larger cartridge (squeeze step 6).
        - [x] 2026-12-23 **The byte and compression censuses** (`docs/FOOTPRINT-CENSUS.md`,
          measurements only): of sq7h's 2,148,169 banked bytes, about 435 KB is machinery
          (far translations 245 KB, measured against the same sources compiled with far data
          off; string wrappers 116 KB; bank-call stubs 58 KB; copied literals 15 KB) and
          391 KB of the banks is free. The RAM disk's 901 KB of blocks would be about 244 KB
          as an archive of 4 KB ZX0 chunks, with `xcrypt()` undone; the code banks compress
          to 1,068,445 bytes one by one.
        - [x] 2026-12-24 **The bytecode size model** (`docs/BYTECODE-MODEL.md`, host only, panel
          experiment 3): clang's 16-bit IR of the 2,317 game functions priced in a compact
          stack bytecode comes to 707,095 bytes, 0.466 of near2's native code (0.401 of sq7h's,
          which carries the far translation inline). Codex reviewed it adversarially and
          hand-encoded two functions within 2% of the model. The undecided zone, close to the
          0.45 build line; the deciding experiment is a real host-side encoder with a verifier.
        - [x] 2026-12-26 **The real bytecode encoder** (`docs/BYTECODE-ENCODER.md`,
          `tools/bytecode/`, host only; Jolyon: "Happy to follow your recommendations"):
          542,260 bytes for the whole game's 2,352 functions, 0.357 of near2 (0.304 of sq7h),
          against the model's 0.466 and the 0.45 build line. Every function passes a
          decoder-only verifier, and every function is run side by side with its IR
          (0 failures in 12,397 passing runs; 2,176 of the 2,352 functions have one). Codex reviewed it adversarially: four fixes taken; the
          interpreter and tables are 24-70 KB on its estimate, about 0.40 in all.
        - [x] 2026-12-26 **The bytecode interpreter in 6502, first timings**
          (`docs/BYTECODE-VM6502.md`, `tools/bytecode/vm6502.py`, `vm6502_rt.s`,
          `vmbench.py`; Jolyon: "Yes - this is very interesting!"): an interpreter generated
          from the game's opcode map (15,181 bytes, 360 of 393 forms) runs 23 `hacklib.c`
          functions in VICE, all 32 cases giving native's result. 16.2 times slower than
          native (Oscar64's own `-bc` byte code: 9.7 times); 80.2 cycles a bytecode
          instruction, about 40 of them dispatch, where native spends 5.0. Code size on the
          bench: ours 0.55 of native, Oscar64 `-bc` 1.02. Codex reproduced it; its two
          runtime bugs and five harness fixes taken, its four blockers for a real build
          recorded. Found compat #133 (r123).
        - [x] 2026-12-26 **The play trace** (`docs/PLAY-TRACE.md`, `tools/measure/trace/`
          `play_trace.py`, `calibrate.py`, `split.py`, `tools/host-build.sh --clang-cg`,
          `replay.py --clock`; Jolyon: "Happy to follow your recommendation"): eleven
          recorded games replayed under callgrind on a no-inline clang build, the generator
          matching the log at every command; host instructions turned into C64 cycles by a
          fit on the bench's 32 cases. On that model, about 150 KB native with the rest as
          bytecode is 1.4 times all-native over ten games; most held-out games stay under 2
          (b1, BotHack's 19,744 commands, 1.49), but s1 (a pet's path-finding hot nowhere
          else) is 4 and n4 has a sharp cutoff at `getpos`. The C64 replays of n5, s1 and q1,
          clocked with the jiffy clock: 1,107 s, 10,350 s and 8,911 s; the model's game code
          is 14-16% of that in n5 and q1, the rest not yet measured. Codex reviewed it: the
          first draft's multiply win withdrawn (`dist2` already has a square table on the C64),
          the calibration's limits and the residual stated, three tool bugs fixed.
        - [ ] The bytecode's next steps: (b) a speed pass on the interpreter, with
          `vmbench.py` as the yardstick; (c) one data layout shared with the native build
          (`docs/BYTECODE-ENCODER.md`, "What a real build still has to solve"); (d) a
          footprint check of a hybrid (the 150 KB set's bytes beside the stream, against the
          build line).
        - [x] 2026-12-26 **The C64's time by function** (`docs/C64-PROFILE.md`,
          `tools/measure/c64prof.py`, `farsim.py`; Jolyon, 2026-12-26: "start with the
          multiply, then the platform timing then whatever you think"; the multiply turned out
          to be done already): sq7h sampled once a frame in VICE over n5, q1 and s1. Far data
          takes 29-35% of the time, NetHack's code 27-39%, the screen 3-14%, bank calls 6-17%,
          REU code-bank copies 2-5% (a quarter of q1's first 51 commands). The far misses come
          from the layout: levl is stored by column and read by row, so tripling the cache
          leaves 64% of them, and tiles of 8 by 4 squares would cut 30% with the same RAM.
        - [x] 2026-12-26 **A bank plan from the play trace** (`tools/measure/trace/arcs.py`,
          `docs/data/bankplan-2026-12-26-c64sq8.json`, build sq8): the old plan's profile never
          built a Mines level, so the wall functions sat in REU banks; `warmplan.py` fixed (two
          functions evicted each other in turn) and re-run on the 11 games, the profile's REU
          copies fall 89%. sq8 = this plan + the new `draw`; replaying the comparison set.
        - [x] 2026-12-26 **`draw()` in assembly, from a bake-off** (Claude, gpt-6.3-astra,
          Gemini 4 Carbon and Neon; `tools/measure/drawbench/`): Astra's second-round entry,
          342 cycles a call against the C version's 807, the same bytes written on 8,000
          calls; most of the gain is skipping cells that already show what is drawn (47% of
          the game's calls). Self-test case 12. Its first game build crashed: `jmp done` went
          to NetHack's `done()` (compat #134, r125); its labels now start `dl_`.
        - [x] 2026-12-27 **sq8's measured gain**: all 11 games replay as on the host; n5 7%
          and s1 4% faster than sq7h, q1 5.5% slower, all from one command (a new Mines level:
          106,094 jiffies, not 11,139); without it q1 is 12.5% faster.
        - [x] 2026-12-27 **The planner saw inlined functions as resident**
          (`tools/bank/profarcs.py`): Oscar64 inlines `pass_one`-`pass_three` into `mkmap`, so
          their 108,000 calls a profile key to `get_map` cost nothing in the plan, and sq8 put
          the two in different REU banks. 30% of the profile's call weight named functions the
          link lacks (inlined or renamed `__xN`); both planners now fold them onto the link's
          names. Re-planned: 28 moves, the profile's copies 253,719 -> 15,457 (build sq9).
        - [x] 2026-12-27 **sq9's timing**: the Mines level 6,043 jiffies (sq8 106,094, sq7h
          11,139); q1 13.2% faster than sq7h, s1 4.4%; all 11 games as the host, and
          against sq8 r1 35.4% faster, q1 17.7%, r2 11.0%.
        - [x] 2026-12-27 **The planner costs calls between cartridge banks**
          (`warmplan.py --cart-call 0.01 --window 400`): 108 moves from sq9, `dist2` into
          `can_reach_location`'s bank first; such calls 1,184 -> 377 a key in the profile, REU
          copies 15,457 -> 10,526 (build sq10, two `planfix.py` rounds).
        - [x] 2026-12-27 **sq10's replays and timing**: all 11 games as the host, every one
          faster than on sq9: s1 13.2% (17.1% against sq7h), the set 3.3%.
        - [x] 2026-12-28 **b1 on sq10**: all 19,744 commands as the host, to the end of the
          game; 1,126,866 jiffies.
        - [x] 2026-12-28 **The planners say what they fold** (`profarcs.py`'s report, and
          `profarcs.py PROFILE GRAPH`): it showed sq10's planfix had read the old 6,000-key
          profile and put `find_ac` in an REU bank (18,000 copies in the 11-game profile). A
          plan now records its profile, planfix reads it and ranks by all of a function's
          calls (build sq11, 21 moves: all 11 games as the host, 0.3-0.9% faster than sq10).
        - [x] 2026-12-28 **levl in groups of 8 columns** (`tools/levl_groups.py`, 831 uses to
          `levl[x][NH_LY(y)]`, the pointer walks by hand; `farsim.py`'s `gW` layouts found
          groups of 8 beat tiles of 8 by 4 and need no change to the objects' and monsters'
          grids). The host build with `-DNH_LEVL_GROUPS` replays the set as its logs
          (`tools/parity/host_replay.py`, new). Build sq12: all 11 games as the host, 1.2-5.8%
          faster than sq10, n4 22.3% (travel); n5's far faults 25% fewer than sq11.
        - [x] 2026-12-28 **The level's lists and flags near** (`tools/levtail.py`, `NH_LT`, rm.h's
          `NH_LEVTAIL_SPLIT`): the level's last far page faulted 1,172 times on n5's first 60
          commands (`map_background`'s `level.flags.hero_memory`, `fmon`). Host build with the
          split replays the set as its logs. Build sq13 (sq12 with it; `nh_levtail` in the
          plan's `far_default.near`): all 11 games as the host, 0.8-3.5% faster than sq12,
          2.2-22.9% faster than sq10; n5's faults on that page 1,172 to 67.
        - [x] 2026-12-29 **The C128 with the grouped level and the near tail** (fc102: fc101's
          plan, regenerated; the C128 also builds with `C64` defined): its first link
          overflowed bank 97 by 8 stubs; one planfix round moved two cold functions out. All
          11 games of the comparison set as the host (x128). Not timed: `replay.py --clock`
          reads the KERNAL's jiffy clock, and the C128 build runs with the KERNAL out.
        - [ ] **A clock for the C128's replays**: `replay.py --clock` from the emulator's cycle
          count, not the KERNAL's jiffies, so the C128's builds can be compared too.
        - [x] 2026-12-29 **12 frames of far cache on the C64** (sq14: sq13 with `--frames 12`;
          the near heap 3,840 to 2,816 bytes, the C128's size): farsim on the grouped level
          31% fewer faults than 8 frames. All 11 games as the host, 4.0-8.8% faster than
          sq13. Heap check passed: w5 to 2,610 (ADR-0012's full space at 2,611, as before), b1
          all 19,744 commands (995,931 jiffies, 11.6% less than sq10's).
        - [x] 2026-12-29 **Vision's rows cleared a frame at a time** (sq16): `nh_farset` in the far
          runtime translates a page once; `clear_cs_rows` clears each row's 80 bytes with it.
          All 11 games as the host, 0.0-8.1% faster than sq14. (sq15, a far fill of the
          padded rows, was 0.0-3.5% slower: the fill translates every byte.) sq16's near heap is
          2,560 bytes (`nh_farset` moved the cache's region a page): w5 to 2,610, b1 to its end.
        - [x] 2026-12-30 **NetHack's dice without Oscar64's 32-bit division** (sq17):
          `nh_rndmod` in `src/hal/rng.c` (RND in rnd.c on the C64), the same numbers (AUTOTEST:
          40 draws against `lrand48() % x`). All 11 games as the host, 0.5-1.5% faster than sq16.
        - [x] 2026-12-30 **Saving and restoring a level without a bank call per byte** (sq18):
          `bputc` beside `bwrite`, `mgetc` beside `mread`, the zero-run compression's 7 bytes of
          state near (a plan change only). All 11 games as the host, 0.3-4.3% faster than sq17.
          The 256-byte `outbuf` and `inbuf` stay far.
        - [x] 2026-12-30 **`nh_farset` in assembly, status rows without the library's
          `strncpy`** (sq19, sq20): `nh_strncpy` in sys/c64/c64tty.c for `tty_putstr`'s rows
          (`__noinline`: inlined, it took its caller's farchars setting). All 11 games as the
          host, 0.1-1.8% faster than sq18. The copy that costs is `update_topl`'s 300 bytes
          into `toplines`, in the character space: next (sq21).
        - [x] 2026-12-30 **The message line's `toplines` a page at a time** (sq24): `nh_strncpy`
          copies into the character space through `nh_farcopy` (both ways now, one assembly
          loop) and `nh_farset`; topl.c uses it. Heap 2,816 bytes (sq21 and sq22 had 2,560).
          All 11 games as the host, 0.7-4.8% faster than sq20.
        - [x] 2026-12-31 **The level's column table near** (sq25): `nh_levl_cols`, the most-faulted
          page of sq24 on n5, kept near; `wizkit` to the character space to make room. A plan
          change; heap 2,816 bytes, 7 bytes left under `$5500`. All 11 games as the host,
          1.3-8.0% faster than sq24.
        - [x] 2027-01-01 **`outbuf` and the small far globals near, `nh_args` smaller** (sq26,
          sq28): `nh_args` never held more than 52 bytes, so the plan sets its size
          (`args_size`, 512 in sq28, in the glue region at `$0600`); save.c's `outbuf` and 9 of
          the 10 small far globals referenced most kept near. sq27, with `ttyDisplay` near too,
          did not start: compat #138 (r129), found by `tools/bank/carryscan.py`, which
          `c64_images.py` now runs on every link. 192 bytes left under `$5500`. All 11 games and
          b1 as the host, 0.4-2.8% faster than sq26 (sq26: 0.1-0.9% faster than sq25).
        - [ ] **`ttyDisplay` near with the fixed compiler** (sq29): compat #138's fix joined the
          pin as commit 133 on 2027-01-01 (Jolyon: "yes please, whatever you think is best";
          ADR-0007), far52 is the far series on it: autotest 1,826 emulations clean, corpus
          changes only the new test and r129, our programs byte-identical, `make test` 6/6.
          sq29 is sq27's plan linked with far52: link, carryscan, the comparison set and b1.
        - [ ] **Vision's arrays and the glyph buffer** (`could_see`, `viz_clear`, `left_ptrs`,
          `right_ptrs`, `gbuf` in `farglob`): about a fifth of sq13's far faults. No near RAM is
          free, so model a layout or access change in farsim first.
        - [x] 2026-12-24 **Compiler findings from the VIC-II demo lab** (Jolyon's new demo
          project, which builds with this pin): compat #129-#131 (r119-r121: a discarded
          volatile read dropped; `__hwinterrupt` saving the wrong index register; an indexed
          volatile read lost) and #132 (r122, a compiler crash found writing them). None
          reaches NetHack. 2026-12-25: the `__hwinterrupt` fix joined the pin as commit 132
          (Jolyon: "Yes please"; ADR-0007), far51 is the far series on it: autotest 1,821
          emulations clean, corpus changes only the two interrupt programs, repros 73 of
          122, our programs byte-identical, `make test` 6/6. 2026-12-26: its F3b, the lost
          read with one index, is r124 under compat #131 (upstream main 767a772 fixes both
          forms, the demo lab's check); repros 73 of 124.
        - [x] The game's end on the C64: it printed "reset the C128" and ran the C128's
          reset (`sta $ff00`), which on the C64 hangs in the KERNAL with BASIC's cold start
          running into the EasyFlash's ROMH. A C64 sequence (`$01` = `$37`, `$de02` = `$04`,
          `jmp ($fffc)`) reached READY from a live sq7e game in x64sc. sq7f (sq7e with it,
          exit 0, 555 warnings): #quit, the score list, "Press a key to reset the C64.", a
          key, then BASIC's READY.
        - [x] fc97 (the C128 with sq6's four source changes) replayed: s1, q1, r1-r3 all
          commands, the n-series to the host's end, w5 to 2,610 and b1 to the end of the
          game, as fc93. (A laptop suspend cut three replays short; they passed when rerun.)

## Phase 3 — first light

- [x] T3.1 The window port: NetHack's tty port without termcap (ADR-0006's amendment of
      2026-11-22). 2026-11-22: `port/sys/c64/video.c` over `screen80.h` (`s80_putca()` in
      both screens); `tools/host-build.sh --video` and `tests/host_video_compare.py`, 301
      screens the same as termcap's; `c64conf.h` turns the port on (`NO_TERMS`, `S80_VIDEO`);
      it compiles under Oscar64 (wintty.c 20.5 KB, topl.c 4.8, getline.c 1.6, video.c 0.6;
      r80-r82 worked around); `port/sys/c64/c64tty.c` (gettty, settty, setftty, `tgetch()`
      over `sys_waitkey()`); in the C128 bank plan. Next: run it on the C128.
      — 2026-11-23: runs on the C128 (the first level drawn and played, 9c127a4); menus,
      `--More--`, `^P` and the `O` menu since.
- [ ] T3.2 The system layer's rest: `error()`, `regularize()`, the file layer (T2.4),
      `fflush()`/`perror()`, time and the RNG (T2.7).
      — 2026-11-24: save and restore through the RAM disk (`c64main.c` restores as
      `pcmain.c` does). Open: the clock (`docs/TO-DECIDE.md`).

## Housekeeping

- [x] H1 CI green on GitHub Actions (`.github/workflows/ci.yml`) — first run on master
      green (run 42530155008, 2026-11-08), checked 2026-11-09 Claude
- [ ] H2 Decide repo visibility/licensing note (NetHack GPL-like licence applies to port/)
