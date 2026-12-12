/*	c64heap.c	NetHack 3.4.3 for the Commodore 64 and C128 (Oscar64)	*/
/* NetHack may be freely redistributed.  See license for details. */

/*
 * The far heap (T2.14, ADR-0009 point 7): the level's monsters (and engravings) come from
 * far space 7 and its objects from far space 8 (c64conf.h, NH_FAR_HEAP), each the pages $80-$FF of its
 * space: 32 KB, kept in the REU and reached through the far runtime's page cache.  The host
 * games' near heap peaked at 11-24 KB in C64 bytes (docs/data/heap-peak-2026-11-22.txt),
 * which the resident side has no room for.
 *
 * A block of up to 256 bytes comes from a slab: pages of one 8-byte size class, a freed
 * block of the class first.  No such block crosses a page, so one translation serves all
 * of a monster's or an object's fields (ADR-0009 point 5).  A larger block (a shopkeeper
 * with its bill, 2,378 B; a vault guard, 397 B) takes whole pages from the top of the
 * space: the compiler translates each access to a struct larger than a page by itself.
 * A freed block goes back to its class, a large block's pages back to the space.  The free
 * lists are kept in the free blocks themselves.
 *
 * A page of a class goes back to the space when the space runs out and all its blocks are
 * free (nh_hreclaim()).  Until fc79 a page stayed with its class: in a long game (the
 * comparison game w4, 3,607 commands, after the castle's storerooms) every page of space 8
 * belonged to some class, many of them holding nothing but free blocks, and a corpse with
 * its monster's traits (128 bytes) found no page: "Object space full".  So each page has a
 * byte in a table of pages (in space 7's first page, so that the near side stays these
 * small tables): a slab page's count of blocks in use, or NH_PG_FREE, or NH_PG_NONE.
 *
 * The size freed is the size the caller computes from the block (monst.h's and obj.h's
 * macros: the struct, the extension, the name), as allocated.  A name shortened in place
 * (mon.c's newcham(), which drops an endgame player-monster's rank) only returns the block
 * to a smaller class, which then serves smaller requests from it: safe.
 */
#include "hack.h"

#ifdef NH_FAR_HEAP_SPACES
#include "eshk.h"
#include "vault.h"

/* A block larger than a page starts at a page, and the far types inside one keep their
 * entries within pages: a shopkeeper's bill entries (16 bytes from a multiple of 16) and
 * a vault guard's fake corridor (4 bytes from a multiple of 4), both after the monster's
 * struct (eshk.h, vault.h; ADR-0009 point 5).  Oscar64 accepts a negative array size
 * (compat #75), so static_assert. */
static_assert(sizeof (struct bill_x) == 16, "struct bill_x is 16 bytes (T2.14)");
static_assert((offsetof(struct monst_s, mextra) + offsetof(struct eshk_s, bill)) % 16 == 0,
	      "a shopkeeper's bill[] starts at a multiple of 16 in its block (T2.14)");
static_assert(sizeof (struct fakecorridor) == 4, "struct fakecorridor is 4 bytes (T2.14)");
static_assert((offsetof(struct monst_s, mextra) + offsetof(struct egd, fakecorr)) % 4 == 0,
	      "a guard's fakecorr[] starts at a multiple of 4 in its block (T2.14)");

/* a free block's link: its first two bytes, which no page boundary splits (a block starts
 * at a multiple of 8 in its page, or at a page) */
struct nh_hw7 { unsigned w; };
struct nh_hw8 { unsigned w; };
/* the table of pages: space 7's page $80, the bytes 0-127 for space 7's pages $80-$FF and
 * 128-255 for space 8's */
struct nh_hb7 { unsigned char b; };
#pragma farspace(7, nh_hw7, nh_hb7)
#pragma farspace(8, nh_hw8)

#define NH_HCLASSES	33	/* 8-byte classes up to 256 bytes; class 0 unused */
#define NH_PG_FREE	0xfe	/* given back: a slab page's blocks all free, or a large block's */
#define NH_PG_NONE	0xff	/* not a slab page: unused (lo..hi-1), a large block's, the table */
				/* 0-32: a slab page, its blocks in use */

struct nh_heap {
	unsigned freel[NH_HCLASSES];	/* each class's first free block (a far address), 0 none */
	unsigned cur[NH_HCLASSES];	/* where the class's current page has room, 0 none */
	unsigned lo, hi;		/* the pages lo..hi-1 are unused: slabs from lo up, large
					   blocks from hi down; both 0 until the first call */
};

