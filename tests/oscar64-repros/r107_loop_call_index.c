/* OSCAR64 REPRO r107 - A LOOP PASSES THE LAST RESULT AS THE NEXT INDEX.
 * Pin (122), 2026-12-12: -Os and -Os -xb give 1; -O0 and -O2 are right. at() changes X in
 * its __asm block, which the caller's register tracking does not see. In fill(), INC and LDX advance x, but
 * the branch to STA P0 leaves A holding at()'s result. The second call
 * gets 5 for x instead of 1, so buf[1] is 10 instead of 6.
 * Found stashing a C64 screen row to the REU (src/main.c, compat #117).
 * Workaround: count down from 80 (for (char x = 80; x-- > 0; )).
 * Expect "Emulation result 0", actual 1.
 * FLAGS: -e -Os -xb
 */
char buf[80];
volatile char base;

__noinline char at(char x, char y)
{
	if (x >= 80 || y >= 25)
		return 0;
	__asm {
		ldx #0
		ldy x
	}
	return x + 5;
}

__noinline void fill(char y)
{
	for (char x = 0; x < 80; x++)
		buf[x] = at(x, y);
}

int main(void)
{
	fill(base);
	return buf[1] != 6;
}
