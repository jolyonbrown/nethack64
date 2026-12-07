# To be decided

Questions only Jolyon can settle, kept here until he does. Each item gives the evidence,
the options and the agents' recommendation. When one is decided, move it to **Decided**
with the date and the words of the decision, and record it where it belongs (an ADR,
TASKS.md, the pin). Session notes point here rather than repeating the questions.

## Open

### ADR-0012: when the monsters' far space is full, no new monster
*Raised 2026-12-06 (Claude).* The comparison game w5 ended on the C128 at command 2,611 with
`panic("Monster space full; cannot get 80 bytes")`: on Dlvl 47 a wizard-mode hero at 1 hit
point kept refusing to die while spellcasters summoned nasties. The host had 344 monsters on
that level by then and kept summoning. Far space 7 (32 KB: a level's monsters, their
extensions and its engravings) holds at most 381 plain monsters; at the panic it held 362
blocks, every page in use. Normal play is far below that (the bot games' peak was 201), but a
panic ends the game where 3.4.3 goes on. The options are in the ADR:
1. `makemon()` and the other monster allocators make no monster when the space is full, as when
   a level has no free square;
2. a larger space (a per-space identity window in the far runtime and compiler; about 570
   monsters);
3. a smaller `struct monst_s`;
4. keep the panic.

Recommendation: option 1, which the C64 squeeze needs anyway; w5 is then compared up to command
2,610. Option 2 stays open if real games come near the limit.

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

### Pin addition: upstream's fix for an index register lost in a cross-block reorder (r101, compat #109)
*Raised 2026-12-04 (Claude).* Found by the comparison with the host: the first random maze a
C128 game made (a level teleport below Medusa) panicked, "mazexy: can't find a place!".
`mkmaze.c`'s `move()` adds or subtracts 1 to an `int` through a pointer in each case of a
switch, and the code the cases share computed the high byte from the low byte, so
`walkfrom()` carved no maze. Every compiler we have does it, at every native level; upstream
fixed it on 2026-11-03 (bb4ee04, found by bisecting), and upstream main is right. The
far-spaces fork's commit 24 takes only that commit's `JoinCommonHeadSequence()` change, with a
new test (far37, which links fc71). The same pattern may be elsewhere in the game.
Recommendation: yes, into the pin as two commits (upstream's change, then the test), after
the usual runs.

### Pin addition: a zero page merge that shifted a live register (r102, compat #110)
*Raised 2026-12-04 (Claude).* Found by the comparison with the host: 113 of the castle's maze
walls were stone on the C128. `load_maze()` fills a maze with
`(y < 2 || ((x % 2) && (y % 2))) ? STONE : HWALL`; the optimiser keeps `y` in two zero page
registers, computes `y % 2` by shifting one copy for its carry, and a later pass
(`CrossBlockZPFlood()`) merges the two copies, so the shift halves the `y` used for the
address. Every compiler we have does it, upstream main too, so this fix is ours, not
upstream's: the merge is refused when the copy's last use also writes it (three lines). The
far-spaces fork's commit 25 has it, with a new test (far38: `make check` 1,841 emulations
all 0; corpus 1,320 of 1,329 identical, none changed result). It links fc74, which plays the
castle as the host does. In the game it also changed `mklev()`, `savelev()`, `inven_inuse()`
and `digactualhole()`.
Recommendation: yes, into the pin as two commits (the fix, then the test), after the usual
runs; and one for upstream when the port is done.

### Pin addition: a copy loop that overwrote its own source (r103, compat #112)
*Raised 2026-12-05 (Claude).* Found by the comparison with the host: on Dlvl 35 a
spellcaster did not summon monsters on the C128 because it could not see the hero across a
tunnel an umber hulk had dug. `mdig_tunnel()` calls `sobj_at(BOULDER, x, y)` and then
`unblock_point(x, y)`; the compiler passes x and y on by moving them two bytes down the zero
page, and at -Os `BlockSizeCopyReduction()` turns that move into a loop that copies the last
byte first, so x was overwritten by y before it was copied: the square (y, y) was opened to
vision instead of the tunnel. Every compiler we have does it at -Os, upstream main 0092f88
too (it keeps the order only for volatile copies), so the fix is ours: no loop when the
source and destination may overlap. The far-spaces fork's commit 27 has it, with a new test
(far40: `make check` all 0, 10 more than far39). It links fc79.
Recommendation: yes, into the pin as two commits (the fix, then the test), after the usual
runs; and one for upstream when the port is done.

### Pin addition: a store moved above a call that reads it (r104, compat #114)
*Raised 2026-12-06 (Claude).* Found by the comparison with the host: on the C128 a rolling
boulder hit an ogre lord twice. `launch_obj()` works out `y2 - y1` for `sgn()` before it calls
`distmin(x1, y1, x2, y2)`, and the optimiser moved the store of that difference's high byte
into the argument register `distmin()` reads for `x1`'s high byte, above the call: a boulder
rolling north or west rolled 256 squares. Every compiler we have does it (the pin, the
release, the far fork to far41); upstream fixed it on 2026-09-27 (6b9d95d, "Fix load/store
cross function reordering") and upstream main is right. The far-spaces fork's commit 29 takes
that commit's native code checks (four lines, `MayReference()`, which the pin also has), with a
new test (far42, which links fc82).
Recommendation: yes, into the pin as two commits (upstream's change, then the test), after the
usual runs.

### Pin addition: a loop counter that rotated itself (r105, compat #115)
*Raised 2026-12-07 (Claude).* Found by the comparison with the host (r1 and w5 both parted
over it): `rnd_class(DILITHIUM_CRYSTAL, LUCKSTONE-1)` gave scrolls and spellbooks, so a
giant's gems were 4 scrolls of gold detection or 1,092 weight of spellbooks. A zero page
pass (`ReplaceFinalZeroPageUse()`) judged each replacement by liveness from before the ones
it had just made in other blocks, and put a shift's copy of the loop counter in the counter's
own register. Every compiler we have does it, upstream main of 2026-12-06 too (it hides it in
`rnd_class()` itself since 2026-10-10, not in the repro). The C64 build is not hit today:
with and without the fix the c64 configuration's code is the same for all 112 files the
measurement compiles (`rnd_class()` there rotates a temporary), so only the C128's far build
(far42) made the wrong gems; fc85, linked with the fix, matches r1 for all 3,001 commands. The far-spaces fork's commit 30 (far43) is our fix: one
replacement per walk, the data flow rebuilt before the next; the compiler's tests pass before
and after (1,866 runs, no failures), with a new one, `autotest/paramloopshifttest.c`.
Recommendation: yes, into the pin as two commits (the fix, then the test), after the usual
runs, since the pin has the bug (r105) though no NetHack function shows it now; and one for
upstream when the port is done.

### Pin addition: an error for r100's branch to a label named like a declared function
*Raised 2026-12-03 (Claude).* The C128 crashed in a comparison game the first time the hero got
wet: the far runtime's page fault handler had an `__asm` label `free`, NetHack declares
`free()` in another file, and every compiler we have assembled `beq free` as a branch to the
next instruction, with no message (r100, compat #108). So every free frame of the page cache
was written back over REU page 0 at start-up, the first page of the bank that holds
`water_damage()`. The game is fixed by renaming the label (`vacant`, fc70), and no other label
in the build clashes. Upstream main no longer makes wrong code: it stops with "error 3027:
Invalid branch target 'free'".
The error is one line of upstream's e15fe97 ("Add support for local labels in __asm blocks"):
`InterCodeGenerator::TranslateAssembler()` ends its branch case with an `else` for an operand
that is neither a label nor a label reference, which the pin lacks, leaving the offset 0.
The rest of e15fe97 is a feature (local labels) with a relabelled `crt.c`, and isn't needed.
Recommendation: yes, that one line into the pin, with a check that r100 now stops with the
error, after the usual runs (autotest, corpus, the C64 builds, and a whole-game compile,
since library or port assembler that branches to a function would now stop the build). A
silent wrong branch in generated assembler is hard to find: this one took a crash 1,600
commands into a game. An error at build time costs nothing.

## Decided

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
