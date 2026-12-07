/*	SCCS Id: @(#)spell.h	3.4	1995/06/01	*/
/* Copyright 1986, M. Stephenson				  */
/* NetHack may be freely redistributed.  See license for details. */

#ifndef SPELL_H
#define SPELL_H

struct spell_s {
    short	sp_id;			/* spell id (== object.otyp) */
    xchar	sp_lev;			/* power level */
    int		sp_know;		/* knowlege of spell */
#ifdef NH_FAR_GLOBS
    /* 8 bytes in the C64's far build: spl_book[] is far, and dovspell() swaps whole
     * entries, so an entry must keep to a page (5-byte entries crossed: T2.15) */
    char	sp_pad_c64[8 - 5];
#endif
};
#ifdef NH_FAR_GLOBS
static_assert(sizeof (struct spell_s) == 8, "struct spell_s is 8 bytes in the far build");
#endif

/* levels of memory destruction with a scroll of amnesia */
#define ALL_MAP		0x1
#define ALL_SPELLS	0x2

#define decrnknow(spell)	spl_book[spell].sp_know--
#define spellid(spell)		spl_book[spell].sp_id
#define spellknow(spell)	spl_book[spell].sp_know

#endif /* SPELL_H */
