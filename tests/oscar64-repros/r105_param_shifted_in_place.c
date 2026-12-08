/* OSCAR64 REPRO r105 - A LOOP COUNTER THAT STARTS FROM A PARAMETER IS SHIFTED IN PLACE.
 * sumprob(first, last) walks objs[first..last], 32-byte entries. The loop counter i takes
 * first's register (P0/P1: first is not used again), and the loop's start address is
 * first * 32 + 14, made by copying i to a temporary and rotating the copy (LDA P1; LSR;
 * ROR tmp; ROR; ROR tmp; ...). NativeCodeBasicBlock::ReplaceFinalZeroPageUse() then
 * replaces the temporary with P0, the copy's source, judged by liveness from before its own
 * earlier replacement (i into P0) in another block: it walks every block once after one
 * BuildDataFlowSets(), and a block's "changed" is its own. So the loop rotates P0, i itself,
 * and counts from (first * 32) >> 8. -O1 and above (-O0 is right).
 * Pin (109), release v1.32.273, upstream main f52a4ff (2026-12-06) and the far fork to far42:
 * all broken. Upstream bb28015 (2026-10-10, unsigned wrap-around arithmetic) hides it in
 * rnd_class() itself but not here.
 * NetHack: objnam.c rnd_class(first, last), the same shape: its first loop shifted first's
 * register in place, so its second loop started at 304, not DILITHIUM_CRYSTAL (391), among
 * the scrolls and spellbooks. On the C128 a giant's gems (makemon.c m_initinv(),
 * rnd_class(DILITHIUM_CRYSTAL, LUCKSTONE-1)) came out as scrolls and spellbooks with the
 * same number of draws: a stone giant's 4 aquamarines were
 * 4 scrolls of gold detection (tools/parity r1, command 2,997: the unicorn did not go for
 * them), a storm giant carried 1,092 weight of them, not 44 (w5, command 2,533: too laden
 * to go for a boulder). The C64 build (the pin, near data) is not hit: its rnd_class()
 * rotates a temporary, and no function of the 112 measured files changes with the fix.
 * Expect when fixed: "Emulation result 0".
 * Workaround: none in source; fixed in the pin's 118 (2026-12-08, ADR-0007), first by the
 * far-spaces fork's commit 30 (2026-12-07, far43:
 * one replacement per walk, the next on fresh liveness), proposed for the pin.
 * FLAGS: -e -n
 */
struct oc { char pad[14]; int prob; char rest[16]; };	/* 32 bytes, as objects[] */
struct oc objs[320];

__noinline int sumprob(int first, int last)
{
	int i, sum = 0;
	for (i = first; i <= last; i++)
		sum += objs[i].prob;
	return sum;
}

int main(void)
{
	int i;
	for (i = 0; i < 320; i++)
		objs[i].prob = 1;
	return (sumprob(300, 309) == 10 ? 0 : 1) | (sumprob(3, 5) == 3 ? 0 : 2);
}
