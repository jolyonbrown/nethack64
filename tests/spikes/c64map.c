/* c64map.c - spike: the C64's memory map under a 16 KB EasyFlash bank, for the C64 squeeze
 * (docs/C64-SQUEEZE-PLAN.md step 1).
 *
 * The plan assumes that with the cartridge in 16K mode ($DE02 = $87) the bank window shows
 * the cartridge only while $01 has HIRAM set, and that HIRAM also maps the KERNAL, so
 * banked code always runs with the KERNAL at $E000 and the I/O at $D000; that the RAM under
 * the I/O can be read with $01 = $34 or $30; and that the VIC, in its bank 3, reads a colour
 * matrix from the RAM under the I/O ($D000-$D3FF), which would free $CC00-$CFFF.
 * Bank 1 holds 'L' at $8000 and 'H' at $A000; the RAM under $8000, $A000, $D020 and $E000
 * gets $5A first (all RAM: the cartridge off, $01 = $34).  For each $01 the four bytes read
 * go to seen[4 * k ...]: $5A is RAM, 'L'/'H' the cartridge, anything else the I/O ($D020
 * reads $Fx, the border colour's unused bits set) or a ROM (the KERNAL's $E000 is $85).
 * Checks (bits of spike_result[0], run ones in [1]):
 *   0  16K mode, $37: ROML, ROMH, I/O, KERNAL
 *   1  16K mode, $36: RAM, ROMH, I/O, KERNAL (tests/spikes/loram.c)
 *   2  16K mode, $35: RAM, RAM, I/O, RAM: no cartridge without HIRAM
 *   3  16K mode, $34: RAM throughout, $D000 too
 *   4  16K mode, $33: ROML, ROMH, the character ROM at $D000 ($D020 not $5A), KERNAL
 *   5  16K mode, $30: RAM throughout
 *   6  a write to $D020 with $34 reaches the RAM under the I/O, the border keeps its colour
 * Then the VIC test, for run_c64map.py's screenshot: bank 3, hires bitmap at $E000 (each byte
 * $F0: left half foreground, right half background), colour matrix at $D000 (D018 = $48) of
 * $25 (red on green), and a decoy at $CC00 of $67 (blue on yellow) in case it reads there.
 * tests/spikes/run_c64map.py builds it, runs it in VICE and reports. */
#include <c64/easyflash.h>
#include <c64/memmap.h>

#pragma region( main, 0x0900, 0x8000, , , { code, data, bss, heap, stack } )

#pragma section( bcode1, 0 )
#pragma section( bdata1, 0 )
#pragma section( bcode1h, 0 )
#pragma section( bdata1h, 0 )
#pragma region( bank1, 0x8000, 0xa000, , 1, { bcode1, bdata1 } )
#pragma region( bank1h, 0xa000, 0xc000, , 1, { bcode1h, bdata1h } )

/* Oscar64 puts const data in the code section */
#pragma code( bcode1 )
#pragma data( bdata1 )
const char roml_mark[4] = { 'L', '1', 'L', '1' };
#pragma code( bcode1h )
#pragma data( bdata1h )
const char romh_mark[4] = { 'H', '1', 'H', '1' };
#pragma code( code )
#pragma data( data )

volatile unsigned spike_result[2];
volatile char spike_done;
volatile char seen[32];

#define P1 (*(volatile char *)0x01)
#define EFBANK (*(volatile char *)0xde00)
#define EFCTL (*(volatile char *)0xde02)
#define AT(a) (*(volatile char *)(a))

static const char configs[6] = { 0x37, 0x36, 0x35, 0x34, 0x33, 0x30 };
/* what each should show at $8000, $A000, $D020, $E000: R = RAM ($5A), L, H, X = not RAM */
static const char expect[6][4] = {
	{ 'L', 'H', 'X', 'X' }, { 'R', 'H', 'X', 'X' }, { 'R', 'R', 'X', 'R' },
	{ 'R', 'R', 'R', 'R' }, { 'L', 'H', 'X', 'X' }, { 'R', 'R', 'R', 'R' }
};

/* each probe in assembler: Oscar64 drops or moves a volatile read next to the stores to $01
 * (compat #116, tests/oscar64-repros/r106), which here read the I/O for the RAM under it */
/* volatile: only the assembler writes them, and the compiler would keep their old values */
static volatile char cfg, g0, g1, g2, g3;

static void probe(void)
{
	__asm {
		lda cfg
		sta $01
		lda $8000
		sta g0
		lda $a000
		sta g1
		lda $d020
		sta g2
		lda $e000
		sta g3
		lda #$37
		sta $01
	}
}

/* a write to $D020 with the I/O out, read back with the I/O out, then with it in */
static void underio(void)
{
	__asm {
		lda #$34
		sta $01
		lda #$a5
		sta $d020
		lda $d020
		sta g0
		lda #$37
		sta $01
		lda $d020
		sta g1
	}
}

static bool matches(char got, char want)
{
	if (want == 'R')
		return got == 0x5a;
	if (want == 'X')
		return got != 0x5a;
	return got == want;
}

int main(void)
{
	unsigned pass = 0, ran = 0;
	char k, i, border;
	unsigned a;

	/* their addresses, so that the linker keeps the marks (they should be $8000, $A000) */
	seen[30] = (unsigned) roml_mark >> 8;
	seen[31] = (unsigned) romh_mark >> 8;
	__asm { sei }
	border = AT(0xd020);

	/* the cartridge off, all RAM: the marks under everything */
	EFCTL = 0x04;
	P1 = 0x34;
	AT(0x8000) = 0x5a; AT(0xa000) = 0x5a; AT(0xd020) = 0x5a; AT(0xe000) = 0x5a;
	P1 = 0x37;

	EFBANK = 1;
	EFCTL = 0x87;
	for (k = 0; k < 6; k++) {
		char g[4];
		cfg = configs[k];
		probe();
		g[0] = g0; g[1] = g1; g[2] = g2; g[3] = g3;
		ran |= 1 << k;
		for (i = 0; i < 4; i++)
			seen[4 * k + i] = g[i];
		for (i = 0; i < 4 && matches(g[i], expect[k][i]); i++)
			;
		if (i == 4)
			pass |= 1 << k;
	}

	/* a write under the I/O */
	underio();
	ran |= 64;
	seen[24] = g0;
	seen[25] = g1;
	if (g0 == 0xa5 && (g1 & 15) == (border & 15))
		pass |= 64;

	spike_result[0] = pass;
	spike_result[1] = ran;

	/* the VIC test: matrix under the I/O, bitmap under the KERNAL, a decoy matrix at $CC00 */
	P1 = 0x34;
	for (a = 0; a < 1000; a++) {
		AT(0xd000 + a) = 0x25;
		AT(0xcc00 + a) = 0x67;
	}
	P1 = 0x37;
	for (a = 0; a < 8000; a++)
		AT(0xe000 + a) = 0xf0;		/* writes reach the RAM under the KERNAL */
	AT(0xdd02) = AT(0xdd02) | 3;
	AT(0xdd00) = AT(0xdd00) & 0xfc;		/* VIC bank 3, $C000-$FFFF */
	AT(0xd018) = 0x48;			/* matrix at $D000, bitmap at $E000 */
	AT(0xd016) = 0x08;
	AT(0xd011) = 0x3b;			/* hires bitmap, display on */
	AT(0xd020) = 0;

	/* leave the cartridge as the program found it: 16K mode, bank 0 */
	EFBANK = 0;
	spike_done = 1;
	for (;;) ;
	return 0;
}
