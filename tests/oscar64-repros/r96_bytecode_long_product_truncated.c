/* OSCAR64 REPRO r96 - BYTECODE AT -O2: A LONG PRODUCT RETURNED IS CUT TO 16 BITS.
 * scaled(k, v) returns v * 7, v * 1000 or v * 3 on three paths (k a char parameter);
 * with -bc -O2, -Os or -O3 the first two come back as their low 16 bits: 20879 for 86415,
 * 24232 for 12345000 (the third, 37035, fits). -bc at the default level and native code
 * are right. v1.32.273 (oscar64-plain), the pin (101), the far fork (2026-12-02).
 * NetHack: none known; the game is native code. Found writing the test for r95.
 * Expect when fixed: "Emulation result 0".
 * Workaround: none needed (bytecode is not used).
 * FLAGS: -e -bc -O2
 */
__noinline long scaled(char k, long v)
{
	if (k == 0) return v * 7;
	if (k == 1) return v * 1000;
	return v * 3;
}

volatile int base = 0;

int main(void)
{
	return (scaled(base, 12345) != 86415L) + (scaled(base + 1, 12345) != 12345000L) * 2 +
	       (scaled(base + 2, 12345) != 37035L) * 4;
}
