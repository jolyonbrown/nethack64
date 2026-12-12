#include <c64/types.h>
#include "screen80.h"
#include "font4x8.h"

char s80_cx, s80_cy;

/* The C64 layout (screen80.h): the colour matrix, the text shadow and the inverse flags in
 * the RAM under the I/O, the bitmap under the KERNAL. The rules for reaching them:
 *
 * - Assembler only, never a C pointer: in the banked game a C byte pointer into $C100-$FBFF
 *   is the far character space's (ADR-0010), so it would reach the REU, not this RAM.
 * - $01 = $34 (all RAM) for each access, set and put back in the same __asm block, with
 *   interrupts off only that long (one cell, one row): Oscar64 may move a volatile access
 *   past a store to $01 (compat #116). The NMI vector in RAM points at an RTI (s80_init()),
 *   since SEI does not stop RESTORE.
 * - An __asm block reads only the globals below, never a parameter or a local: Oscar64 may
 *   keep a 16-bit local used as (ptr),y in two unrelated registers (compat #118), and a
 *   caller may lose a value it keeps in A across a call to a function whose __asm reads its
 *   first parameter (compat #117). Pointers go to the zero page pair $FB/$FC ($FD/$FE for a
 *   second one), which neither the KERNAL nor Oscar64's temporaries (to $8F, compat #72) use.
 * - Each block that uses X or Y saves and restores them, so that no caller depends on what
 *   the compiler believes of an __asm block's registers. */
static volatile unsigned s80_pa, s80_pb;	/* pointers, to $FB and $FD */
static volatile char s80_n, s80_m, s80_f;	/* byte operands */
static volatile char s80_c, s80_attr, s80_bit, s80_flags, s80_mask;

#define MATRIX  0xd000u
#define TEXT    0xd400u
#define INVERSE 0xdbd0u
#define BITMAP  0xe000u

/* Each of the 25 rows of an area: copy from the row below (scroll; the last row is
 * filled), or fill. The bitmap's rows are done in two halves, so each count fits in Y. */
static void rows(unsigned start, unsigned stride, char count, char fill, bool scroll)
{
	unsigned dst = start;
	s80_n = count;
	s80_f = fill;
	for (char y = 0; y < S80_ROWS; y++)
	{
		unsigned src = dst + stride;
		s80_m = scroll && y < S80_ROWS - 1;
		s80_pa = dst;
		s80_pb = src;
		__asm {
			txa
			pha
			tya
			pha
			lda s80_pa
			sta $fb
			lda s80_pa + 1
			sta $fc
			lda s80_pb
			sta $fd
			lda s80_pb + 1
			sta $fe
			php
			sei
			ldx $01
			lda #$34
			sta $01
			ldy s80_n
			lda s80_m
			beq clear
copy:		dey
			lda ($fd),y
			sta ($fb),y
			tya
			bne copy
			beq done
clear:		lda s80_f
loop:		dey
			sta ($fb),y
			cpy #0
			bne loop
done:		stx $01
			plp
			pla
			tay
			pla
			tax
		}
		dst = src;
	}
}

static void screen_rows(bool scroll)
{
	rows(TEXT, S80_COLS, S80_COLS, ' ', scroll);
	rows(INVERSE, 10, 10, 0, scroll);
	rows(BITMAP, 320, 160, 0, scroll);
	rows(BITMAP + 160, 320, 160, 0, scroll);
}

void s80_init(char fg, char bg)
{
	s80_n = bg;
	/* RESTORE can still cause an NMI with SEI: an RTI just beyond the bitmap, and the RAM
	 * vector pointing there, before the ROMs are first switched out */
	__asm {
		lda #$40
		sta $ff40
		sta $fffa
		lda #$ff
		sta $fffb
		lda $dd00
		and #$fc
		sta $dd00
		lda #$48
		sta $d018
		lda #$08
		sta $d016
		lda #$3b
		sta $d011
		lda s80_n
		sta $d020
	}
	rows(MATRIX, 40, 40, (fg << 4) | bg, false);
	s80_clear();
}

void s80_clear(void)
{
	screen_rows(false);
	s80_cx = s80_cy = 0;
}

char s80_char_at(char x, char y)
{
	if (x >= S80_COLS || y >= S80_ROWS)
		return 0;
	s80_pa = TEXT + (unsigned)y * S80_COLS;
	s80_n = x;
	return __asm {
		txa
		pha
		tya
		pha
		lda s80_pa
		sta $fb
		lda s80_pa + 1
		sta $fc
		php
		sei
		ldx $01
		lda #$34
		sta $01
		ldy s80_n
		lda ($fb),y
		sta accu
		stx $01
		plp
		pla
		tay
		pla
		tax
	};
}

#define KEEP_ATTR  0x40
#define FLIP_ATTR  0x20

