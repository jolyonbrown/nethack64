# NetHack-C64

NetHack 3.4.3, the real thing, compiled for the Commodore 64.
A long-term labour of love by Jolyon, built with Claude Code and Codex.

**Targets:** the whole game runs first on a **C128 + Magic Desk 128 cartridge + REU** (VICE's
x128), then gets squeezed onto the **C64 + EasyFlash + REU** (VICE, the Ultimate family,
C64 Ultimate). Stock C64 is the white whale (ADR-0003, amended 2026-11-21).

## Where it stands (2027-01-01)

**NetHack reached the first level on the C64.** In VICE's x64sc, Agent the
Valkyrie walked five steps, picked up 28 gold pieces and checked her inventory.
Since 2026-12-20 the [cartridge starts the game itself](docs/C64-SQUEEZE-PLAN.md#a-self-starting-cartridge-2026-12-20)
at power-on, with a 4 MB REU that VICE loads with the game's other half.
Loading that half on a real machine, and real hardware tests, are still ahead.
How small the game could get is being measured, without changing it yet: a
[panel of models](docs/FOOTPRINT-PANEL.md), a [census of where the bytes go](docs/FOOTPRINT-CENSUS.md) and a
[model of how dense a NetHack bytecode could be](docs/BYTECODE-MODEL.md) (about 0.47 of the native code),
now a [real encoder](docs/BYTECODE-ENCODER.md) for the whole game: about 0.36, verified and
tested against the IR it came from. Its [6502 interpreter](docs/BYTECODE-VM6502.md) runs real
NetHack functions in VICE, 16 times slower than native so far: small, but only for code
that play seldom runs. A [trace of recorded games](docs/PLAY-TRACE.md) says how much would
have to stay native: on its model, about 150 KB keeps most games within 1.5 to 2 times. A [profile of the C64 itself](docs/C64-PROFILE.md) shows where its time goes: about a third on far data, a third on NetHack's code. Two fixes from it are in: a hand-written `draw()` that four models competed to write (the winner, gpt-6.3-astra's, is 2.36 times as fast), and bank plans that stop copying code from the REU while the Mines are built; q1, the Mines game, takes 14% less of the C64's time than before, and s1, where a pet searches for paths, 17% less now that the plan keeps those searches in one cartridge bank. The level is now kept in groups of 8 columns, so a sweep across the map touches a tenth of the pages it did: and its lists and flags now sit in ordinary memory: the comparison set takes 2-8% less again, and a game spent mostly travelling 23% less. With 12 pages of far cache instead of 8, it is 4-9% faster again, clearing vision's rows a page at a time saves up to 8% more, a dice roll without a 32-bit division about 1%, and saving a level without a bank switch for every byte up to 4% more, two smaller copies up to 1.8% again, and writing the message line a page at a time instead of a byte at a time up to 4.8% more, and keeping the level's column table in ordinary memory up to 8.0% more, and a save buffer and the display's small variables up to 2.8% more.

![Agent the Valkyrie on Dlvl 1 in x64sc, with her dog and gold nearby](docs/img/c64-dlvl1-2026-12-14.png)

**NetHack plays on the C128.** The whole of NetHack 3.4.3, compiled from its own C, runs in
x128 on a Magic Desk 128 cartridge with a 4 MB REU:

![The C128 game on Dlvl 2 after reading a scroll of gold detection (x128, 80-column VDC)](docs/img/c128-dlvl2-2026-11-25.png)

These have been played on it in VICE:
- character creation and Dlvl 1;
- walking, running, fighting and kills;
- eating, throwing, kicking, `#force` and `#loot`;
- reading, quaffing, engraving with and zapping a wand;
- praying;
- going down to Dlvl 2 and back up, with the old level restored as it was left;
- saving and restoring.

