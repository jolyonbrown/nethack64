/*
 * screen80.h - software 80x25 text screen on the VIC-II hires bitmap.
 *
 * C64 layout in VIC bank 3 (see screen80.c for the mapping rules):
 *   $D000-$D3E7  colour matrix (fg/bg per 8x8 cell = per PAIR of columns)
 *   $D400-$DBCF  ASCII shadow (tools/vice.py reads the RAM bank here)
 *   $DBD0-$DCC9  inverse flags, one bit per character
 *   $E000-$FF3F  bitmap under the KERNAL ROM
 */
#ifndef HAL_SCREEN80_H
#define HAL_SCREEN80_H

/* No includes: NetHack's sys/c64/video.c includes this, and mkstubs.py reads it through
 * gcc -E, where Oscar64's headers are not on the path. */

#define S80_COLS 80
#define S80_ROWS 25

#ifndef S80_NO_SHADOW
#ifdef __C128__
extern char s80_text[S80_ROWS * S80_COLS];
#define s80_char_at(x, y) s80_text[(unsigned)(y) * S80_COLS + (x)]
#else
char s80_char_at(char x, char y);
#endif
#endif
extern char s80_cx, s80_cy;		/* cursor position */

void s80_init(char fg, char bg);	/* switch VIC to the bitmap and clear */
void s80_clear(void);
void s80_putc_at(char x, char y, char c);
void s80_puts_at(char x, char y, const char *s);
void s80_gotoxy(char x, char y);
void s80_putc(char c);			/* teletype style, '\n' and wrap */
void s80_puts(const char *s);
void s80_clear_eol(void);
void s80_color_cells(char x, char y, char w, char fg);	/* w in columns */
void s80_invert(char x, char y);	/* toggle reverse video of one column */

/* A character and its attribute at once, for the window port's terminal layer: attr is a
 * colour (as s80_color_cells takes it) in bits 0-3, plus S80_REVERSE. On the C64 the colour
 * is the pair's (the VIC-II's limit), so it changes the neighbour's colour too. */
#define S80_REVERSE	0x80
void s80_putca(char x, char y, char c, char attr);

#endif
