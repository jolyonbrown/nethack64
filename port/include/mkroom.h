/*	SCCS Id: @(#)mkroom.h	3.4	1992/11/14	*/
/* Copyright (c) Stichting Mathematisch Centrum, Amsterdam, 1985. */
/* NetHack may be freely redistributed.  See license for details. */

#ifndef MKROOM_H
#define MKROOM_H

/* mkroom.h - types and structures for room and shop initialization */

struct mkroom_s {
	schar lx,hx,ly,hy;	/* usually xchar, but hx may be -1 */
	schar rtype;		/* type of room (zoo, throne, etc...) */
	schar rlit;		/* is the room lit ? */
	schar doorct;		/* door count */
	schar fdoor;		/* index for the first door of the room */
	schar nsubrooms;	/* number of subrooms */
	boolean irregular;	/* true if room is non-rectangular */
	struct mkroom_s *sbrooms[MAX_SUBROOMS];  /* Subrooms pointers */
	struct monst_s *resident; /* priest/shopkeeper/guard for this room */
#ifdef NH_FAR_GLOBS
	uchar	mkroom_pad_c64[4];	/* 64 bytes: an entry keeps to a page (c64conf.h) */
#endif
};
#ifdef NH_FAR_GLOBS
static_assert(sizeof (struct mkroom_s) == 64, "struct mkroom_s is 64 bytes in the far build");
#pragma farspace(4, mkroom_s)
#endif

struct shclass {
	const char *name;	/* name of the shop type */
	char	symb;		/* this identifies the shop type */
	int	prob;		/* the shop type probability in % */
	schar	shdist;		/* object placement type */
#define D_SCATTER	0	/* normal placement */
#define D_SHOP		1	/* shop-like placement */
#define D_TEMPLE	2	/* temple-like placement */
	struct itp {
	    int iprob;		/* probability of an item type */
	    int itype;	/* item type: if >=0 a class, if < 0 a specific item */
	} iprobs[5];
	const char * const *shknms;	/* list of shopkeeper names for this type */
#ifdef NH_FAR_MISC
	char	nh_pad[32 - 28];	/* T2.13: 32 bytes, so that no entry crosses a page */
#endif
};
#ifdef NH_FAR_MISC
/* T2.13: shknam.c's shtypes[] in far space 5 (c64conf.h), reached through pointers to its
 * entries (shknam.c's shkinit(), mkshobj_at()) and by index */
#pragma farspace(5, shclass)
#endif

#ifdef NH_FAR_GLOBS
#pragma data(farglob)
#endif
extern NEARDATA struct mkroom_s rooms[(MAXNROFROOMS+1)*2];
#ifdef NH_FAR_GLOBS
#pragma data(data)
#endif
extern NEARDATA struct mkroom_s* subrooms;
/* the normal rooms on the current level are described in rooms[0..n] for
 * some n<MAXNROFROOMS
 * the vault, if any, is described by rooms[n+1]
 * the next rooms entry has hx -1 as a flag
 * there is at most one non-vault special room on a level
 */

extern struct mkroom_s *dnstairs_room, *upstairs_room, *sstairs_room;

#ifdef NH_FAR_GLOBS
#pragma data(farglob)		/* as decl.c defines it (T2.13) */
#endif
extern NEARDATA coord doors[DOORMAX];
#ifdef NH_FAR_GLOBS
#pragma data(data)
#endif

/* values for rtype in the room definition structure */
#define OROOM		 0	/* ordinary room */
#define COURT		 2	/* contains a throne */
#define SWAMP		 3	/* contains pools */
#define VAULT		 4	/* contains piles of gold */
#define BEEHIVE		 5	/* contains killer bees and royal jelly */
#define MORGUE		 6	/* contains corpses, undead and ghosts */
#define BARRACKS	 7	/* contains soldiers and their gear */
#define ZOO		 8	/* floor covered with treasure and monsters */
#define DELPHI		 9	/* contains Oracle and peripherals */
#define TEMPLE		10	/* contains a shrine */
#define LEPREHALL	11	/* leprechaun hall (Tom Proudfoot) */
#define COCKNEST	12	/* cockatrice nest (Tom Proudfoot) */
#define ANTHOLE		13	/* ants (Tom Proudfoot) */
#define SHOPBASE	14	/* everything above this is a shop */
#define ARMORSHOP	15	/* specific shop defines for level compiler */
#define SCROLLSHOP	16
#define POTIONSHOP	17
#define WEAPONSHOP	18
#define FOODSHOP	19
#define RINGSHOP	20
#define WANDSHOP	21
#define TOOLSHOP	22
#define BOOKSHOP	23
#define UNIQUESHOP	24	/* shops here & above not randomly gen'd. */
#define CANDLESHOP	24
#define MAXRTYPE	24	/* maximum valid room type */

/* Special type for search_special() */
#define ANY_TYPE	(-1)
#define ANY_SHOP	(-2)

#define NO_ROOM		0	/* indicates lack of room-occupancy */
#define SHARED		1	/* indicates normal shared boundary */
#define SHARED_PLUS	2	/* indicates shared boundary - extra adjacent- * square searching required */

#define ROOMOFFSET	3	/* * (levl[x][NH_LY(y)].roomno - ROOMOFFSET) gives * rooms[] index, for inside-squares and * non-shared boundaries. */

#define IS_ROOM_PTR(x)		((x) >= rooms && (x) < rooms + MAXNROFROOMS)
#define IS_ROOM_INDEX(x)	((x) >= 0 && (x) < MAXNROFROOMS)
#define IS_SUBROOM_PTR(x)	((x) >= subrooms && \
				 (x) < subrooms + MAXNROFROOMS)
#define IS_SUBROOM_INDEX(x)	((x) > MAXNROFROOMS && (x) < (MAXNROFROOMS*2))
#define ROOM_INDEX(x)		((x) - rooms)
#define SUBROOM_INDEX(x)	((x) - subrooms)
#define IS_LAST_ROOM_PTR(x)	(ROOM_INDEX(x) == nroom)
#define IS_LAST_SUBROOM_PTR(x)	(!nsubroom || SUBROOM_INDEX(x) == nsubroom)

#endif /* MKROOM_H */
