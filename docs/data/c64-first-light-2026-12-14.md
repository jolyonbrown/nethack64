# sq7c in x64sc, 2026-12-14

Captured with `tools/vice.py screen` on port 6517. Blank rows between
groups are condensed below. The [VIC-II screenshot](../img/c64-dlvl1-2026-12-14.png)
shows the original layout. All screens are from unchanged sq7c except
the last, which uses a diagnostic copy of the REU image.

## Title and name prompt

```text
NetHack, Copyright 1985-2003
         By Stichting Mathematisch Centrum and M. Stephenson.
         See license for details.

Who are you?
```

## After `Agent` and Return

```text
NetHack, Copyright 1985-2003
         By Stichting Mathematisch Centrum and M. Stephenson.
         See license for details.

Who are you? Agent

Shall I pick a character's race, role, gender and alignment for you? [ynq]
```

## After `n`

```text
Choosing Character's Role                       Pick a role for your character

                                                a - an Archeologist
                                                b - a Barbarian
                                                c - a Caveman/Cavewoman
                                                h - a Healer
                                                k - a Knight
                                                m - a Monk
                                                p - a Priest/Priestess
                                                r - a Rogue
                                                R - a Ranger
                                                s - a Samurai
                                                t - a Tourist
                                                v - a Valkyrie
                                                w - a Wizard
                                                * - Random
                                                q - Quit
                                                (end)
```

## After `v`

```text
Choosing Race                                   Pick the race of your Valkyrie

                                                h - human
                                                d - dwarf
                                                * - Random
                                                q - Quit
                                                (end)
```

## After `h` — broken menu

```text
Choosing Alignment                   Pick the alignment of your human Valkyrie

                                     e - e
                                     m - ma
                                     * - Random
                                     q - Quit
                                     (end)
```

## After `e`, the first choice on sq7c

```text
                       It is written in the Book of Tyr:

                           After the Creation, the cruel god Moloch rebelled
                           against the authority of Marduk the Creator.
                           Moloch stole from Marduk the most powerful of all
                           the artifacts of the gods, the Amulet of Yendor,
                           and he hid it in the dark cavities of Gehennom, the
                           Under World, where he now lurks, and bides his time.

                       Your god Tyr seeks to possess the Amulet, and with it
                       to gain deserved ascendance over the other gods.

                       You, a newly trained Stripling, have been heralded
                       from birth as the instrument of Tyr.  You are destined
                       to recover the Amulet for your deity, or die in the
                       attempt.  Your hour of destiny has come.  For the sake
                       of us all:  Go bravely with Tyr!
                       --More--
                                                                   |...d...|
                                                                   |(...@.$|
                                                                   ---------

Agent the Stripling         St:18/02 Dx:15 Co:16 In:8 Wi:8 Ch:10  Lawful
Dlvl:1  $:0  HP:16(16) Pw:2(2) AC:6  Exp:1
```

## After Space

```text
Velkommen Agent, welcome to NetHack!  You are a lawful human Valkyrie.

                                                                   --+------
                                                                   -.......|
                                                                   |...d...|
                                                                   |(...@.$|
                                                                   ---------

Agent the Stripling         St:18/02 Dx:15 Co:16 In:8 Wi:8 Ch:10  Lawful
Dlvl:1  $:0  HP:16(16) Pw:2(2) AC:6  Exp:1
```

## After `ll`

```text
28 gold pieces.

                                                                   --+------
                                                                   -.......|
                                                                   |.......|
                                                                   |(...d.@|
                                                                   ---------

Agent the Stripling         St:18/02 Dx:15 Co:16 In:8 Wi:8 Ch:10  Lawful
Dlvl:1  $:28 HP:16(16) Pw:2(2) AC:6  Exp:1
```

## After `kkh`

```text
                                                                   --+------
                                                                   -.....@.|
                                                                   |.....d.|
                                                                   |(...<..|
                                                                   ---------

Agent the Stripling         St:18/02 Dx:15 Co:16 In:8 Wi:8 Ch:10  Lawful
Dlvl:1  $:28 HP:16(16) Pw:2(2) AC:6  Exp:1
```

## After `i`

```text
                                    Weapons
                                    a - a +1 long sword (weapon in hand)
                                    b - a +0 dagger
                                    Armor
                                    c - a blessed +3 small shield (being worn)
                                    Comestibles
                                    d - an uncursed food ration
                                    (end)

                                                                   --+------
                                                                   -.....@.|
                                                                   |.....d.|
                                                                   |(...<..|
                                                                   ---------

Agent the Stripling         St:18/02 Dx:15 Co:16 In:8 Wi:8 Ch:10  Lawful
Dlvl:1  $:28 HP:16(16) Pw:2(2) AC:6  Exp:1
```

## Second boot with `Agent`, Return, `y` and Space

```text
Velkommen Agent, welcome to NetHack!  You are a neutral human Valkyrie.

    ---
     $+
     .|
     .
     .

  -.-.-
  |dd$|
  |...|
  |..d+
  |..@|
  |...|
  -----

Agent the Stripling         St:18/04 Dx:11 Co:15 In:7 Wi:9 Ch:9  Neutral
Dlvl:1  $:0  HP:16(16) Pw:2(2) AC:6  Exp:1
```

## Diagnostic REU only — after `n`, `v`, `h`

```text
Choosing Alignment                   Pick the alignment of your human Valkyrie

                                     l - lawful
                                     n - neutral
                                     * - Random
                                     q - Quit
                                     (end)
```
