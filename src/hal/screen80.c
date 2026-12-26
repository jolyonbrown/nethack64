#include <c64/types.h>
#include "screen80.h"
#include "font4x8.h"

char s80_cx, s80_cy;

/* The C64 layout (screen80.h): the colour matrix, the text shadow and the inverse flags in
 * the RAM under the I/O, the bitmap under the KERNAL. The rules for reaching them:
 *
 * - Assembler only, never a C pointer: in the banked game a C byte pointer from $C100 up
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
 *   the compiler believes of an __asm block's registers.
 * - A label a JMP names must not be the name of anything global in the game: Oscar64 takes
 *   the global (compat #134). draw()'s "jmp done" went to NetHack's done() through its bank
 *   trampoline, in the game only (2026-12-26); its labels now start dl_. */
static volatile unsigned s80_pa, s80_pb;	/* pointers, to $FB and $FD */
static volatile char s80_n, s80_m, s80_f;	/* byte operands */
static volatile char s80_c;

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
 * the bitmap's 8x8 cell, which the KERNAL being out lets us read.
 *
 * Written by gpt-6.3-astra in the draw() bake-off (docs/C64-PROFILE.md, 2026-12-26): 342
 * cycles a call against the C version's 807 on a set shaped like the game's calls, the same
 * bytes written on that set and on one of any input (tools/measure/drawbench). Most of the
 * gain is skipping the glyph when the cell already shows it: 47% of the game's calls change
 * nothing (a status line written again). That is exact because every writer keeps the
 * bitmap equal to the glyph of the shadow's character with its inverse flag (s80_clear and
 * the scroll fill and copy all three; the space glyph is blank), so the glyph is drawn only
 * when the character or the flag changed. The colour is written first, on its own. Row
 * tables replace the multiplications: a row is 10 bytes of flags, 40 of colour, 80 of text,
 * and its bitmap is 8 groups of 8 columns to a page. The registers are kept in accu, which
 * no caller expects kept across a call, and the pointers in $FB-$FE, as above. */
static volatile char dn_x, dn_y, dn_c, dn_a;

static const char dn_rows[25] = {
	0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120,
	130, 140, 150, 160, 170, 180, 190, 200, 210, 220, 230, 240
};
static const char dn_text[25] = {
	0xd4, 0xd4, 0xd4, 0xd4, 0xd5, 0xd5, 0xd5, 0xd6, 0xd6, 0xd6, 0xd7, 0xd7, 0xd7,
	0xd8, 0xd8, 0xd8, 0xd9, 0xd9, 0xd9, 0xd9, 0xda, 0xda, 0xda, 0xdb, 0xdb
};
static const char dn_mat[25] = {
	0xd0, 0xd0, 0xd0, 0xd0, 0xd0, 0xd0, 0xd0, 0xd1, 0xd1, 0xd1, 0xd1, 0xd1, 0xd1,
	0xd2, 0xd2, 0xd2, 0xd2, 0xd2, 0xd2, 0xd2, 0xd3, 0xd3, 0xd3, 0xd3, 0xd3
};
static const char dn_bit[80] = {
	1, 2, 4, 8, 16, 32, 64, 128, 1, 2, 4, 8, 16, 32, 64, 128,
	1, 2, 4, 8, 16, 32, 64, 128, 1, 2, 4, 8, 16, 32, 64, 128,
	1, 2, 4, 8, 16, 32, 64, 128, 1, 2, 4, 8, 16, 32, 64, 128,
	1, 2, 4, 8, 16, 32, 64, 128, 1, 2, 4, 8, 16, 32, 64, 128,
	1, 2, 4, 8, 16, 32, 64, 128, 1, 2, 4, 8, 16, 32, 64, 128
};
static const char dn_ink[16] = {
	0, 16, 32, 48, 64, 80, 96, 112, 128, 144, 160, 176, 192, 208, 224, 240
};
static const char dn_group[40] = {
	0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4,
	5, 5, 5, 5, 6, 6, 6, 6, 7, 7, 7, 7, 8, 8, 8, 8, 9, 9, 9, 9
};