The C128's keypad and a joystick in port 2 move the hero; the stick still has to be tried on
real hardware or with a real stick in VICE. Each game starts the same for now (the clock is
fixed), so a recorded game replays key for key: that is how each new build is checked. It
also plays the same game as Unix NetHack built from the same source (`tools/parity/`,
ADR-0011): the same keys give the same screens and random numbers. A 2,001-command
wizard-mode game down to Dlvl 18 matches throughout (fc69, 2026-12-03), and so do eight
ordinary games, 3,967 commands, each to the hero's death. Each difference the comparison
found was a bug: five in the compiler (one of them in our own generated assembler, where it
overwrote code in the REU at start-up), and one 16-bit assumption in NetHack's own code. A
longer game, 4,001 commands down to Dlvl 35 and back up to Dlvl 10, now matches the host
throughout (fc80, 2026-12-05): Medusa's level, the first random mazes, the castle and the
Valley of the Dead. On the way: four more compiler bugs (one of them, an argument copy made a
loop that copied backwards, left a tunnel dug by a monster blocked to vision), the stack depth
of NetHack's recursive maze walk, the Valley's epitaphs, which ran the near heap out until
the engravings moved to the far heap, and the far heap itself, whose objects' space filled
with pages kept by sizes no longer used until it learnt to give them back.
Three more games of 3,000 commands as other roles followed (2026-12-06/07): two match
throughout (a Samurai to Dlvl 35, a dwarf Archeologist), after a vampire's potion of
healing that healed a page already moved out of RAM and a boulder that rolled 256 squares
(both compiler bugs), a 16-bit overflow in how laden a monster is, and a gnome's race entry
that crossed a page of far memory. The gnome Wizard parted at command 2,997 and the wizard-mode
game at 2,533, both because a giant's gems were made as scrolls and spellbooks: a compiler
pass rotated a loop's own counter (compat #115). With the fix (the far fork's far43, build
fc85) the gnome Wizard matches all 3,001 commands, as does every other game of the set, and
the wizard-mode game matches to 2,610, where the monsters' far space fills; since ADR-0012
(2026-12-08) a monster that finds the space full is not made, as when a level has no free
square, and the game plays on. On 2026-12-08 the five compiler fixes behind these games
joined the pinned compiler, then a sixth for branches in `__asm` (122 commits); the platform
builds and the whole C128 game are byte-identical with it. Two more joined on 2026-12-12
(126 commits), among them the parameter-forwarding fix BotHack's game called for. Two scripted games followed on
2026-12-10: a Tourist buying and selling in a Minetown shop, and one given the quest by its
leader; the C128 matches the host for every command of both.

How it fits (the C128 build, fc57):

| | |
|---|---|
| Game code, Oscar64 `-Os` | ≈ 1.2 MB, 108 / 108 source files compile |
| Code placement | 155 banks of 16 KB: 63 on the cartridge, 92 copied in from the REU (ADR-0008) |
| Large data (monsters, objects, the heap) | far spaces in the REU, through typed far pointers added to the compiler (ADR-0009) |
| Shared strings and `char` arrays | far characters in the C128's RAM bank 1, `$C100-$FBFF` (ADR-0010) |
| Near heap | 2,768 bytes (fc57); at most about 730 in use over a new game, 640 at rest |
| Linking the whole game | one Oscar64 run, peak 13.7 GB of RAM, so it runs on a desktop |

**The compiler.** Oscar64 is pinned at v1.32.273 plus 133 commits of fixes and features
(ADR-0007, `tools/oscar64-upstream/patches/pin/`). The far-data support is 27 more commits on
top (`patches/far-spaces/`). Each compiler bug found has a minimal repro: there are 129 in
`tests/oscar64-repros/`, catalogued in `docs/OSCAR64-COMPAT.md`. Nothing goes upstream until
the port is done.

**Still to come.**
- The rest of the game in play: special levels, the Mines, Sokoban, the quest, shops. The
  near heap used to run out on the first special level; since fc57 (T2.15) the Oracle's
  level loads, since fc59 Medusa's too (a compiler bug in our far-data fork and a KERNAL
  call, both fixed), and since fc62 the castle, the Valley, Sokoban and Minetown (an Oscar64
  bug that misread special levels' random entries, compat #101, and Minetown's rooms moved
  off the near heap). Since fc63 the Mines' end, the quest, Fort Ludios, Vlad's Tower and
  the Planes load too. fc63 also fixes an Oscar64 bug in every menu: a call to `add_menu()`
  could overwrite its caller's arguments (compat #102). Each was reached by wizard-mode
  teleport; none has been played through yet. Shops work: on 2026-12-01 Minetown's lighting
  store sold candles, bought one back, and kept a bill through a save and restore. fc64
  ends a panic within a panic with a key and a reset, as the game's own end does.
- Speed. Since 2026-11-27 the game runs at 2 MHz, and the port's own code (the RAM disk, the
  heap) is on cartridge banks instead of REU banks it had to be copied from, 16 KB at a time:
  start-up takes 1.9 s instead of 15.4, the first level 24.5 s instead of 81 at 1 MHz, and a
  replay of about 400 turns to Dlvl 2 388 s instead of 653 (`docs/data/speed-c128-2026-11-27.txt`).
  Next is play itself, where most bank loads now are.
- A real clock and seed (the decision is open in `docs/TO-DECIDE.md`), and
  persistence to disk.