#ifdef NH_FAR_DEFAULT
#pragma near(nh_heaps)		/* reached through a pointer (T2.14) */
#endif
static struct nh_heap nh_heaps[2];	/* space 7, space 8 */

static unsigned
nh_hget(int sp, unsigned a)
{
	return sp ? ((struct nh_hw8 *) a)->w : ((struct nh_hw7 *) a)->w;
}

static void
nh_hput(int sp, unsigned a, unsigned v)
{
	if (sp)
		((struct nh_hw8 *) a)->w = v;
	else
		((struct nh_hw7 *) a)->w = v;
}

/* page p's byte in the table of pages */
static struct nh_hb7 *
nh_pg(int sp, unsigned p)
{
	return (struct nh_hb7 *) (0x8000u + ((unsigned) sp << 7) + (p & 0x7f));
}

/* give back the slab pages whose blocks are all free: out of their classes' free lists,
 * and out of their classes' current page */
static void
nh_hreclaim(int sp)
{
	struct nh_heap *h = &nh_heaps[sp];
	unsigned a, prev, next, p;
	int c;

	for (c = 1; c < NH_HCLASSES; c++) {
		prev = 0;
		for (a = h->freel[c]; a; a = next) {
			next = nh_hget(sp, a);
			if (nh_pg(sp, a >> 8)->b == 0) {
				if (prev)
					nh_hput(sp, prev, next);
				else
					h->freel[c] = next;
			} else
				prev = a;
		}
		if ((a = h->cur[c]) != 0 && nh_pg(sp, a >> 8)->b == 0)
			h->cur[c] = 0;
	}
	for (p = 0x80; p < 0x100; p++)
		if (nh_pg(sp, p)->b == 0)
			nh_pg(sp, p)->b = NH_PG_FREE;
}

/* the first of n unused pages (slabs: n is 1), marked NH_PG_NONE, or 0 */
static unsigned
nh_hpages(int sp, unsigned n)
{
	struct nh_heap *h = &nh_heaps[sp];
	unsigned p, k;
	int pass;

	if (h->hi - h->lo >= n) {
		if (n == 1)
			return h->lo++;
		h->hi -= n;
		return h->hi;
	}
	/* the first run of n given-back pages; if none, give back what can be, once */
	for (pass = 0; pass < 2; pass++) {
		k = 0;
		for (p = 0x80; p < 0x100; p++) {
			if (nh_pg(sp, p)->b != NH_PG_FREE)
				k = 0;
			else if (++k == n) {
				p -= n - 1;
				for (k = 0; k < n; k++)
					nh_pg(sp, p + k)->b = NH_PG_NONE;
				return p;
			}
		}
		if (!pass)
			nh_hreclaim(sp);
	}
	return 0;
}

/* a far address in space 7 (sp 0) or 8 (sp 1) for n bytes, or 0 */
static unsigned
nh_halloc(int sp, unsigned n)
{
	struct nh_heap *h = &nh_heaps[sp];
	unsigned a, sz, p;
	int c;

	if (!h->hi) {
		for (p = 0x80; p < 0x100; p++)
			nh_pg(sp, p)->b = NH_PG_NONE;
		h->lo = sp ? 0x80 : 0x81;	/* space 7's page $80 is the table */
		h->hi = 0x100;
	}
	if (!n)
		n = 1;
	if (n <= 256) {
		c = (int) ((n + 7) >> 3);
		sz = (unsigned) c << 3;
		if ((a = h->freel[c]) != 0)
			h->freel[c] = nh_hget(sp, a);
		else {
			if ((a = h->cur[c]) == 0) {
				if ((p = nh_hpages(sp, 1)) == 0)
					return 0;
				nh_pg(sp, p)->b = 0;
				a = p << 8;
			}
			/* room for another block of the class in this page? */
			h->cur[c] = ((a + sz) & 0xff) && ((a + sz) & 0xff) + sz <= 256 ? a + sz : 0;
		}
		nh_pg(sp, a >> 8)->b++;
		return a;
	}
	return (p = nh_hpages(sp, (n + 255) >> 8)) != 0 ? p << 8 : 0;
}

