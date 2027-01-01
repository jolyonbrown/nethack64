# Fixing Oscar64 upstream

How we turn Oscar64 bugs found by the port into fixes that could go upstream
(github.com/drmortalwombat/oscar64). A fix becomes a pull request only after
Jolyon has read its explanation and said yes. Until then, branches stay local.

- **Memory.** Run every compile of a NetHack file, reduction or probe under
  a cap, `(ulimit -v 3000000; ...)`: some Oscar64 bugs make the compiler grow
  without bound (compat #30), and on a 15 GB machine the kernel's OOM killer
  then stops it, or something else. Under the cap a runaway ends in seconds in
  `std::bad_alloc`. `tools/measure/measure_oscar64.py` and `make repros` cap
  their compiles themselves (`MEASURE_MEMORY_MB`, `REPRO_MEMORY_MB`).
- **Clones.** `~/src/oscar64` is the pinned compiler (v1.32.273) that every
  nethack64 build uses; never rebuild it for this work. `~/src/oscar64-dev`
  tracks upstream `main` (remote `upstream`). `~/src/oscar64-base` is a frozen
  build of that `main`, the "before" compiler; its `COMMIT` file names the
  commit.
- **One worktree and branch per fix**, under the ignored `build/`:
  `git -C ~/src/oscar64-dev worktree add $PWD/build/oscar64-wt/<id> -b fix/<id> <base>`,
  then `make -C build/oscar64-wt/<id>/make -j8 compiler`. A compiler finds its
  headers relative to its own binary, so each worktree uses its own `include/`.
  `make clean` deletes `build/`. Commits survive in `~/src/oscar64-dev`, but
  uncommitted work in a worktree does not.
- **Evidence for each fix:**
  - the case passes in all ten autotest configurations, `-ea -g` with
    `-bc`/`-n` × default/`-O2`/`-O0`/`-Os`/`-O3`;
  - a new `autotest/<name>.c` with `assert`s, registered in `autotest.bat`,
    that fails before the fix and passes after it (for a compile-time or
    memory blow-up: a test that makes the unfixed compiler slow or large but
    lets it finish, since a test that exhausts memory would hurt whoever
    runs the suite; #15 is the example);
  - `make -k -j4 -C make check > LOG 2>&1`, then
    `autotest_diff.py BASE.log LOG` shows no new failures;
  - `corpus_diff.py BEFORE AFTER --out DIR` shows every program both
    compilers accept still compiles byte for byte the same, or each
    difference is explained.
- **Upstream's PR style** (merged PR #440, for example): a minimal example
  with the command that reproduces it, observed vs expected output, the root
  cause, a small fix, the regression test, and validation numbers. The
  maintainer often takes the test and writes his own fix (PRs #443, #447).
  He will not split struct tags into their own namespace (issue #438), so r5
  and r6 stay local workarounds.
- **`cases/`** holds inputs that are not nethack64 repros, such as the
  function-pointer-member regression on upstream `main` (2026-11-12), which
  v1.32.273 compiles.
- **`patches/main/`** holds the finished fixes as `git format-patch` files, one
  commit each on upstream main 4da3147, numbered in the proposed submission
  order (`git -C <clone> am patches/main/NN-<id>.patch`; #06 applies on top of
  #01). They are what `docs/OSCAR64-UPSTREAM.md` and `docs/oscar64-upstream/`
  describe, kept here because the branches exist only in a local clone until
  there is a fork. **`patches/pin/`** holds the same fixes backported to
  v1.32.273 for the patched compiler accepted in ADR-0007. Both are Oscar64
  changes and so GPL-3.0, like Oscar64.
- **`patches/far-spaces/`** is T2.12's work in progress, far data in the compiler as
  ADR-0009 decides (`#pragma farspace`, `#pragma farsection`, warning 2026), on top of
  the pin (`git am` after `patches/pin/`; the fork's `feature/far-spaces`). Not in the
  pin: Jolyon decides that. `autotest/farspacetest.c` and
  `tests/spikes/run_farspace.py --oscar64 PATH` check it. (Its three commits that were
  not far-specific joined the pin on 2026-11-18 as 81-83; the series is five commits on
  pin 83, and a sixth, 2026-11-19: a call from code in a bank goes through a stub in that bank;
  `tests/spikes/run_bankstub.py --banked-stubs 8` checks it; a seventh, 2026-11-20: section
  flag 4 keeps a section's calls on the resident stubs; an eighth, the same day: the proxy
  of a resident function called from a bank goes into that bank, `run_bankstub.py
  --banked-proxies 2`; a ninth: `#pragma fardefault(section)` and `#pragma near(name, ...)`,
  `autotest/fardefaulttest.c`; a tenth, 2026-11-21: a far default object keeps to one page,
  aligned to the power of two at or above its size, one larger than a page staying near. On
  2026-11-21 the ten moved onto pin 85, which adds upstream's fix of r77. An eleventh, the
  same day: far characters, `#pragma farchars` and `#pragma strings` (ADR-0010),
  `autotest/farcharstest.c`, with `-dOSCAR_FARCHARS` for the library's assembler string
  routines. A twelfth fixed r78, which is not far-specific: two loads through one pointer
  sorted by offset even when the second loads the pointer; `autotest/loadordertest.c`. It
  joined the pin on 2026-11-22 as 86-87, and the series moved onto pin 87 without it, so its
  twelfth is now what was the thirteenth: a loop pass counts the
  zero-page operand of a runtime call (`farxzN`) as read, so a far pointer stepped in a loop
  keeps its carry; `autotest/farcharstest.c`'s page-crossing string. Upstream has the same
  pass, but its 32-bit calls don't reach it in a one-block loop that was tried. A
  thirteenth, 2026-11-22, not far-specific: `-v2` prints `*` for an object without a name
  in the linker's "Direct" line, where a function whose body is an `__asm` block ending in a
  `JMP` crashed the compiler (r79, compat #82). Commits 14 to 28 followed, 2026-11-22 to 24.
  On 2026-11-26 seven that are not far-specific joined the pin as 88-99, each fix followed
  by a test where a small one exists: r86, r87, r89, compat #95, #96, #97 and #99 (r92).
  The series moved onto pin 99 without them: 22 commits, its 17th now only the far part of
  r86's fix. Pin + far-spaces on v1.32.273 give the fork's compiler and library sources
  as they were at 53e86f0 (the desktop's far31), plus the pin's five new tests.
  2026-11-29, the desktop's far32: a 23rd commit, not far-specific, compares unions as
  structs are, by tag and size (r80, r82 and r94, compat #83, #85, #102:
  `autotest/unionfiletest.c`), and a 24th prints each call through a pointer and what it
  may call with `OSCAR64_PTRCALLS=1`, output unchanged. On 2026-12-01 the 23rd joined the
  pin as 100-101 (the fix, then its test, now also in `autotest.bat`; Jolyon: "Happy to
  follow your recommendation on the Union fix"), and the series moved onto pin 101 without
  it: 23 commits, the compiler sources of far32. 2026-12-02, far33: a 24th, not
  far-specific, keeps the `LDX` of a `JSR load32` that a jump to a shared exit had made a
  bare `JMP load32` (r95, compat #103: `newuexp()`, no experience level on the C128),
  `autotest/longmulreturntest.c`; a candidate for the pin. A 25th (far34), not far-specific:
  `CanMoveStoreUp()` refuses to move a store above a use of its own destination (r97, compat
  #105: the port's `ftell()` read through a pointer it had overwritten),
  `autotest/storeupindirecttest.c`; a candidate for the pin. A 26th (far35), not
  far-specific: a `switch` on a `long` compares in 32 bits (r98, compat #106:
  `m_dowear_type()`'s amulet case), `autotest/longswitchtest.c`; a candidate for the pin.
  On 2026-12-02 the three joined the pin as 102-107, each fix followed by its test (Jolyon:
  "keep going - happy with your recommendations"), and the series moved onto pin 107
  without them: 23 commits, the compiler sources of far35. 2026-12-03, far36: a 24th, not
  far-specific, upstream's own fix of a switch cascade that lost the case after a range of
  cases (322d7d4, its `CompressSwitchCascade()` part; r99, compat #107: `mattacku()`'s
  `AT_HUGS`, no monster hugged on the C128), `autotest/switchcascadetest.c`. On 2026-12-03
  it joined the pin as 108-109, the fix and then its test (Jolyon: "Yes please"), and the
  series moved onto pin 109 without it: 23 commits, the compiler sources of far36.
  2026-12-04, far37: a 24th, not far-specific, upstream's fix of an index register lost when
  `JoinCommonHeadSequence()` moves an instruction into a shared block (bb4ee04; r101, compat
  #109: `mkmaze.c`'s `move()`, no maze carved on the C128), `autotest/switchincptrtest.c`; a
  candidate for the pin. A 25th (far38), not far-specific and ours (upstream main has the
  same wrong code): `CheckCrossBlockZPFlood()` refuses a zero page copy's last use that also
  writes it (r102, compat #110: `load_maze()`'s `y % 2` halved `y`, the castle's walls),
  `autotest/zpfloodrmwtest.c`; a candidate for the pin. A 26th (far39), far-specific:
  `LowerFarAccesses()` records the far globals it rewrites, so a procedure's summary of the
  globals it reads and changes keeps them (compat #111: `sp_lev.c` carried `min_rx` ...
  over `flood_fill_rm()`, every irregular room one square), `autotest/farglobalcalltest.c`.
  2026-12-05, far40: a 27th, not far-specific and ours (upstream main 0092f88 has the same
  wrong code): `BlockSizeCopyReduction()` makes no `DEX` loop of a zero page copy whose
  source and destination overlap (r103, compat #112: `mdig_tunnel()` passed `unblock_point()`
  (y, y), a dug tunnel stayed blocked to vision), `autotest/blockcopyoverlaptest.c`; a
  candidate for the pin. 2026-12-06, far41: a 28th, far-specific: a pointer's translation
  keeps its place among calls and other translations (compat #113: `MergeCommonPathInstructions()`
  took `use_defensive()`'s translation of `mtmp` above `mquaffmsg()`, a monster's potion of
  healing healed a page that had left the frame), `autotest/farxlatcalltest.c`. far42: a
  29th, upstream's (the native code part of main's 6b9d95d): a store to a zero page register
  is not moved above a call that reads it (r104, compat #114: `launch_obj()` gave `distmin()`
  the high byte of `y2 - y1` for `x1`'s, a boulder rolling north or west rolled 256 squares),
  `autotest/storeupcalltest.c`; a candidate for the pin. 2026-12-07, far43: a 30th, not
  far-specific: `ReplaceFinalZeroPageUse()` makes one replacement per walk and the next on
  rebuilt liveness (r105, compat #115: `rnd_class()`'s loop rotated its own counter, a giant's
  gems were scrolls and spellbooks), `autotest/paramloopshifttest.c`; the compiler's tests the
  same before and after (1,866 runs, no failures); a candidate for the pin; built and tested
  locally, linked into fc85 (r1 matches all 3,001 commands). On 2026-12-08 the five that
  are not far-specific (24, 25, 27, 29, 30) joined the pin as 110-119, a fix and its test
  each (Jolyon: "yes happy to have those into the pinned one"), and the series moved onto
  pin 119 without them: 25 commits, the compiler sources of far43, so fc85's compiler is
  unchanged. Later that day r100's fix joined the pin as 120-122 (ADR-0007) and the series
  was replayed on it unchanged (far45; fc87, linked with it, is byte-identical to fc85).
  2026-12-12: r109's fix (parameter forwarding, the fork's commits 26-27, compat #119) and
  r107's (a loop head's `LDA` moved before the loop, compat #117) joined the pin as 123-126,
  a fix and its test each (Jolyon: "Happy to follow your recommendations"), and the series
  moved onto pin 126: 26 commits, its 26th now only `autotest/farparamfwdtest.c`. With the
  pin it gives far47's compiler sources plus r107's fix (far48); fc94, linked with it, is
  byte-identical to fc93. 2026-12-15, far49: 27-29, not far-specific, a fix and its test
  each, for cheap inlining (r116-r118, compat #126-#128): a frame pushed for an inlined call
  makes the caller's stack dynamic, RTS keeps the stack and frame pointers in use, and each
  parameter binds to the caller's own store; 30, the diagnostic `OSCAR64_CHEAPINLINE`. 1,906
  autotests pass. sq7g, the C64 linked with it, plays w5 to 2,610 as the C128. 2026-12-18:
  those three and compat #125's fix joined the pin as 127-131 (Jolyon: "I agree"), and the
  series moved onto pin 131: 27 commits, far49's 26 and the diagnostic; with the pin it
  gives far49's compiler sources plus 127-128 (far50). 2026-12-25: the `__hwinterrupt`
  register fix (compat #130, found by the VIC-II demo lab) joined the pin as 132 (Jolyon:
  "Yes please"), and the series moved onto it unchanged (far51). 2027-01-01: the fix for
  `-Os`'s never-taken `BCC` (compat #138, r129) joined the pin as 133 (Jolyon: "yes please,
  whatever you think is best"), and the series moved onto it (far52; one makefile hunk merged
  beside the new test's).)
- **Reproducible output.** v1.32.273 and the eight-commit pin read several
  members of their own data structures before anything has written them, so what
  they emit can depend on what the compiler's heap held: the install path, the
  environment, or nothing you can see. Measured 2026-11-13:
  `samples/hires/splitscreen.c` at `-bc -O2` differs between two install paths;
  `autotest/opp_streamtest.cpp` at `-n -O3` compiles to two different programs of
  the same size (both run correctly); for NetHack files that do not fit, the
  listing, the map and the measured size change (`potion.c`: 16,137, 13,257 or
  18,227 bytes), and the code can be wrong (OSCAR64-COMPAT #40, #41). The six
  commits on the local branch `scratch/heap-init-pin` (four on
  `scratch/heap-init-main`) initialise those members; with them the corpus is
  byte-identical between two install paths (735 of 735 builds). To test a compiler
  for this, compile the same source with `MALLOC_PERTURB_=85` and with
  `MALLOC_PERTURB_=170` (glibc fills each new allocation with the complement of that
  byte) and compare every output file. On a compiler without those commits, compare
  two builds of the base before blaming a fix for a `corpus_diff.py` difference.
  Keep install and output paths short: Oscar64's output path buffers are 200 bytes
  (`Compiler.cpp`), and a longer path aborts the compile ("buffer overflow
  detected"), which `corpus_diff.py` then reports as a crash. Leave r26, r28 and
  r29 out of `--src`: they hang or run out of memory, at 180 s per configuration.
