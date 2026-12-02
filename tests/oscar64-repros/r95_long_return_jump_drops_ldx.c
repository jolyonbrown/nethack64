/* OSCAR64 REPRO r95 - A LONG RETURNED ON MORE THAN ONE PATH COMES BACK FROM THE WRONG ZERO PAGE.
 * At -Os BlockSizeCopyReduction() makes "copy the product WORK+4..7 to ACCU" a runtime call
 * with its operand in X: LDX #WORK+4, JSR load32 (NCIF_USE_ZP_32_X; the LDX exists only as
 * that flag, written out at assembly). The paths of the function jump to one shared exit,
 * "JSR load32; RTS", and PutJump() writes a jump to such a block as JMP load32 when the JSR
 * IsSimpleJSR(): without the LDX. X still holds what came before (mul32by8 leaves 0), so the
 * long returned is read from $00-$03, the 6502's port registers ($2f, $73 on the C128).
 * Native -Os; -O0, -O2 and bytecode are right. v1.32.273 (oscar64-plain), ~/src/oscar64
 * 9408778, the pin (101), the far fork to far32, upstream main 4da3147 (on another path)
 * (2026-12-02).
 * NetHack: exper.c's newuexp(), the experience needed for the next level: for levels 0-9
 * it returned $0202732f on the C128 (fc64), so no level was ever gained. Found by the
 * comparison with the host (tools/parity, a wizard-mode bot game, command 136: the kill of
 * a lichen took the host to level 2, not the C128).
 * Expect when fixed: newuexp() right for levels 0-29, "Emulation result 0".
 * Workaround: none in source; fixed in the pin's 102 (2026-12-02, ADR-0007), first by the
 * far-spaces fork's commit 24 (2026-12-02, far33:
 * IsSimpleJSR() is false for such a call), which links the C128 game.
 * FLAGS: -e -n -Os
 */
__noinline long newuexp(int lev)
{
	if (lev < 10) return (10L * (1L << lev));
	if (lev < 20) return (10000L * (1L << (lev - 10)));
	return (10000000L * ((long)(lev - 19)));
}

volatile int base = 0;

int main(void)
{
	int bad = 0;
	for (int l = 0; l < 30; l++)
	{
		long e = l < 10 ? 10L * (1L << l) : l < 20 ? 10000L * (1L << (l - 10)) : 10000000L * (l - 19);
		if (newuexp(base + l) != e)
			bad++;
	}
	return bad;
}
