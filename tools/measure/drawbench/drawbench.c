/*
 * drawbench.c - the 80-column screen's draw() against a candidate draw_new(), in Oscar64's
 * own emulator (docs/C64-PROFILE.md, the assembler bake-off).
 *
 *   tools/measure/drawbench/run.sh CANDIDATE.c
 *
 * run.sh builds it twice: the check set below (any character, any attribute, out-of-range
 * cells), where the sums must agree, and with -dDRAWBENCH_PLAY the timing set (the calls
 * the game makes), where they must agree too and the cycles are counted.
 *
 * The real src/hal/screen80.c is included, so its static draw() is the reference as the game
 * has it. The candidate file defines
 *
 *   void draw_new(char x, char y, char c, char attr);
 *
 * with draw()'s meaning (screen80.c). Both are fed the same N pseudo-random calls (every x
 * and y, out-of-range ones too, any character, the attributes the game uses: a colour 0-15,
 * a colour with S80_REVERSE, KEEP_ATTR, FLIP_ATTR) from the same pseudo-random screen, and
 * the four areas they write (the colour matrix, the text shadow, the inverse flags, the
 * bitmap) are summed afterwards. The screen they start from is consistent, as the game's
 * always is: the bitmap shows each cell's character and inverse flag. main() returns 0 if the sums agree, 1 if they do not.
 * -ep's profile gives each one's cycles. The emulator's memory is plain RAM, so $01 changes
 * nothing there: this checks what the routine writes, VICE checks it as the C64 runs it.
 */
#include <stdio.h>
#include "screen80-c.c"	/* the C draw() of 2026-12-26, before the bake-off: the yardstick */

#define N 4000

static unsigned long seed;

static unsigned rnd(void)
{
	seed = seed * 1103515245UL + 12345UL;
	return (unsigned)(seed >> 16);
}

/* the areas, filled from the generator: a screen in some state the game could leave */
static void fill(void)
{
	char *p;
	unsigned i;

	seed = 4711;
	p = (char *)MATRIX;
	for (i = 0; i < 1000; i++)
		p[i] = (char)rnd();
	p = (char *)TEXT;
	for (i = 0; i < 2000; i++)
		p[i] = (char)rnd();
	p = (char *)INVERSE;
	for (i = 0; i < 250; i++)
		p[i] = (char)rnd();
	/* the bitmap as the game keeps it: each cell's glyph drawn from the text shadow and
	   the inverse flag, so a routine may skip a call that would
	   change nothing; the emulator's RAM is plain, so C may read the shadow here */
	for (i = 0; i < 2000; i++)
	{
		char t = ((char *)TEXT)[i], g = (t < 32 || t > 127) ? '?' : t;
		char mask = (i & 1) ? 0x0f : 0xf0, r;
		char inv = (((char *)INVERSE)[i >> 3] >> (i & 7)) & 1;
		char *cell = (char *)BITMAP + (i >> 1) * 8;

		for (r = 0; r < 8; r++)
		{
			char bits = font4x8[(g - 32) * 8 + r] & mask;

			if (inv)
				bits ^= mask;
			cell[r] = (cell[r] & ~mask) | bits;
		}
	}
}

static unsigned long sum(void)
{
	unsigned long s = 0;
	const char *p;
	unsigned i;

	p = (const char *)MATRIX;
	for (i = 0; i < 1000; i++)
		s = (s << 1 | s >> 31) ^ p[i];
	p = (const char *)TEXT;
	for (i = 0; i < 2000; i++)
		s = (s << 1 | s >> 31) ^ p[i];
	p = (const char *)INVERSE;
	for (i = 0; i < 250; i++)
		s = (s << 1 | s >> 31) ^ p[i];
	p = (const char *)BITMAP;
	for (i = 0; i < 8000; i++)
		s = (s << 1 | s >> 31) ^ p[i];
	return s;
}

static char cx[N], cy[N], cc[N], ca[N];

static void calls(void)
{
	unsigned i;

	seed = 1234;
#ifdef DRAWBENCH_PLAY
	/* the timing set: as the game calls it, through s80_putca (port/sys/c64/video.c), so a
	   colour with S80_REVERSE now and then, never KEEP_ATTR or FLIP_ATTR; printable
	   characters, a third of them spaces (a line cleared, a message padded) */
	for (i = 0; i < N; i++)
	{
		unsigned r = rnd(), k = rnd();

		/* 47% of the game's calls change nothing (the same character, colour and inverse
		   flag as the cell has: a status line written again; counted in n5's first 60
		   commands, docs/C64-PROFILE.md): a recent call again */
		if (i > 0 && r % 100 < 47)
		{
			unsigned j = i - 1 - k % (i < 64 ? i : 64);

			cx[i] = cx[j];
			cy[i] = cy[j];
			cc[i] = cc[j];
			ca[i] = ca[j];
			continue;
		}
		cx[i] = (char)(r % 80);
		cy[i] = (char)((r >> 8) % 25);
		cc[i] = (k & 3) == 0 ? ' ' : (char)(33 + (k >> 2) % 94);
		ca[i] = (char)(((k >> 9) & 15) | ((k >> 13) % 20 == 0 ? S80_REVERSE : 0));
	}
	return;
#endif
	for (i = 0; i < N; i++)
	{
		unsigned r = rnd(), k = rnd() & 31;

		cx[i] = (char)(r % 84);		/* a few beyond the right edge */
		cy[i] = (char)((r >> 8) % 27);	/* and beyond the bottom */
		cc[i] = (char)rnd();
		ca[i] = k < 12 ? (char)(k & 15) : k < 22 ? (char)(S80_REVERSE | (k & 15))
		      : k < 28 ? KEEP_ATTR : FLIP_ATTR;
	}
	/* the corners, exactly */
	cx[0] = 0; cy[0] = 0; cx[1] = 79; cy[1] = 24; cx[2] = 80; cy[2] = 0; cx[3] = 0; cy[3] = 25;
}

#include "candidate.c"	/* run.sh copies the candidate here */

int main(void)
{
	unsigned long a, b;
	unsigned i;

	calls();
	fill();
	for (i = 0; i < N; i++)
		draw(cx[i], cy[i], cc[i], ca[i]);
	a = sum();
	fill();
	for (i = 0; i < N; i++)
		draw_new(cx[i], cy[i], cc[i], ca[i]);
	b = sum();
	printf("REFERENCE %08LX CANDIDATE %08LX %s\n", a, b, a == b ? "SAME" : "DIFFERENT");
	return a == b ? 0 : 1;
}
