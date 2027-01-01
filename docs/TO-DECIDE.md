# To be decided

Questions only Jolyon can settle, kept here until he does. Each item gives the evidence,
the options and the agents' recommendation. When one is decided, move it to **Decided**
with the date and the words of the decision, and record it where it belongs (an ADR,
TASKS.md, the pin). Session notes point here rather than repeating the questions.

## Open

### The C64's font under the I/O: may code read the RAM at `$DF00-$DFFF` with the I/O out?
*Raised 2026-12-12 (Claude), squeeze step 3.* The C64 keeps its 768-byte font in main RAM. Under
the I/O, `$D000-$DCC9` holds the screen's data since L1, and the only room for the font is
`$DD00-$DFFF`. `AGENTS.md` says never read `$DF00-$DFFF`, because that I/O page is shared by
the REU and the EasyFlash. The screen code already runs each cell with `$01` = `$34`, where the
CPU sees RAM there, not I/O: a read then reaches neither device. Options:
1. allow RAM reads of `$DF00-$DFFF` only with `$01` = `$34` (or `$30`), in the screen code's
   assembler, and say so in `AGENTS.md`: 768 bytes;
2. keep the rule absolute; the font stays in main RAM.
Recommendation: 1; the bytes are needed (`docs/C64-SQUEEZE-PLAN.md`, step 3).

### The joystick's fire button, and holding the stick
*Raised 2026-11-25; built 2026-11-26 as recommended, open for Jolyon to change.* The C128's
stick in port 2 (`src/hal/sys128.c`) works as follows:
- fire held with a direction gives the shifted (rush) move, `L`;
- fire on its own gives `s` (search) when it is let go without a move;
- each push counts once, with no repeat.

The alternatives for fire alone were `,` (pick up) or RETURN. Repeat is left out on purpose:
a stick held up-left repeats `y`, and `y` answers "Really attack?" when the hero walks into a
peaceful monster or a shopkeeper. Rush (fire + direction) covers distance instead. The C128's
own keys don't repeat either (a key counts once when it goes down), unlike a terminal
NetHack; that could change, with the same caveat.

### Codex reviews: the packet, or wait for the sandbox fix?
*Raised 2026-11-23 (Claude).* With `-s read-only`, Codex now runs commands unsandboxed here
because bubblewrap still can't start. It wrote `docs/sessions/2026-11-23-codex.md` (left
untracked) and `build/review-splits-*`. Keep the self-contained packet reviews, or wait for
the AppArmor/bubblewrap fix?

### The clock and seeding (T2.7, what is left)
*Open since 2026-11-15.* The generator is settled (bit-exact `lrand48`, `src/hal/rng.c`). The
seed width and the clock source are not, and nor are the moon phase, Friday the 13th and
`night()`/`midnight()`. For now `time()` is fixed, so every game starts the same: useful for
replays and testing, but not true to the game. Changing that is game behaviour, so it needs
an ADR.

## Decided

### Pin addition: the never-taken BCC fix (compat #138, r129)?

