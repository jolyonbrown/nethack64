/*	SCCS Id: @(#)engrave.h	3.4	1991/07/31	*/
/* Copyright (c) Stichting Mathematisch Centrum, Amsterdam, 1985. */
/* NetHack may be freely redistributed.  See license for details. */

#ifndef ENGRAVE_H
#define ENGRAVE_H

struct engr_s {
	struct engr_s *nxt_engr;
	char *engr_txt;
	xchar engr_x, engr_y;
	unsigned engr_lth;	/* for save & restore; not length of text */
	long engr_time;		/* moment engraving was (will be) finished */
	xchar engr_type;
#define DUST	   1
#define ENGRAVE    2
#define BURN	   3
#define MARK	   4
#define ENGR_BLOOD 5
#define HEADSTONE  6
#define N_ENGRAVE  6
};

#ifdef NH_FAR_HEAP_SPACES
/* The engravings are on the far heap, space 7, with the monsters (c64heap.c, c64conf.h):
 * the Valley's graveyards, a headstone with its epitaph on one square in five, ran the
 * C128's 2.8 KB near heap out (fc75).  Space 8 has no room for them: the castle's
 * storerooms and garrison filled all of it, and fc77, with the engravings there, panicked
 * making the castle's kelp, while the monsters had 93 of their 128 pages free.  engr_txt
 * keeps the text's far address, and its bytes are reached one at a time through struct
 * engr_ch, also in space 7: each access translates its own page, so a text may run on
 * past a page. */
struct engr_ch { char c; };
#define ENGR_CH(t, n)	(((struct engr_ch *) ((unsigned) (t) + (unsigned) (n)))->c)
#define ENGR_TXTADDR(ep) ((char *) ((unsigned) (ep) + (unsigned) sizeof(struct engr_s)))
#define newengr(lth) \
	((struct engr_s *) (unsigned) nh_monalloc((unsigned)(lth) + sizeof(struct engr_s)))
/* 0 when the space is full (ADR-0012) */
#define newengr_try(lth) \
	((struct engr_s *) (unsigned) nh_montry((unsigned)(lth) + sizeof(struct engr_s)))
#define dealloc_engr(engr) nh_monfree((struct monst_s *) (unsigned) (engr), \
	(unsigned) sizeof(struct engr_s) + (engr)->engr_lth)
#else
#define ENGR_CH(t, n)	((t)[n])
#define ENGR_TXTADDR(ep) ((char *) ((ep) + 1))
#define newengr(lth) (struct engr_s *)alloc((unsigned)(lth) + sizeof(struct engr_s))
#define newengr_try(lth) newengr(lth)
#define dealloc_engr(engr) free((genericptr_t) (engr))
#endif

#endif /* ENGRAVE_H */
