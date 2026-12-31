/*	c64tty.c	NetHack 3.4.3 for the Commodore 64 and C128 (Oscar64)	*/
/* NetHack may be freely redistributed.  See license for details. */

/*
 * The tty port's terminal set-up and its keys (NO_TERMS), as
 * sys/share/pctty.c is MS-DOS's: wintty.c calls gettty() and setftty()
 * when it starts, settty() when it ends, and tgetch() for every key
 * (tty_nhgetch).  The keys come from the HAL (src/hal/sys.h): the KERNAL's
 * buffer on a C64, the buffer and the keyboard matrix on a C128, as ASCII,
 * the cursor keys as the vi-keys and DEL as '\b' (sys_waitkey(), declared in
 * c64conf.h).  error() is the system
 * layer's still (c64conf.h).
 */

#include "hack.h"

#if defined(TTY_GRAPHICS) && defined(S80_VIDEO)

#include "wintty.h"

char erase_char, kill_char;	/* getline.c, topl.c */

void
gettty(void)
{
	erase_char = '\b';
	kill_char = 21;		/* ^U, as on MS-DOS */
	iflags.cbreak = TRUE;
}

void
settty(const char *s)
{
	end_screen();
	if (s)
		raw_print(s);
}

void
setftty(void)
{
	start_screen();
}

/* nothing on a C64 raises an interrupt from the keyboard (NO_SIGNAL) */
void
intron(void)
{
}

void
introff(void)
{
}

int
tgetch(void)
{
	return (unsigned char) sys_waitkey();
}

#if defined(__OSCAR64C__) && defined(NH_FAR_SPACES) && defined(NH_FAR_CHARS)
/* strncpy() as the library's, for the message line's toplines (topl.c) and tty_putstr's
 * status lines (wintty.c): under farchars the library's strncpy translates both pointers for
 * every byte, about 16,000 cycles for toplines' 300 (1.9% of the C64's time on n5, sq18).
 * With the source near: a destination below the character space ($C100 on), a status row,
 * would translate to itself, so the bytes are copied directly; one inside it, toplines, is
 * written a page at a time through the far runtime. Anything else goes to the library. Not
 * inlined: an inlined function takes its caller's farchars setting (ADR-0010), and sq19's
 * copy in tty_putstr translated again. */
#pragma farchars(off)
__noinline char *
nh_strncpy(char *dst, const char *src, int n)
{
	char *d = dst;
	unsigned k;

	if (n <= 0 || (unsigned) src >= 0xc100U || (unsigned) n > 0xc100U - (unsigned) src)
		return strncpy(dst, src, n);
	if ((unsigned) dst >= 0xc100U) {
		if ((unsigned) n > 0U - (unsigned) dst)
			return strncpy(dst, src, n);
		for (k = 0; k < (unsigned) n && src[k]; k++)
			;
		nh_farcopy((char *) src, dst, k, 6 | NH_FAR_PUT);
		if (k < (unsigned) n)
			nh_farset((unsigned) dst + k, 6, 0, (unsigned) n - k);
		return dst;
	}
	if ((unsigned) n > 0xc100U - (unsigned) dst)
		return strncpy(dst, src, n);
	while (n && (*d = *src) != 0) {
		d++;
		src++;
		n--;
	}
	while (n) {
		*d++ = 0;
		n--;
	}
	return dst;
}
#pragma farchars(on)
#endif

#endif /* TTY_GRAPHICS && S80_VIDEO */