**Found 2026-12-31.** sq27 did not start: Oscar64 at `-Os` had made a `JMP` into a `BCC` that
can never be taken, in `tty_create_nhwindow`. The cause, found by Codex and checked here:
`BlockSizeCopyReduction()` (`NativeCodeGenerator.cpp`, pin line 55485, upstream's code) turns
runs of `LDY #n / STA (p),Y` into an `INY / STA / CPY / BNE` loop after the last register
simulation. It updates the block's known exit carry only when the loop ends the block. With an
instruction after the loop, the carry stays "known clear" from an earlier compare, and the
block's closing jump is emitted as `BCC`. Release, pin 132 and upstream main c592e662 all have
it.

**The fix** (9 lines): after the loop, set the carry known to be set if nothing later in the
block changes it, otherwise unknown, and Z unknown unless the loop ends the block. On upstream
main: r129 is right (the listing's `BCC` becomes `BCS`), and every compile-and-run test in its
autotest suite passes. The suite's 7 script tests fail before they reach the compiler: run this way, the
variable naming it is empty ("-g: not found").

**Meanwhile:** `ttyDisplay` stays far (sq28), and `c64_images.py` runs
`tools/bank/carryscan.py` on every link and refuses one with the shape. No other site is in
sq25, sq26, sq27 or fc102.

**Recommendation:** add it to the pin (commit 133) with r129 as its autotest. Then rebuild,
replay the comparison set and b1, and move `ttyDisplay` near again (about 14,000 far references
in n5's first 60 commands, of 445,000). Most code is unchanged; the fix can only turn a `BCC`
or `BCS` jump back into a `JMP` where the carry was wrongly "known".

**Decided 2027-01-01.** Jolyon: "yes please, whatever you think is best". Added as pin commit
133 (ADR-0007), with `autotest/carrybranchafterlooptest.c`, and the far-spaces series moved onto
it (far52). Its `make check`: 1,826 emulations, no new failures against 132. The corpus against
132: 1,466 of 1,468 identical, the other 2 being the new test and r129 at `-Os`. NetHack's small
builds are byte-identical to 132's. Next: sq29 (sq27's plan, `ttyDisplay` near), linked with far52.

### Pin addition: backport upstream's volatile fixes (compat #131, #136, #137)?

Asked 2026-12-27. The VIC-II demo lab found three ways Oscar64 mishandles `volatile`: indexed
reads lost (#131, r121 and r124), two writes swapped (#136, r127) and an initialised volatile
read as a constant (#137, r128). The pin and the release both have them; upstream main fixes
them in two small commits, 75837e1 (#131 and #136; one file, 28 lines added and 16 removed)
and ea7248b (#137; 7 added and 4 removed). The lab found the commits by building each one
and the one before it. On a scratch copy of the pin both apply, except for one hunk each
that only renames a debug label, and the lab's repros and its 38 timed demo units come out
right.
- NetHack: none of the three found. The HAL writes its registers in `__asm`, and every game
  in the comparison set plays on the C64 as on the host.
- Not yet done: Oscar64's autotest on the patched copy, and our own tests and replays.

Options: (a) add both as pin commits 133-134, after the autotest, `make test`, the repros and
the replays; (b) leave the pin as it is, keep the workarounds, and take the fixes when the pin
moves to a newer upstream.
Recommendation: (b), for now. They fix nothing NetHack hits, and the second touches how every
volatile access is scheduled, so it would need the full set of replays. The demo lab doesn't
need it either.

### Compat #135 (F14): workaround, or move the pin to a newer upstream?

Asked 2026-12-27. At -O2 and -Os, a char index stepped by a constant in a loop doesn't wrap
at 256 (r126). It is fixed upstream in bb28015 plus 9f534c1, about 900 lines that use
things the pin lacks, so there's no small backport: the lab's attempt left 15 hunks
rejected. NetHack: none found (it needs a char index meant to wrap past 255).
Options: (a) the workaround (read before stepping, or index with `(char)(w + K)`) until
the port is done, then move to upstream as part of the upstreaming work that was held for
the end; (b) rebase the pin onto a newer upstream main now.
Recommendation: (a). Moving the pin means rebasing 132 commits and replaying everything, for a bug
NetHack doesn't hit.

### Pin addition: the `__hwinterrupt` register fix (compat #130), for the demo lab

**Decided 2026-12-25: (a).** Jolyon: "Yes please - I assume you are collaborating with the
demo instance on all of this so feel free!" Added as pin commit 132 (ADR-0007); the far
series moved onto it (far51).

Asked 2026-12-24. The VIC-II demo lab (Jolyon's new C64 demo project, which builds with
this pin) found that an interrupt handler declared `__hwinterrupt` saves the wrong index
register: one that uses X saves Y, and the other way round, so the interrupted program's
register is destroyed. It's a pair of arguments swapped on one line of
`NativeCodeGenerator.cpp`; upstream main (767a772) already has them the right way round,
so this would be a backport. The two sessions agree on the fix and on keeping one shared
pin rather than the demo project building its own compiler.

Evidence (scratch copy of the pin, the real one untouched):
- Repro r120: wrong at -O1 to -O3 on 131 commits and on the plain release; right at all
  five levels with the fix.
- The change is inside `if (mInterProc->mInterrupt)`, so programs without interrupt
  functions can't be affected. NetHack has none. Our `.crt`, `.prg` and `nethack128.prg`
  are byte-identical with and without it.
- Oscar64's autotest: 1,816 emulations on both, no failures on either (`autotest_diff.py`:
  no new failures).
- Our repros: r120 flips to FIXED; every other repro has the same status (72 of 122 pass
  on 131 commits, 73 with the fix).

Options: (a) add it as pin commit 132 (and rebase the far series as far51); (b) leave the
pin as it is, and the demo lab keeps refusing handlers that have the fault.
Recommendation: (a). The demo lab reruns its timing calibration after any pin change.

### Pin additions: compat #125-#128
*Decided 2026-12-17. Jolyon: "I agree" (option 1 for both).* #125's fix joined the pin as
127-128 and the cheap-inlining fixes (#126-#128) as 129-131 (ADR-0007, "Added on
2026-12-18"); the far series moved onto pin 131 as 27 commits (far50).

#### As raised: Pin addition: a block copy across objects (r115, compat #125)
*Raised 2026-12-14 (Claude), after three Codex review rounds.* At native `-Os`, Oscar64 turns a
run of `LDA`/`STA` pairs at consecutive offsets into one indexed loop without checking that
the bytes come from (and go to) one object: `out[0] = str[0]; out[1] = str[0] >> 8;
out[2] = bytes[2];` read `str + 2` for `bytes[2]`. Upstream's (release v1.32.273 has it).
It is in the C64 game: the shared trampolines' menu adapter took the "preselected" flag from
the wrong slot, so the wizard's level menu teleported to the first level listed (s1, command
1). The game works around it already (sq7e: all slots in one object), and s1 then plays as
the host to its end on the C64. A scan of every copy loop in both games' listings (fc99,
sq7e: 562 and 567 loops) found no other loop crossing objects.
The fix (`build/pin-candidates-2026-12-14/`, two commits on the dev repo's
`nethack64/pin-127`): every pair (and triple) must use the first one's objects; also, from
the reviews, no volatile or memory mapped access joins such a loop (it runs them backwards),
the `LDY #n / STA (zp),y` run checks its pointer, `store32`/`load32` take only literal zero
page, at most 128 rounds, and no run from below `$100` over `$00ff` (Codex reproduced that one).
Three autotests fail on the pin at `-Os` and pass with it at every level; Oscar64's suite
passes; Codex accepted round 3. The game's code changes in about 30 files (+30 bytes in 1.22
MB): rejected merges let other reductions run, and none of the changed sites was wrong before.
Options:
1. **add it to the pin now** (127-128), then the far series on it and both games relinked and
   replayed, as for #117/#119;
2. keep the workaround only, and add it with the next round of pin fixes.
Recommendation: 1: it is small, reviewed, and the bug is easy to hit again from generated
code (bankgen writes many such copies).

#### As raised: Pin addition: cheap inlining's frame and arguments (r116-r118, compat #126-#128)
*Raised 2026-12-15 (Claude), after Codex's review.* Oscar64's cheap inlining puts a
one-block function's body, with its call, into the caller. Three bugs, all upstream (the
release and main to 0092f88) and in the pin, each wrong code with no diagnostic:
- **#126**: in a caller that already has a call frame, the frame pushed for the inlined call
  stays dynamic, but the caller is not marked as having a dynamic stack, so it reads its own
  parameters through the moved stack pointer. **This is w5's C64 divergence at command
  2,582**: bankgen's `m_monnam__x5()` passed a stale word as the monster, so the minion priest
  of Moloch that killed the hero had "unknown alignment" (the C128 has the same code; its
  stale word happened to be harmless).
- **#127** (found by Codex): `RTS` did not count as using SP and FP in `UsesZeroPage()` and
  `LoadsZeroPage()`, so the store that pops such a frame just before a return was dropped,
  leaving the stack six bytes low. Only shows with #126's shape; with #126 fixed it matters.
- **#128** (found by Codex): an inlined function passing its parameters on in another order
  (`inner(a, b) { return callee(b, a); }`) lost one.

The fixes are the far fork's commits 27-29 (far49, `tools/oscar64-upstream/patches/far-spaces/
0027-0029`; 0030 is an `OSCAR64_CHEAPINLINE` diagnostic), with two autotests that fail on far48
at every level but -O0 and pass on far49; make check passes (1,906 results). In both games the
diagnostic shows the frame fix changing three functions (`m_monnam__x5`, `doputon`,
`makelevel`), of which only `m_monnam__x5` was wrong before; the argument fix changes none.
The game links as sq7g (C64) and fc100 (C128) with far49 already, since far-fork fixes are
ours; the question is the pin, which the far series sits on. With far49 the C64 plays w5 to
2,610 as the C128 does (2026-12-15).
Options:
1. **add them to the pin now** (as 127-129, or after #125's 127-128 if that is approved), then
   the far series on the new pin, as for #117/#119;
2. keep them in the far fork only until the next round of pin fixes.
Recommendation: 1, with #125's candidate: both are small, reviewed and tested, and the
cheap-inlining shape is common in bankgen's wrappers.

### Pin additions: compat #117 and #119 now, #116 and #118 another round
*Decided 2026-12-12. Jolyon: "Happy to follow your recommendations" (option 1).* #119 and
#117 joined the pin as 123-126 (ADR-0007, "Added on 2026-12-12"); #116 and #118 go
another review round, then come back here.

#### As raised
*Raised 2026-12-12 (Claude); updated the same day after three review rounds.* Four Oscar64 bugs:
- **#119 (r109), parameter forwarding**: a caller's parameter passed on to a callee that
  changes it is read back changed. Upstream's, in the pin too. It is in the C128 game: fc90's
  `O` menu (compat #119) and up to 314 call sites in all. Fixed in the far fork (far46, about
  50 lines of `GlobalOptimizer.cpp`, its suite passes); fc91 is linked with it.
- **#117 (r107)**: a value kept in A across a call. Fix accepted by Codex after three rounds.
- **#116 (r106)**: volatile accesses dropped or reordered; **#118 (r108)**: `__asm` operand
  and effect tracking. Fixes much improved over three rounds (the pin suite passes,
  programs without `volatile` or `__asm` compile byte for byte as before), but Codex still
  finds edge cases in #116 (about 25 optimiser sites, one new risk from round 3) and one in
  #118. Neither is in the C128 game's code (fc90's hardware code checked); the C64's new
  screen code works around both.
Patches and reviews: `build/pin-candidates-2026-12-12/` (local). Options:
1. **#119 and #117 into the pin now** (small, reviewed, #119 hits the game); #116 and #118
   another round, then decide;
2. all four once #116/#118 converge;
3. #119 only.
Recommendation: 1.

### The C64's far character space: keep `$C100-$FBFF`
*Decided 2026-12-12. Jolyon: "Happy to follow your recommendations" (option 1).* The C64
keeps the C128's range; its screen code reaches the screen's data in assembler only.

#### As raised
*Raised 2026-12-11 (Claude), step 1 of the C64 squeeze.* ADR-0010's character space takes
byte pointers from `$C100` to `$FBFF`; the plan feared the C64 had no such range. Step 1 shows
it has the same one, on a condition. Above the bank window the C64 keeps only resident code
(`$C000-$CBFF`, code only as on the C128) and the screen's data (colour matrix, the bitmap at
`$E000`, and with lever L1 the text shadow under the I/O), and the far-characters check wraps
every byte-pointer access (`nh_farxz6`: in the unsqueezed link `draw_pair()` calls it for each
font byte, and its writes to the bitmap would go to the far space). So the C64's screen code
must reach its data in assembler, never through a C pointer, which L1 needs anyway (the I/O
switched out, compat #116) and which is faster. Options:
1. keep `$C100-$FBFF` on the C64, the screen code in assembler (recommended: no compiler
   change, the same REU image of the character space for both machines);
2. a smaller range, `$D000-$FBFF` (11 KB against 14.2 KB used): some strings back into their
   callers' banks;
3. teach the far fork to split the space.
Recommendation: option 1. L1 is being written to that rule (no game behaviour changes either
way).

### The C64 squeeze: start steps 1 and 2
*Decided 2026-12-11. Jolyon: "Yes, go ahead with squeeze steps 1 and 2, and try BotHack".*
Step 1 done the same day (`docs/C64-SQUEEZE-PLAN.md`, "Step 1, measured"): the unsqueezed
C64 link is 16,699 bytes short; the memory-map spike passes. Step 2 under way. The question
it raised is open above (the far character space).

#### As raised
*Raised 2026-12-10 (Claude), at Jolyon's request to see the plan before it starts.*
`docs/C64-SQUEEZE-PLAN.md`: the C128 game keeps about 46 KB in view beside the bank window,
the C64 about 35 KB less its own screen, a gap of roughly 12-16 KB (from the two maps; step 1
measures it). Levers L1-L6 (screen data under the I/O chips, a profiled resident set, stubs in
the callers' banks, fewer cache frames, more far data, glue buffers to their peaks) come to
12-19 KB; an 8 KB window (L7) is the reserve and would need an ADR. Steps 1 (measure: a
memory-map spike and an unsqueezed C64 link) and 2 (the cheap levers) change no game
behaviour. Later questions: where the far character space lives on the C64 (ADR-0010's
range, `$C100-$FBFF` on the C128, has no twin there; 12 KB at `$D000-$FFFF` against 14.2 KB
used), a speed target, and the C64's key for `^T` (its KERNAL turns CTRL-T into DEL).
Recommendation: start steps 1 and 2.

### BotHack against the host build: try it
*Decided 2026-12-11, in the same words.* Set-up on the host build first (TASKS, T2.15).

#### As raised
*Raised 2026-12-10 (Claude), from Jolyon's question.* BotHack (krajj7, Clojure, GPL-2.0,
archived 2021) is the only bot known to have ascended 3.4.3 (January 2015, on
nethack.alt.org; later a Samurai and a Knight). Saiph and TAEB reached Medusa and the
castle but never won; AutoAscend is for 3.6 (NLE). BotHack drives a local binary through a
pty, wants 80x24, colour and an rc of vanilla options, except NAO's `msg_wall_hits` (a
message when walking into a wall), which it uses. Its quests are mapped for Valkyries and
Samurai only. Proposal: run it against the host build of `port/` with a fixed seed, log its
keys, and replay the game on the C128 with `tools/parity/replay.py`, so that every game it
plays is also a comparison game, and an ascension on the host replays as one on the C128.
Options for `msg_wall_hits`: patch the bot to do without it (no game change; recommended),
or add the option to `port/` (a behaviour change: an ADR first). Costs: JDK 8 or 11,
Leiningen and the JTA terminal library on this machine, third-party code from 2016; a long
game is perhaps 50,000-100,000 commands, about 1.5 s each to replay on the C128 at warp.
Recommendation: try it, starting with the bot's setup on the host build only.

### ADR-0012: when the monsters' far space is full, no new monster
*Decided 2026-12-08. Jolyon: "I think your recommendations all sound good to me": option 1
now, option 5 as a follow-up.* w5 stopped on the C128 at command 2,611 with
`panic("Monster space full; cannot get 80 bytes")`: far space 7 (32 KB: a level's monsters,
their extensions and its engravings) holds at most 381 plain monsters, and on Dlvl 47 the host
had 344 and kept summoning. 3.4.3's own limit is memory (`alloc()` panics when `malloc()`
fails); the C128's is the 16-bit far pointer. Built (ADR-0012, "As built"): `makemon()`,
`clone_mon()`, `cloneu()`, `tamedog()`, `christen_monst()`, `get_mtraits()` and
`make_engr_at()` make nothing when the space is full, and their callers go on as when there is
no free square; restoring a level keeps the panic (a level that was saved fitted). The host
build plays as before. Option 2 stays open if real games come near the limit. Option 5
(engravings and the large extensions in a space of their own), scoped on 2026-12-09, needs a
ninth far space, which the compiler fork does not allow, and the extensions moved out of the
monster's block; it buys mostly a shopkeeper's ten pages. Jolyon, 2026-12-09: "Defer it", to
the C64 squeeze.

### Pin addition: a forward branch in `__asm` reaches its own label (r100, compat #108)
*Decided 2026-12-08. Jolyon: "I think your recommendations all sound good to me".* Upstream's
one-line error for r100 could not go in alone: three of Oscar64's own tests have a global
`zero` or `one`, and `crt.c`'s multiply branches forward to labels of those names, which an
`__asm` operand looked up when parsed binds to the global (in such a program a multiply by 1
gave 0, silently). The pin's 120-122: a branch takes its block's own label (`Parser.cpp`), a
test with a global `one`, then upstream's error, which now catches only a branch to no label of
the block (ADR-0007). Autotest 1,791 emulations, no new failures; the platform builds
byte-identical; the far series replayed on it unchanged, and the whole C128 game linked with it
(fc87) byte-identical to fc85.

### Pin additions: r101-r105 (compat #109, #110, #112, #114, #115)
*Decided 2026-12-08. Jolyon: "The compiler fixes - yes happy to have those into the pinned
one."* Five compiler bugs found by the comparison of the C128 game with the host: an index
register lost in a cross-block reorder (r101: no random maze was carved), a zero page merge
that shifted a live register (r102: 113 of the castle's walls stone), a copy loop that
overwrote its own source (r103: vision opened at the wrong square), a store moved above a call
that reads it (r104: a boulder rolled 256 squares) and a loop counter that rotated itself
(r105: giants' gems made as scrolls). The far-spaces fork's commits 24, 25, 27, 29 and 30
joined the pin as 110-119, a fix and its test each (ADR-0007); the series is 25 commits on
pin 119, the same compiler sources as far43. r100's error line was recommended with them and
is held back (the open entry above).

### Pin addition: upstream's switch cascade fix (r99, compat #107)
*Decided 2026-12-03. Jolyon: "Yes please", to the recommendation to add it to the pin as two
commits.* On the C128 no monster ever hugged: in `mattacku()` the attack types 1-6 share a
case and `AT_HUGS` (7) follows them, and the native code generator's
`CompressSwitchCascade()` merged "up to 6" and "exactly 7" into one compare. Upstream fixed it
on 2026-09-21 (322d7d4). Its `CompressSwitchCascade()` change and a new test joined the pin as
108-109 (ADR-0007); the far-spaces series is 23 commits on pin 109, the same compiler sources
as far36.

### Pin additions: r95, r97 and r98 (compat #103, #105, #106)
*Decided 2026-12-02. Jolyon: "keep going - happy with your recommendations", to the
recommendation to add all three to the pin, each as two commits.* Three compiler bugs found by
the comparison with the host build: a `long` returned on more than one path read from the
wrong zero page (r95: `newuexp()`, no experience level on the C128), a result stored over a
pointer still being read through (r97: the port's `ftell()`, so no rumors), and a `switch` on a
`long` compared in 16 bits (r98: `m_dowear_type()`, a monster "put on" a food ration). The
far-spaces fork's commits 24-26 joined the pin as 102-107, a fix and its test each
(ADR-0007); the series is 23 commits on pin 107, the same compiler sources as far35.

### ADR-0011: where a 16-bit `int` changes the game, play like the reference
*Decided 2026-12-02. Jolyon: "keep going - happy with your recommendations", to the
recommendation to accept it and fix `trap.c`.* Where NetHack's code relies on `int` being wider
than 16 bits and so plays differently on the C64, it is changed minimally to do what it does on
Unix, each fix checked by the comparison (`tools/parity/`). The first: `trap.c`'s three
`1 << (tt-1)` are `1L <<`, so a monster learns trap types 16-22 one by one as on Unix, instead
of never (17-22) or all at once (16).

### Pin addition: unions compared as structs are (r80, r82, r94)
*Decided 2026-12-01. Jolyon: "Happy to follow your recommendation on the Union fix", to the
recommendation to add it to the pin as two commits.* Oscar64 took two files' copies of one
union for different types: two errors (r80, r82) and wrong code, a call through a pointer
whose type has a union parameter overwriting the caller's parameters (r94, compat #102, every
`add_menu()`). The far-spaces fork's commit 23 joined the pin as 100 (the fix) and 101 (its
test), ADR-0007; the series is now 23 commits on pin 101. The workarounds for r80 and r82
in `wintty.h` and `wintty.c` are gone.

### Wizard mode on the C128: monitor-only
*Decided 2026-11-29. Jolyon: "monitor only sounds fine", to the recommendation.* Special
levels are tested by poking `flags.debug` through VICE's monitor, then teleporting with `^V`.
There is no way in from the game itself (no Unix `-D`, no `wizard` name at "Who are you?", no
key held at start-up), so players reach only what a normal game reaches.

### ADR-0010 (far characters) accepted as built
*Decided 2026-11-27. Jolyon: "Ok that sounds good to me", to the recommendation to mark
it accepted with the C128 layout as built.* ADR-0010 had said "proposed ... pending Jolyon"
since 2026-11-20, though it was built on 2026-11-21 under "you go ahead" and the C128 game
depends on it: shared strings and `char` arrays in the C128's RAM bank 1 at `$C100-$FBFF`.
The C64's layout of the same idea is designed when its squeeze starts.

### The joystick in port 2, and the C128's keypad
*Decided 2026-11-26. Jolyon: "port 2 was a common setup for a lot of c64 games, happy to go
with that"; "the c128 numeric keypad is a good shout indeed for that machine".* Built in
`src/hal/sys128.c` for the C128:
- the stick in port 2 gives the eight moves;
- the keypad gives the moves as on a PC keypad, 5 searching, whatever the game's `number_pad`;
- the C128's ESC key is ESC, HELP is `?`, and the cursor keys above the keypad are moves;
- the keyboard is not scanned while the stick is pushed, so a key held then doesn't ghost.

The self-test checks the decoding (failure 9). The keypad and the separate cursor keys were
also pressed in x128 through a virtual display and moved the hero. The stick could not be
driven in this VICE (3.7.1): neither its monitor's joyport command nor its keypad-as-joystick
changed what `$DC00` reads, even for a five-line test program. So the stick on real hardware,
or in a VICE window with a stick in port 2, is still to be seen. The C64 gets the stick later,
if its resident memory allows.

### Pin additions: r86, r87, r89, #95, #96, #97, #99
*Decided 2026-11-26. Jolyon: "compiler fixes i'm happy with whatever you recommend".* All
seven joined the pin as commits 88-99 (ADR-0007), with a test for each that has a small one.
The far-spaces series moved onto pin 99 (22 commits, the same compiler sources as before).

### Rebasing the far-spaces fork on current upstream: not now
*Decided 2026-11-26 on the same words, as recommended.* The C128 game is linked with the fork
as it is. A rebase onto upstream's 213 newer commits means porting the pin's 99 commits and
the series' 22 onto a moved code base, a new `make check` and corpus run, and a whole-game
relink, with new optimiser code that may bring new bugs of its own. For now, upstream fixes
are taken one at a time when the game hits their bug, as #91, #95 and #96 were. The rebase
goes with the upstream work at the end of the port, when it has to be done anyway.

### The left-arrow key gives `_` (travel) on both machines
*Decided 2026-11-25. Jolyon: "Happy with your recommendations about the key."* Option (a):
the keyboard-buffer path no longer maps PETSCII 95 to ESC (`src/hal/sys.c`,
`src/hal/sys128.c`); RUN/STOP stays ESC. The self-test checks it (`src/main.c`, failure 9).
