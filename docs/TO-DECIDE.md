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
4. keep the panic;
5. engravings and the large extensions (a shopkeeper's, a priest's, a vault guard's) in a
   space of their own, so that space 7 holds monsters only.

Jolyon, 2026-12-08: "we should avoid a panic, sure but do we have no options here? I assume
the original game doesn't have this limit". 3.4.3's limit is memory: its `alloc()` panics
"Memory allocation failure" when `malloc()` fails (`alloc.c`), as it did on the small machines
of its day. The C128's limit is not the REU but the 16-bit far pointer: one space is 32 KB.
Options 2, 3 and 5 move the limit (option 5 most cheaply, and on the levels with shops and
temples, where it is lowest); a 24-bit monster pointer would remove it at a cost to every
monster access, and is not proposed. Whatever the limit, it needs a gentle failure.
Recommendation: option 1 now, which the C64 squeeze needs anyway (w5 is then compared up to
command 2,610), and option 5 as a follow-up; option 2 stays open if real games come near the
limit.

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

### Pin addition: a forward branch in `__asm` reaches its own label (r100, compat #108)
*Raised 2026-12-03 (Claude); changed 2026-12-08.* Jolyon said yes on 2026-12-08 to the
recommendation of 2026-12-03, upstream's one-line error for a branch to something that is not
a label ("error 3027: Invalid branch target"). The usual runs showed that it cannot go in alone:
it stops three of Oscar64's own tests compiling (`notconsttest.c`, `doublenottest.c`,
`constloopptrtest.c`), each a valid program with a global `zero` or `one`. The cause is r100's
bug, wider than recorded: an `__asm` operand is looked up when it is parsed, so a forward branch
to a label of the block finds any global of the same name first and is assembled with offset 0.
The compiler's runtime `crt.c` branches forward to labels `zero` and `one` in its 16 by 8 bit
multiply, so in a program with a global `one` a multiply by 1 gives 0, and with a global `zero`
a multiply by 0 or 1 never returns; on the pin today, silently. Upstream could add the error
because the same commit (e15fe97) renamed `crt.c`'s labels as local labels, a new feature.
NetHack is not hit: the whole C128 game compiles with the error (no 3027; the program, map
and 163 overlays byte-identical to fc85), and it has no global named like a runtime label.
A candidate instead, on pin 119, three commits (branch `fix/asm-branch-own-label` in the local
clone): at the end of an `__asm` block, a branch whose operand is not a label takes the block's
own label of that name (21 lines in `Parser.cpp`); `autotest/asmlabelglobaltest.c` (a global
`one`, multiplies by 1-7: fails natively at the default level, -O2, -Os and -O3 on the pin,
passes in all ten configurations with the fix); then upstream's error line, which then catches
only a branch to something that is no label of the block. r100 runs right (result 0), and the
three tests compile and pass. Autotest 1,791 emulations, no new failures; corpus against pin
119: 1,311 of 1,320 identical, the 9 others the new test and r100, no status changes.
Recommendation: yes, the three commits into the pin, after the usual runs; and one for
upstream when the port is done (upstream main avoids the clash only in its own runtime).

## Decided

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
