/* OSCAR64 REPRO r98 - A SWITCH ON A LONG COMPARES ITS CASES IN 16 BITS.
 * BuildSwitchTree() (InterCodeGenerator.cpp) makes every case constant and comparison
 * IT_INT16 and reads the switch value's temporary as IT_INT16, whatever its type: a long
 * is compared by its low word, and a case above 65535 never matches. Here pick(0x10000L)
 * falls to the default. Every level, native and bytecode: v1.32.273 (oscar64-plain),
 * ~/src/oscar64 9408778, the pin (101), the far fork to far34, upstream main 4da3147
 * (2026-12-02). C89 3.6.4.2: the controlling expression is promoted, and a long stays long.
 * NetHack: worn.c's m_dowear_type() switches on a long worn mask; for W_AMUL (0x10000) no
 * case matched, so the loop took the first object a monster carried as its amulet: "The
 * forest centaur puts on a food ration." (the C128, fc66; found by the comparison with the
 * host, tools/parity, a wizard-mode bot game on Dlvl 12). Any switch on a long is exposed.
 * Expect when fixed: "Emulation result 0".
 * Workaround: none in source; fixed in the pin's 106 (2026-12-02, ADR-0007), first by the
 * far-spaces fork's commit 26 (2026-12-02, far35:
 * IT_INT32 for a 4-byte switch value), which links the C128 game.
 * FLAGS: -e -n -Os
 */
__noinline int pick(long flag)
{
	switch (flag) {
	case 0x00010000L: return 1;
	case 0x00000040L: return 2;
	case 0x00000002L: return 3;
	}
	return 99;
}

volatile long f1 = 0x10000L, f2 = 0x40, f3 = 0x20000L;

int main(void)
{
	return (pick(f1) != 1) | (pick(f2) != 2) * 2 | (pick(f3) != 99) * 4;
}