static void draw(char x, char y, char c, char attr)
{
	dn_x = x;
	if (x >= 80) return;
	dn_y = y;
	if (y >= 25) return;
	dn_c = c;
	dn_a = attr;
	__asm {
		stx accu + 2
		sty accu + 3
		ldx dn_y

		/* Row strides are 10, 40 and 80. Y supplies the column. */
		lda dn_rows,x
		sta accu
		asl
		asl
		sta $fd
		asl
		sta $fb
		lda dn_text,x
		sta $fc
		lda dn_mat,x
		sta $fe
		lda dn_x
		lsr
		tay

		php
		sei
		lda $01
		sta accu + 1
		lda #$34
		sta $01

		ldx dn_a
		cpx #16
		bcs dl_unusual
		lda ($fd),y
		and #15
		ora dn_ink,x
		sta ($fd),y

		/* CPX left carry clear. X becomes the eight-column group. */
		lda dn_group,y
		adc accu
		tax
		ldy dn_x
dl_normal: lda INVERSE,x
		and dn_bit,y
		bne dl_togglebit
dl_check:  lda dn_c
		cmp ($fb),y
		bne dl_putbyte
		jmp dl_done

dl_unusual:
		txa
		bmi dl_tint
		cpx #KEEP_ATTR
		beq dl_other
		cpx #FLIP_ATTR
		beq dl_other
dl_tint:   and #15
		tax
		lda ($fd),y
		and #15
		ora dn_ink,x
		sta ($fd),y
dl_other:  clc
		lda dn_group,y
		adc accu
		tax
		ldy dn_x
		lda dn_a
		bmi dl_reverse
		cmp #KEEP_ATTR
		beq dl_flags
		cmp #FLIP_ATTR
		bne dl_normal

		/* Carry distinguishes KEEP (set) from FLIP (clear).
		   ROR sets bit 7 of dn_a for a reversed result. */
		clc
dl_flags:  lda INVERSE,x
		and dn_bit,y
		beq dl_wasoff
		bcc dl_togglebit
		ror dn_a
		bmi dl_check
dl_wasoff: bcs dl_check
		sec
		ror dn_a
		bmi dl_setbit
dl_reverse:
		lda INVERSE,x
		and dn_bit,y
		bne dl_check
dl_setbit: lda dn_bit,y
dl_togglebit:
		eor INVERSE,x
		sta INVERSE,x
		lda dn_c

dl_putbyte:
		sta ($fb),y
		tya
		lsr
		ldy #$f0
		bcc dl_even
		ldy #$0f
		clc
dl_even:   adc $fd
		asl
		asl
		asl
		sta $fb

		/* Eight groups of eight columns per bitmap page. */
		txa
		lsr
		lsr
		lsr
		ora #$e0
		sta $fc

		lda dn_c
		bmi dl_question
		cmp #32
		beq dl_space
		bcc dl_question
dl_printable:
		sty accu

		/* Bits 6 and 5 select the font page before adding its base. */
		ldx #>font4x8
		asl
		asl
		bcc dl_low
		inx
		asl
		bcc dl_addlow
		inx
		bcs dl_adjust
dl_low:	asl
dl_adjust: clc
dl_addlow:
		adc #<font4x8
		sta $fd
		bcc dl_nocarry
		inx
dl_nocarry:
		stx $fe
		ldy #7
		bit dn_a
		bpl dl_lines

dl_negative:
		lda ($fd),y
		eor #$ff
		eor ($fb),y
		and accu
		eor ($fb),y
		sta ($fb),y
		dey
		bpl dl_negative
		bmi dl_done

dl_question:
		lda #63
		bne dl_printable

dl_space:  bit dn_a
		bmi dl_printable
		tya
		ldy #7
		eor #$ff
		sta accu
dl_wipe:   lda ($fb),y
		and accu
		sta ($fb),y
		dey
		lda ($fb),y
		and accu
		sta ($fb),y
		dey
		bpl dl_wipe
		bmi dl_done

dl_lines:
		lda ($fd),y
		eor ($fb),y
		and accu
		eor ($fb),y
		sta ($fb),y
		dey
		lda ($fd),y
		eor ($fb),y
		and accu
		eor ($fb),y
		sta ($fb),y
		dey
		lda ($fd),y
		eor ($fb),y
		and accu
		eor ($fb),y
		sta ($fb),y
		dey
		lda ($fd),y
		eor ($fb),y
		and accu
		eor ($fb),y
		sta ($fb),y
		dey
		bpl dl_lines

dl_done:   lda accu + 1
		sta $01
		plp
		ldy accu + 3
		ldx accu + 2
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
