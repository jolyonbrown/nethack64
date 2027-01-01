# Plan

Long-term labour of love: full NetHack 3.4.3 on a Commodore 64. This plan
replaces the first draft (which reimplemented the game system by system)
with a **port** of the real source — see ADR-0001. The feature list from the
first draft survives as the acceptance checklist in `docs/FEATURES.md`.

Each phase has exit criteria that can be checked by running something.

**Where we are (2026-12-14):** the whole game plays on the C128 in x128 (Magic Desk 128 +
REU; first level 2026-11-23, saves and level changes 2026-11-24). Phases 2 and 3 are done
for the C128 apart from the items left open below; Phase 4's play-testing is under way:
2026-11-27, the start-up and first level several times faster (the bank plan), and the
near heap's panics on long texts and the first special levels fixed (T2.15); 2026-11-28,
Medusa's level loads (a far-fill compiler bug, compat #100, and a KERNAL call in the port's
scanf); 2026-11-29, the castle, the Valley, Sokoban and Minetown load (compat #101 in
`sp_lev.c`'s random entries, Minetown's rooms on the far heap), and the game's end returns to
BASIC instead of the monitor; `tools/play_c128.py` plays a linked build in a VICE window.
The same day, every special level reached by wizard-mode teleport loads: the Mines' end,
the quest's home, Fort Ludios, Vlad's Tower, the Planes of Earth and Astral (fc63). fc63
is linked with a fork fix for a compiler bug that broke every `add_menu()` call (compat #102).
2026-12-01: the union fix joined the pin (101 commits); a shop purchase, a sale, and a save
and restore with a bill owed, in Minetown; a panic's error save checked, and a panic within a
panic ending with a key and a reset instead of a bare exit (fc64).
2026-12-02/03: the C128 plays the host build's game, key for key (`tools/parity/`,
ADR-0011): a 2,001-command wizard-mode game to Dlvl 18 with the same screens and random
numbers throughout (fc69). On the way: four compiler fixes that joined the pin (109 commits;
the fourth, r99, upstream's own), and `trap.c`'s 16-bit trap memory made to behave as on Unix
(ADR-0011). 2026-12-03/04: eight ordinary games match to the hero's death; a page-cache
write-back that overwrote REU page 0 at start-up fixed (r100, fc70), found when the hero first
got wet 1,608 commands into a longer game; the first random mazes made, after upstream's fix
for r101 (far37) and a non-recursive maze walk that carves the same maze (fc73).
2026-12-04/05: the castle and the Valley as on the host, after two compiler fixes in the far
fork (compat #110, a shift landing on a live register, far38; #111, far globals missing from
a call's summary, far39) and the engravings moved to the far heap, where the Valley's
epitaphs had run the near heap out (fc78): the longer game matches the host for 2,972
commands, to Dlvl 35. 2026-12-05: all 4,001 of them (fc80), after a third compiler fix in
the far fork (r103, compat #112: an overlapping argument copy made a loop that copied
backwards, so a dug tunnel stayed blocked to vision; far40) and a far heap that gives a
size class's empty pages back (the objects' space had filled with them by Dlvl 9).
2026-12-06/07: games as other roles (r1-r3) and a 2,665-command wizard-mode game (w5): r2 and
r3 match all 3,001 commands (fc83) after compat #113 (far41), #114 (far42) and `pctload`'s
16-bit overflow (ADR-0011); fc84 gives the gnome its race (`races[]` entries kept to a far
page). r1 parted at 2,997 and w5 at 2,533 over giants' gems made as scrolls and spellbooks:
compat #115, a zero page pass that rotated a loop's own counter, fixed in the far fork's
commit 30 (far43). fc85, linked with it, matches r1 for all 3,001 commands, the rest of the
set throughout, and w5 to 2,610; w5's space 7 fills at 2,611. ADR-0012 (accepted 2026-12-08):
a monster that finds the space full is not made, and w5 plays on past 2,611 (fc89).
2026-12-10: shops and the quest (s1, buying and selling in Minetown; q1, the quest given and its
second level) match the host for every command on fc90.
2026-12-08: the five fixes behind r101-r105 joined the pin, then r100's (122 commits); the C64
and C128 platform builds are byte-identical, and the whole C128 game linked with the far series
on it (fc87) is byte-identical to fc85. 2026-12-12: compat #119's and #117's fixes joined the pin
(126 commits); the platform builds are byte-identical, and fc94 (the far series on it) to fc93.
The C64 squeeze follows (ADR-0003, amendment of 2026-11-21): `docs/C64-SQUEEZE-PLAN.md`, steps 1-2
approved 2026-12-11; the unsqueezed link was 16,699 bytes short, 11,950 after L1 and L4
(2026-12-12), 10,644 after step 3's first link (sq3). sq4 (ten more resident
trampolines gone, by Codex): 10,090. sq5 (the remaining 13 entries' string
preparation shared, by Codex): 9,224. sq6 (the object name ring into the
character space, cold tables, eight functions banked; by Codex): about 3,800; the C128 with
its source changes (fc97) plays the comparison set as fc93. sq7 (the character space to
$FFFF, `nformi`/`nforml` banked, `dungeons` and nine tables far, 13 functions banked; by
Codex) moved 4,856 bytes: **2026-12-14, the whole game links for the C64** (sq7c, after two
full cartridge banks were relieved), with a 4 KB near heap. **Step 4 reached Dlvl 1 on the C64** in x64sc with EasyFlash,
a monitor-loaded PRG and a 4 MB REU. Agent the Valkyrie walked five steps, picked up
28 gold pieces and opened inventory. sq7d verifies the alignment menu fix. The first
[C64 comparison](C64-SQUEEZE-PLAN.md#comparison-replays) matched character creation,
then s1 stopped at command 1. A compiler bug preselected every teleport destination
(compat #125). With its workaround (sq7e) **the C64 plays s1, q1, r1 and r2 as the host
for every command, and the eight n-series games to the host's end**; r3 too. w5 parted at
command 2,582: a compiler fault (compat #126) handed a stale pointer to `x_monnam()`. The far
fork's far49 fixes it and two neighbours (#127, #128); with it (sq7g) **w5 matches to 2,610,
as on the C128**, up to the full monster space, and BotHack's b1, 19,744 commands, to the
game's end: **the C64 now plays the whole comparison set as the C128 does** (sq7g reran
the rest, 2026-12-16). The C128 with the same sources and compiler (fc100) plays it as fc99. The fixes
for #125-#128 joined the pinned compiler on 2026-12-18 (131 commits, ADR-0007) and the far
series moved onto it (far50); relinked with it, the C64 (sq7h) and the C128 (fc101) play the
whole set as before. On 2026-12-25 a fix for interrupt handlers, found by Jolyon's demo
project, joined it as commit 132 (far51); NetHack's code is unchanged by it. On 2027-01-01 the fix for a wrong-code bug in upstream's `-Os` size pass (compat #138), found when sq27 would not start, joined it as commit 133 (far52); every C64 link is still scanned for the bug's shape. Since 2026-12-20 the C64's cartridge starts the game itself
(`tools/bank/c64_boot.py`); the REU's half is still preloaded by VICE. How small the game
could get is being measured, not yet changed: a panel of models (`docs/FOOTPRINT-PANEL.md`,
2026-12-22), the byte and compression censuses (`docs/FOOTPRINT-CENSUS.md`, 2026-12-23) a bytecode size model (`docs/BYTECODE-MODEL.md`, 2026-12-24: about 0.47 of near-native code, just short of the panel's build line) and a real encoder for it (`docs/BYTECODE-ENCODER.md`, 2026-12-26: 542,260 bytes, 0.357 of near-native, every function verified and run side by side with its IR; about 0.40 with Codex's highest estimate of the interpreter and tables), and its first 6502 interpreter (`docs/BYTECODE-VM6502.md`, 2026-12-26: 16 times slower than native on 23 `hacklib.c` functions in VICE, Oscar64's own byte code 9.7 times; the interpreter 15 KB), and a trace of what play runs (`docs/PLAY-TRACE.md`, 2026-12-26: on its model about 150 KB native keeps most recorded games within 1.5 to 2 times of all native; the C64's own time is mostly outside the game's code, which is measured next). The C64's profile (`docs/C64-PROFILE.md`, 2026-12-26): far data takes about a third of the time and NetHack's code about a third; the screen's `draw()` is now hand-written 6502 from a four-model bake-off (2.36 times as fast), and bank plans re-made from the play trace, with inlined functions counted where Oscar64 puts them, stop the REU code copies that building a Mines level made (sq9, 2026-12-27: all 11 games of the comparison set as the host; q1 13% faster than sq7h, r1 35% faster than sq8). sq10 also costs calls between cartridge banks: all 11 games as the host, s1 17% faster than sq7h and the set 3.3% faster than sq9. sq12 (2026-12-28) keeps the level in groups of 8 columns, so a row of the map touches a tenth of its pages: all 11 games as the host, 1.2-5.8% faster than sq10 and n4 22%, with 25% fewer far faults on n5; sq13 adds the level's lists and flags in near RAM, 0.8-3.5% faster again (2.2-22.9% faster than sq10); sq14 (2026-12-29) gives the far cache 12 frames, the C128's number, from a smaller near heap: all 11 games as the host, 4.0-8.8% faster than sq13, and the heap holds through w5 and b1; sq16 clears vision's rows a cache frame at a time, 0.0-8.1% faster again; sq17 takes NetHack's dice without the 32-bit division, 0.5-1.5% faster again; sq18 saves and restores levels without a bank call per byte, 0.3-4.3% faster again; sq20 (a page-at-a-time fill in assembly, status rows copied without the library) 0.1-1.8% more; sq24 (the message line written a page at a time) 0.7-4.8% more; sq25 (the level's column table near) 1.3-8.0% more; b1, BotHack's 19,744-command game, replays to its end on sq10 and sq14 (11.6% faster on sq14).
BotHack's games replayed on the C128 (TASKS T2.15) test longer play: its first,
19,744 commands, matches the host to the game's end on fc93 (after two display faults, compat
#119 and three 16-bit uses of the start time, ADR-0011, were fixed); fc93 also matches the
whole comparison set as fc85 did. The README carries the same
summary; keep the two in step.

## Phase 0 — Toolchain and proof of platform ✅ (2026-11-08)

- [x] Oscar64 v1.32.273 builds EasyFlash `.crt` and `.prg` targets
- [x] VICE driven headless by agents: `tools/vice.py` (keys in, screen text
      out, screenshots, memory), self-tests via the debug cartridge
- [x] KERNAL brought up from a cartridge start; keyboard works
- [x] Software 80x25 screen with NetHack's layout (msg / 80x21 map / status)
- [x] REU detected by DMA, sized (128 KB-16 MB), level stash/restore works
- [x] EasyFlash + REU together in VICE (caveats: docs/HARDWARE.md)
- [x] NetHack 3.4.3 surveyed and measured (docs/NETHACK-SURVEY.md)
- [x] K&R -> ANSI conversion automated and verified (host build plays/saves/restores)
- [x] Oscar64 gaps catalogued with repros (docs/OSCAR64-COMPAT.md)

Exit evidence: `make test` 5/5; `tools/prepare-port-tree.sh` +
`tools/host-build.sh` + `tests/host_smoke.py` all pass.

## Phase 1 — The whole game compiles with Oscar64 ✅ (2026-11-14, C64 config)

Goal: every file in `port/src` compiles under Oscar64 (link/placement aside).

- [x] Commit `port/` as generated (baseline commit, so every later diff is ours) — `daa1621`, 2026-11-08
- [x] Add a `C64` platform config (`c64conf.h`, modelled on `pcconf.h`):
      no signals/fork/uid — 2026-11-09, ADR-0006 (the file layer and fixed
      options come with T2.4 and the Phase 3 system layer)
- [x] Work down the error classes in OSCAR64-COMPAT.md; each compiler bug gets
      a repro + workaround, each real portability issue a fix in `port/` — 2026-11-14:
      59 repros; fixes in the ADR-0007 compiler (59 commits) or workarounds in `port/`;
      2026-11-15: 65 repros, the compiler at 73 commits, all 108 C64 files compile;
      2026-11-16: 71 repros, 78 commits (a zero-page warning, two copy-loop fixes); then 72
      repros and 80 commits (T1.49: a function saves only the zero page its callers need)
- [x] Solve the `makemon.c` hang and the `mhitm.c`/`shknam.c` crashes (bisect -> repro -> upstream issue)
      — fixed in the ADR-0007 compiler (r27, r28 and the exponential walks)
- [x] `tools/check_ansi.sh` and `tests/host_smoke.py` stay green throughout (and CI checks both)

Exit: `tools/measure/measure_oscar64.py` reports 107/107 files measured;
full code-size figure replaces the estimate in NETHACK-SURVEY.md.
Met 2026-11-14 under the C64 config: 108/108 files (with the generated `monstr.c`) compile
to placement, 106 place code (`dlb.c` and `vis_tab.c` hold none there), 1,252,234 B in all,
which replaces the estimate. Still open from this phase's work: the wrong-code rows T1.15,
T1.18 and T1.19, and the UNIX reference config's last 11 files. Corrected the same night:
with `__noinline` stubs the code is ≈ 1.19 MB, and `mhitm.c` aborts the compiler (T1.45), so
107/108 until that is fixed.

## Phase 2 — Memory architecture spikes (decide, don't build everything) — done for the C128

- [x] Banking spike: EF execute-in-place vs REU overlays with 3 real files
      (ARCHITECTURE.md "Code: banking") -> ADR
      — ADR-0008 (accepted 2026-11-17): the banks entered most in place on the cartridge, the
      rest copied from the REU into the same window; calls go through the linker's 6-byte
      bank call stubs (T2.9)
- [x] Partition: map OVL0/1/2/3/B + call graph to banks; trampolines for
      `trampoli.h` functions; resident set fits under `$8000`
      — 2026-11-15: the whole game's code and literals fit 103 banks of 16 KB (a plan from
      its own sizes, BANKING-SPIKE.md); with the linker's bank call stubs (in the pin since
      2026-11-15, T2.9) the resident code is 65 KB, not 156 KB. Resident data, 155 KB, is next.
      — 2026-11-26: the C128 game (fc50) places every object: 137 banks, 63 on the cartridge
      and 74 in the REU (`docs/data/bankplan-2026-11-26-c128fc50.json`)
- [x] RAM plan for dynamic state (~45-60 KB vs 30 KB resident): what goes
      under the cart window / I/O / KERNAL; BUFSZ policy (ADR)
      — 2026-11-15 (RAM-PLAN.md): the data needs far pointers; Jolyon chose to explore far
      data in the compiler. Measured: a far access, the working set a turn (28-31 KB), and
      the game's speed before any of it (about 1.8 s a turn for the bot's crowded level 1;
      far data would add 15-30%). Next: the far-data design ADR.
      — Done as ADR-0009 (typed far spaces in the REU for structs and the heap, accepted
      2026-11-16) and ADR-0010 (far characters, built 2026-11-21, accepted 2026-11-27). BUFSZ
      stays 256: no game buffer was shrunk. On fc50 the near heap has 1,240 of 2,828 bytes free.
- [ ] REU RAM-disk file layer + dlb over compressed blobs
      — 2026-11-24: the RAM disk works on the C128 (`port/sys/c64/c64sys.c`): saves, and level
      files on the way down and back. Left: its AUTOTEST (T2.4), dlb and compression
- [ ] Text compression measurement on `data`, `quest.dat`, `rumors`

Exit: an ADR for each choice, each backed by a measured spike in VICE.
Met for code (ADR-0008) and data (ADR-0009, ADR-0010) by the running C128 game; text
compression is not measured yet and is needed for the C64.

## Phase 3 — First light: a NetHack level on the C64 — C128 2026-11-23, C64 2026-12-14

- [x] The window port: NetHack's tty port without termcap on `screen80`
      (putstr, print_glyph, nhgetch, yn, menus, status lines, `--More--`).
      2026-11-22: `port/sys/c64/video.c`, the host's screens matched over it
      (`tests/host_video_compare.py`); the tty port compiles under Oscar64 in
      the C64 configuration and is in the bank plan; `tgetch()` and the
      terminal set-up are the system layer's
      — 2026-11-23 on the C128's VDC; 2026-11-25, fc49: its text no longer black on black (r92)
- [ ] System layer (RNG seeding, time, panic/exit)
      — the RNG is bit-exact `lrand48` (`src/hal/rng.c`); `time()` is fixed for now, so every
      game starts the same (the clock is open in `docs/TO-DECIDE.md`); the rest is T3.2
- [x] Boot -> character creation -> Dlvl 1 drawn, @ moves, `i` shows inventory
      — 2026-11-23 on the C128 (fc29-fc30, commit 9c127a4); 2026-12-14 on the C64 (sq7c in x64sc)
- [ ] AUTOTEST: scripted keys reach Dlvl 2 via `>`; VICE exit code 0
      — a recorded game replays to Dlvl 2 on every new C128 build, driven by hand-run scripts;
      not yet a `make test` case (the whole game needs the desktop's link)

Exit: `make test` includes a "walk downstairs" test on the real game.

## Phase 4 — Whole game

- [ ] All special levels load (Sokoban, Mines, Oracle, quest, Gehennom, endgame)
- [ ] Level changes via REU RAM disk; EF-only fallback via disk
      — 2026-11-24: through the RAM disk on the C128, Dlvl 1 to 2 and back as left
- [ ] Shops, prayer, polymorph, pets, spells, artifacts: walk FEATURES.md
      — played on the C128 by 2026-11-26: fighting, eating, throwing, kicking, `#force`,
      `#loot`, scrolls, potions, a fountain, a wand engraved with and zapped, prayer, the pet
- [ ] Encyclopedia, rumors, oracles, quest text through dlb
- [ ] Performance: keystroke-to-screen under ~1 s on common commands
      — 2026-11-27: the C128 game at 2 MHz (fc51), each REU DMA at 1 MHz: the first level 61.9 s
      against 80.7 s at 1 MHz, the Dlvl 2 replay 577 s against 653 s. Most of what is left is
      REU bank loads, 1,681 of 16 KB for the first level (`docs/data/speed-c128-2026-11-27.txt`).
      fc52: the port's own code (RAM disk, heap, tty) on cartridge banks, which the host-made
      plan had put in the REU: 505 loads to the first level instead of 3,772, start-up 2.6 s
      (15.4), the first level 29.0 s (61.9), the replay 507 s (577). fc53: the save path
      (each level change writes the old level) and small hot callees too: 1.9 s, 24.5 s, 408 s.
      The plan's "cartridge" list keeps this code off the REU when the plan tools re-plan.
      fc57: warmplan.py over the whole plan (the HAL and the port's code kept in place),
      the replay 388 s. Next: the loads in play
- [ ] Long games by a NetHack-playing AI agent (Jolyon's suggestion, 2026-11-13: one
      such agent has reportedly ascended), driving VICE through `tools/vice.py`; and the
      same games recorded on the host build and replayed seed for seed on the C64 build,
      where any screen that differs is a port bug (needs T2.7's exact RNG). Model:
      Antithesis's deterministic NetHack fuzzer (blog "Beating the frontier on
      NetHack", 2026-11-13, on 3.6.x; harness not released): one seeded RNG, runs
      branched from saved states (VICE snapshots here), inputs limited to keys valid
      at the prompt, a score over depth/XP/coverage to steer, crashes and assertions
      as the oracle. It reports a path to victory within 5 minutes on nearly 80% of
      seeds, and real bugs found on the way

Exit: FEATURES.md checklist ticked by scripted or manual play.

## Phase 5 — Persistence and polish

- [ ] Save/restore to disk (D64 in VICE, real 1541/SD2IEC/Ultimate drive)
      — 2026-11-24: save and restore work through the REU RAM disk on the C128 (kept across
      runs by VICE's `-reuimagerw`); a real disk is still to do
- [ ] Bones files, high-score list, options file
- [ ] Help screens, `--More--` ergonomics, key mapping on the C64 keyboard
      — 2026-11-26: the left-arrow key gives `_`, RUN/STOP is ESC; the C128's keypad, ESC and
      HELP keys and a joystick in port 2 (`docs/TO-DECIDE.md`)
- [ ] Real hardware runs (HARDWARE.md checklist)

## Phase 6 — Distribution

- [ ] One `.crt` (+ `.d64` for saves) with a README; credits and NetHack licence
- [ ] Both builds: the C128 (Magic Desk 128 + REU, the first to run the game, ADR-0003 2026-11-21) and the C64 (EasyFlash + REU); stock-C64 feasibility write-up

## Risks, in order

1. **RAM for dynamic state** (45-60 KB needed, 30 KB resident) — Phase 2. Solved on the C128
   by far data (ADR-0009, ADR-0010); the C64 has about 12 KB less near memory than that.
   2026-11-27: the C128's near heap peaked at 2,344 bytes or more of its 2,808 while a level
   was made, and a failed malloc() is a panic: the help text and the Oracle's level did
   (`docs/data/heap-c128-2026-11-27.txt`). fc57 (T2.15) moved the text windows' lines and
   the dungeon's lists far: at most about 730 in use over a new game.
2. **Code size vs 1 MB flash** (~1.2 MB code, measured 2026-11-14, + data) — compression, REU (docs/BANKING-SPIKE.md).
   Solved by REU banks (ADR-0008): the C128 game uses 137 banks, 74 of them from the REU.
3. **Oscar64 maturity on 130K lines** — repros, upstream issues, pinned version.
   Not only compile errors: r18 (2026-11-10) is silent wrong code, so game
   code needs run-time checks, not just a clean compile. By 2026-11-13, 22 of
   the 45 repros are silent wrong code, most of them found while reviewing
   fixes for others, and each round of review has found more; one (r45) is exposed
   by an upstream fix the pin carries. Pinned: v1.32.273 plus the commits
   ADR-0007 lists (eight accepted 2026-11-12, more added since); the build uses it
   since 2026-11-13 (T1.20). 2026-11-26: 92 repros, the pin at 99 commits, and the
   far-spaces series 22 more; 2026-12-01: 94 repros, the pin at 101 (the union fix, r94),
   the series 23 more; 2026-12-03: 99 repros, the pin at 109 (four fixes found by comparing the
   game with the host build's), the series 23 more; many of the later bugs were found by
   playing the game, not compiling it.
4. **EF + REU bus conflict on real hardware** — sub-type 1 on Ultimate; REU-only fallback.
5. **Speed** — NetHack waits for input; vision recalculation and level
   creation are the hot spots to profile (Oscar64 `-ep` profiler, VICE).
   2026-11-27: on the C128 most of the time was REU bank loads, and most of those came from
   code the host's profile, from which the bank plan is made, never saw run (fc53).