static void
nh_hfree(int sp, unsigned a, unsigned n)
{
	struct nh_heap *h = &nh_heaps[sp];
	struct nh_hb7 *pg;
	unsigned pages, k;
	int c;

	pg = nh_pg(sp, a >> 8);
	if (a < 0x8000 || (n <= 256 && (pg->b == 0 || pg->b >= NH_PG_FREE)))
		panic("far heap %d: freeing a block not in use (%04x, %u bytes)", sp + 7, a, n);
	if (!n)
		n = 1;
	if (n <= 256) {
		c = (int) ((n + 7) >> 3);
		nh_hput(sp, a, h->freel[c]);
		h->freel[c] = a;
		pg->b--;
		return;
	}
	pages = (n + 255) >> 8;
	if ((a >> 8) == h->hi)
		h->hi += pages;		/* next to the unused pages: give them back */
	else
		for (k = 0; k < pages; k++)
			nh_pg(sp, (a >> 8) + k)->b = NH_PG_FREE;
}

struct monst_s *
nh_monalloc(unsigned n)
{
	unsigned a = nh_halloc(0, n);

	if (!a)
		panic("Monster space full; cannot get %u bytes", n);
	return (struct monst_s *) a;
}

/* ADR-0012: a new monster, a monster's new copy or an engraving that finds space 7 full is
 * not made: 0, and the caller goes on as when 3.4.3's makemon() finds no free square.
 * Restoring a level keeps nh_monalloc()'s panic: a level that was saved fitted. */
struct monst_s *
nh_montry(unsigned n)
{
	return (struct monst_s *) nh_halloc(0, n);
}

void
nh_monfree(struct monst_s *m, unsigned n)
{
	nh_hfree(0, (unsigned) m, n);
}

struct obj_s *
nh_objalloc(unsigned n)
{
	unsigned a = nh_halloc(1, n);

	if (!a)
		panic("Object space full; cannot get %u bytes", n);
	return (struct obj_s *) a;
}

void
nh_objfree(struct obj_s *o, unsigned n)
{
	nh_hfree(1, (unsigned) o, n);
}

/* the tty port's menu items (wintty.h), each with its string, from the objects' space:
 * a menu is short-lived, and the near heap cannot hold a long one */
struct tty_mi;

struct tty_mi *
nh_mialloc(unsigned n)
{
	unsigned a = nh_halloc(1, n);

	if (!a)
		panic("Object space full; cannot get %u bytes", n);
	return (struct tty_mi *) a;
}

void
nh_mifree(struct tty_mi *m, unsigned n)
{
	nh_hfree(1, (unsigned) m, n);
}

/* the message window's history lines (wintty.h), from the objects' space too */
struct tty_msg;

struct tty_msg *
nh_msgalloc(unsigned n)
{
	unsigned a = nh_halloc(1, n);

	if (!a)
		panic("Object space full; cannot get %u bytes", n);
	return (struct tty_msg *) a;
}

void
nh_msgfree(struct tty_msg *m, unsigned n)
{
	nh_hfree(1, (unsigned) m, n);
}

/* the dungeon's special levels and branches (dungeon.h: NH_DGNALLOC), from the objects'
 * space too: about 950 bytes for the whole game, which left the near heap too little to
 * load a special level's description (fc55: the Oracle's, "cannot get 14 bytes") */
unsigned
nh_dgnalloc(unsigned n)
{
	unsigned a = nh_halloc(1, n);

	if (!a)
		panic("Object space full; cannot get %u bytes", n);
	return a;
}

void
nh_dgnfree(unsigned a, unsigned n)
{
	nh_hfree(1, a, n);
}

#endif /* NH_FAR_HEAP_SPACES */

#ifdef NH_HEAPWATCH
/* The near heap's low-water marks, for measurement builds only: the least free in all and
 * the least largest free block seen after any malloc() (alloc() and decl.c's name ring are
 * its only callers), to size the C64's near heap from replays (docs/C64-SQUEEZE-PLAN.md,
 * step 3).  Oscar64's free list (stdlib.c): HeapNode, then blocks of {next, end}. */
extern struct Heap { struct Heap *next, *end; } HeapNode;
#ifdef NH_FAR_DEFAULT
#pragma near(nh_heap_low, nh_heap_lowblk)	/* read by the replay from near RAM */
#endif
unsigned nh_heap_low = 0xffff, nh_heap_lowblk = 0xffff;

void
nh_heapwatch()
{
	unsigned total = 0, big = 0, n;
	struct Heap *h = HeapNode.next;

	while (h) {
		n = (unsigned) ((char *) h->end - (char *) h);
		total += n;
		if (n > big)
			big = n;
		h = h->next;
	}
	if (total < nh_heap_low)
		nh_heap_low = total;
	if (big < nh_heap_lowblk)
		nh_heap_lowblk = big;
}
#endif
