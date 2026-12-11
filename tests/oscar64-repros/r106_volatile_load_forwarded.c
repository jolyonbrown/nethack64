/* OSCAR64 REPRO r106 - A VOLATILE LOAD IS DELETED, OR MOVED PAST OTHER VOLATILE ACCESSES.
 * Native code only; the intermediate code keeps every access in order. Result by level:
 * -O0 4, -O1/-O2/-Os 7, -O3 3 (f1 and f2 right at -O0, f3 right at -O3 only):
 *   f1: P1 = $34; IO = $A5; k = IO; P1 = $37; out = k; if (k == $A5) ...  -- the read of
 *       IO is gone: k is the $A5 just stored, and the test is folded (also with P1 at
 *       $D011 or $0400);
 *   f2: the same with out2 = 7 after P1 = $37: the read of IO is kept but sinks below the
 *       second store to P1 (and below out2's store);
 *   f3: f1 without the test: the read stays, but the store to out is hoisted above the
 *       second store to P1;
 *   (also seen: with out2 = IO there, the two reads of IO come after P1 = $37, swapped).
 * C89 3.5.3/5.1.2.3: every access to a volatile object is performed, in order between
 * sequence points. Pin (122), 2026-12-11.
 * Found by tests/spikes/c64map.c (the C64 squeeze, step 1): reading the RAM under the I/O
 * with $01 = $34 read the VIC instead. NetHack: see docs/OSCAR64-COMPAT.md #116 for the
 * places checked.
 * The emulator's memory is flat, so a missing or late read returns the same value; this
 * test reads the functions' own code instead: f1 must load $D020, f2's first load of $D020
 * must come before its second store to $01, and f3's store to out after it (result bits
 * 1, 2, 4).
 * Expect when fixed: "Emulation result 0".
 * Workaround: a read in assembler (__asm { lda $d020 ... }), or the access through a
 * function the compiler cannot see into.
 * FLAGS: -e -Os
 */
#define P1 (*(volatile char *)0x01)
#define IO (*(volatile char *)0xd020)

volatile char out, out2;
unsigned pass;

__noinline void f1(void)
{
	char k;
	P1 = 0x34;
	IO = 0xa5;
	k = IO;
	P1 = 0x37;
	out = k;
	if (k == 0xa5)
		pass |= 64;
}

__noinline void f2(void)
{
	char k;
	P1 = 0x34;
	IO = 0xa5;
	k = IO;
	P1 = 0x37;
	out2 = 7;
	out = k;
	if (k == 0xa5)
		pass |= 64;
}

__noinline void f3(void)
{
	char k;
	P1 = 0x34;
	IO = 0xa5;
	k = IO;
	P1 = 0x37;
	out = k;
}

/* the functions' addresses through a volatile, so the compiler cannot follow them (compat #68) */
void (* volatile fp1)(void) = f1;
void (* volatile fp2)(void) = f2;
void (* volatile fp3)(void) = f3;
volatile char *volatile outp = &out;

/* in a function's code up to its RTS: the offset of the first load of $D020 (LDA, LDX or
 * LDY absolute), of the second store to $01 (STA, STX or STY zero page) and of the first
 * store to out (absolute); 99 if none */
static char load, store2, outst;

static void scan(const unsigned char *p)
{
	char i, stores = 0;
	unsigned o = (unsigned)outp;
	load = store2 = outst = 99;
	for (i = 0; i < 64; i++) {
		unsigned char op = p[i];
		if ((op == 0xad || op == 0xae || op == 0xac) && p[i + 1] == 0x20 && p[i + 2] == 0xd0 && load == 99)
			load = i;
		if ((op == 0x85 || op == 0x86 || op == 0x84) && p[i + 1] == 0x01 && ++stores == 2)
			store2 = i;
		if ((op == 0x8d || op == 0x8e || op == 0x8c) && p[i + 1] == (o & 0xff) && p[i + 2] == (o >> 8) && outst == 99)
			outst = i;
		if (op == 0x60)		/* RTS */
			break;
	}
}

int main(void)
{
	int r = 0;
	fp1();
	fp2();
	fp3();
	scan((const unsigned char *)fp1);
	if (load == 99)
		r |= 1;			/* f1: the read deleted */
	scan((const unsigned char *)fp2);
	if (load == 99 || load > store2)
		r |= 2;			/* f2: the read moved past P1 = $37 */
	scan((const unsigned char *)fp3);
	if (outst < store2)
		r |= 4;			/* f3: the store to out moved above P1 = $37 */
	return r;
}