/* One cell: the character into the shadow, the attribute into the colour matrix and the
 * inverse flags (or kept, or the flag flipped), then the glyph into this column's half of
 * the bitmap's 8x8 cell, which the KERNAL being out lets us read */
static void draw(char x, char y, char c, char attr)
{
	if (x >= S80_COLS || y >= S80_ROWS)
		return;
	unsigned i = (unsigned)y * S80_COLS + x;
	char glyph = (c < 32 || c > 127) ? '?' : c;

	s80_c = c;
	s80_attr = attr;
	s80_bit = 1 << (x & 7);
	s80_flags = i >> 3;
	s80_mask = (x & 1) ? 0x0f : 0xf0;
	s80_pa = TEXT + i;
	s80_pb = MATRIX + (i >> 1);
	__asm {
		txa
		pha
		tya
		pha
		php
		sei
		lda $01
		pha
		lda #$34
		sta $01
		lda s80_pa
		sta $fb
		lda s80_pa + 1
		sta $fc
		lda s80_pb
		sta $fd
		lda s80_pb + 1
		sta $fe
		ldy #0
		lda s80_c
		sta ($fb),y
		ldx s80_flags
		lda s80_attr
		cmp #KEEP_ATTR
		beq render
		cmp #FLIP_ATTR
		beq flip
		asl
		asl
		asl
		asl
		sta accu
		lda ($fd),y
		and #$0f
		ora accu
		sta ($fd),y
		lda INVERSE,x
		ora s80_bit
		bit s80_attr
		bmi save
		bpl toggle
flip:	lda INVERSE,x
toggle:	eor s80_bit
save:	sta INVERSE,x
render:	pla
		sta $01
		plp
		pla
		tay
		pla
		tax
	}
	/* the font repeats each glyph in both nibbles; the mask keeps the cell's other column */
	s80_pa = BITMAP + ((i & ~1u) << 2);
	s80_pb = (unsigned)font4x8 + ((unsigned)(glyph - 32) << 3);
	__asm {
		txa
		pha
		tya
		pha
		php
		sei
		lda $01
		pha
		lda #$34
		sta $01
		ldx s80_flags
		lda INVERSE,x
		and s80_bit
		beq plain
		lda s80_mask
plain:	sta accu
		lda s80_pa
		sta $fb
		lda s80_pa + 1
		sta $fc
		lda s80_pb
		sta $fd
		lda s80_pb + 1
		sta $fe
		ldy #7
line:	lda ($fd),y
		eor ($fb),y
		and s80_mask
		eor ($fb),y
		eor accu
		sta ($fb),y
		dey
		bpl line
		pla
		sta $01
		plp
		pla
		tay
		pla
		tax
	}
}

void s80_putc_at(char x, char y, char c)
{
	draw(x, y, c, KEEP_ATTR);
}

void s80_puts_at(char x, char y, const char *s)
{
	while (*s && x < S80_COLS)
		s80_putc_at(x++, y, *s++);
}

void s80_gotoxy(char x, char y)
{
	s80_cx = x;
	s80_cy = y;
}

void s80_putc(char c)
{
	if (c == '\n')
	{
		s80_cx = 0;
		if (++s80_cy == S80_ROWS)
		{
			screen_rows(true);
			s80_cy = S80_ROWS - 1;
		}
		return;
	}
	s80_putc_at(s80_cx, s80_cy, c);
	if (++s80_cx == S80_COLS)
		s80_putc('\n');
}

void s80_puts(const char *s)
{
	while (*s)
		s80_putc(*s++);
}

void s80_clear_eol(void)
{
	for (char x = s80_cx; x < S80_COLS; x++)
		s80_putc_at(x, s80_cy, ' ');
}

void s80_color_cells(char x, char y, char w, char fg)
{
	if (!w || x >= S80_COLS || y >= S80_ROWS)
		return;
	if (w > S80_COLS - x)
		w = S80_COLS - x;
	s80_pa = MATRIX + (unsigned)y * 40 + (x >> 1);
	s80_n = (w + (x & 1) - 1) >> 1;
	s80_c = fg << 4;
	__asm {
		txa
		pha
		tya
		pha
		lda s80_pa
		sta $fb
		lda s80_pa + 1
		sta $fc
		php
		sei
		ldx $01
		lda #$34
		sta $01
		ldy s80_n
loop:	lda ($fb),y
		and #$0f
		ora s80_c
		sta ($fb),y
		dey
		bpl loop
		stx $01
		plp
		pla
		tay
		pla
		tax
	}
}

void s80_invert(char x, char y)
{
	draw(x, y, s80_char_at(x, y), FLIP_ATTR);
}

void s80_putca(char x, char y, char c, char attr)
{
	draw(x, y, c, attr & (S80_REVERSE | 15));
}
