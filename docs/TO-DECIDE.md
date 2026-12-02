# To be decided

Questions only Jolyon can settle, kept here until he does. Each item gives the evidence,
the options and the agents' recommendation. When one is decided, move it to **Decided**
with the date and the words of the decision, and record it where it belongs (an ADR,
TASKS.md, the pin). Session notes point here rather than repeating the questions.

## Open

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

### ADR-0011: where a 16-bit `int` changes the game, play like the reference
*Raised 2026-12-01 (Claude).* With the new comparison tools (`tools/parity/`), the C128 and
the host build play the same game for the same keys: identical screens and random-number
state for every command checked, up to one difference so far. In `trap.c` a monster records
a trap type it has set off with `1 << (tt-1)`, an `int` 1. On the C64 `int` is 16 bits, so
for trap types 17-22 the bit is never set: a fox that set off a magic trap walks back onto
it, where on Unix it avoids it. A level teleporter (type 16) sets bits 15-31 at once instead,
teaching every type from 16 up. It's a game-behaviour change, so ADR-0011 proposes the
rule: where NetHack's code relies on `int` being wider than 16 bits, change it to do what it
does on Unix, minimally (here `1L`, three lines), each fix checked by the comparison.
Recommendation: accept, and fix `trap.c`.

### Pin additions: r95, r97 and r98 (compat #103, #105, #106)
*Raised 2026-12-02 (Claude).* Found by the comparison with the host: on the C128 no
experience level was ever gained. `exper.c`'s `newuexp()` returns a `long` product on three
paths. At -Os, the size the game is built for, the copy of a product to the return register
becomes `LDX #reg; JSR load32`, with the `LDX` only a flag written out at assembly.
`PutJump()` turns a jump to a shared `JSR load32; RTS` exit into `JMP load32` and drops the
`LDX`, so the result was read from the wrong zero page: $0202732f for levels 0-9. Every
compiler we have does it, upstream main too. The fix is one condition in `IsSimpleJSR()`
plus a test. It is the far-spaces fork's commit 24 (far33), which links the C128 game
(fc65). The comparison then found a second one (r97, compat #105): the C64 port's `ftell()`
returned only its low byte right, because `JoinCommonHeadSequence()` moved a result's store
to ACCU above reads still made through `(ACCU),y`. So the rumors file's offsets were wrong
and every rumor read missed. The fix is one check in `CanMoveStoreUp()` plus a test, the
fork's commit 25 (far34, fc66). A third (r98, compat #106): a `switch` on a `long`
compared its cases in 16 bits, so `m_dowear_type()`'s case for amulets (0x10000) never
matched and a monster "put on" a food ration. The fix makes the switch's comparisons 32-bit
for a 4-byte value, the fork's commit 26 (far35, fc67). Every compiler we have has all three
bugs, upstream main too. The pin (the C64 build) has them until the fixes are added.
Recommendation: yes, all three into the pin, each as two commits after the usual runs, as
with 100-101.

## Decided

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