- [C64 comparison games](docs/C64-SQUEEZE-PLAN.md) (ADR-0003).
  **The whole game now fits the C64** (2026-12-14): it links with every byte placed and a
  4 KB near heap. Getting there took 16,699 bytes out of the C64's RAM: the screen's data
  under the I/O chips, fewer cache frames and resident trampolines, the object name buffers
  and more strings in the character space, cold tables, the dungeon list and number
  formatting moved out to the REU or cartridge banks. The first run exposed a bug in the alignment menu.
  That menu is fixed in sq7d. The first [comparison with the host](docs/C64-SQUEEZE-PLAN.md#comparison-replays)
  matched character creation, then exposed a compiler bug that selected every destination
  in the wizard's level teleport menu. A workaround passed a reduced test of all 13
  shared trampolines in VICE, and with it the whole game replays that first comparison game,
  1,007 commands to Minetown, the same as on Linux. Twelve more comparison games since play
  the same too, the eight short ones to their deaths and four of 3,000 commands each.
  The wizard-mode game parted at command 2,582, where a priest of Moloch named in the
  hero's death came out as "unknown alignment": the compiler had passed a stale pointer
  (compat #126). With the fix (2026-12-15) it plays the same as on the C128, to 2,610,
  and BotHack's 19,744-command game below plays the same on the C64 to its end.
  The compiler fixes behind this are now in the pinned compiler (2026-12-18), and the C64
  and the C128, rebuilt with it, play every comparison game as before.
- Longer test games from a bot: BotHack, the only bot known to have ascended 3.4.3, plays the
  host build, and its games are replayed on the C128. The first, 19,744 commands to the
  death of the bot's Valkyrie on Dlvl 3 after 4,359 moves, now plays the same on the C128 as
  on Linux to its end, after it found two display faults and a shopkeeper named from a
  16-bit cut of the clock.
  The C64 platform build (`make`) and its self-tests stay working throughout.

Plan: [docs/PLAN.md](docs/PLAN.md) · next tasks: [docs/TASKS.md](docs/TASKS.md) ·
latest session: [docs/sessions/](docs/sessions/) · open questions:
[docs/TO-DECIDE.md](docs/TO-DECIDE.md).

## Quick start

```sh
tools/setup-arch.sh            # or tools/setup-ubuntu.sh
export PATH=$HOME/.local/bin:$PATH
make                           # the C64 platform build -> build/nethack-ef.crt
make prg128                    # the C128 platform build -> build/nethack128.prg
make test                      # 6 headless VICE self-tests (C64 prg/EF x REU sizes, C128)
make run                       # the platform demo in VICE (hjklyubn, s/c/r = REU stash/clear/restore)
make port-tree                 # NetHack source -> port/ (ANSI, Oscar64-normalised)
tools/host-build.sh && tests/host_smoke.py   # port/ still plays as Linux NetHack
```

`make`, `make prg128` and `make test` build the hardware layer and its self-tests, not
the game. Use `tools/bank/build_c64.py` with the far-spaces compiler for whole-game builds
(`--hal c64` or `--target c128 --hal c128`, with the corresponding bank plan and far options). It needs a machine with more than 16 GB of RAM; see T2.13 in
`docs/TASKS.md`. To play a linked build in a VICE window, run `tools/play_c128.py`
(x128, a 4 MB REU; saves are kept in `build/play-c128/` between runs).

## Map

```
AGENTS.md / CLAUDE.md   instructions for Codex / Claude Code
src/                    platform code (Oscar64)   src/hal/ = hardware layer (C64 + C128)
port/                   the NetHack source we change   port/sys/c64/ = our system and window port
tools/                  vice.py (drive VICE), bank/ (bank planner and whole-game build),
                        oscar64-upstream/ (the pinned compiler's patches), measure/,
                        kr2ansi.py, oscar_normalize.py, setup scripts
tests/                  run_selftests.py (VICE), oscar64-repros/, host_smoke.py, spikes/
upstream/               pristine NetHack 3.4.3 tarball (read-only)
docs/                   PLAN, TASKS, TO-DECIDE, ARCHITECTURE, HARDWARE, OSCAR64-COMPAT,
                        BANKING-SPIKE, RAM-PLAN, NETHACK-SURVEY, TOOLCHAIN, VICE-AUTOMATION,
                        AGENT-WORKFLOW, FEATURES, decisions/ (ADRs), sessions/ (handoff notes), data/
```

## Licence

Our own code (src/, tools/, tests/, docs/): choose before publishing (MIT
suggested). NetHack and everything derived from it (port/, cartridge
images) is under the NetHack General Public License — see `upstream/README.md`.
The 4x8 font in `tools/mkfont4x8.py` is original to this project.
