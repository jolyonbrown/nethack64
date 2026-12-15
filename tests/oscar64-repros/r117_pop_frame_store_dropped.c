/* OSCAR64 REPRO r117 - THE STORE THAT POPS AN INLINED CALL'S FRAME IS DROPPED BEFORE A RETURN.
 * The native optimisations run on a block ending in RTS before the epilogue is put in.  The
 * register liveness counts the stack and frame pointers as needed at RTS, but UsesZeroPage()
 * and LoadsZeroPage() did not, so CrossBlockXYFlood() kept the last store to SP before the
 * RTS in X instead: outer() below pops the frame pushed for its inlined call to callee() with
 * "CLC; LDA SP; ADC #6; BCC; INC SP+1" and no STA, and returns with the stack six bytes low;
 * check() then reads its own locals in the wrong place.  The frame push comes from cheap
 * inlining (r116); this needs that fixed too to pass.  Native -O1 and above; -O0 right.
 * v1.32.273 (oscar64-plain), the pin (126), far48, upstream main 0092f88 (2026-12-05),
 * 2026-12-15.  Found by Codex reviewing the fix for r116.
 * NetHack: none found yet; any function whose last act is an inlined call that pushes a frame
 * (r116's shape, at a return).
 * Expect when fixed: "Emulation result 0".
 * Workaround: none in source; fixed in the far-spaces fork's commit 28 (far49, 2026-12-15).
 * FLAGS: -e -n -Os
 */
int *outer(int *m);

__noinline int *callee(int *p, int k)
{
	if (k == 99)
		return outer(p);	/* never taken: the cycle gives the functions stack frames */
	return p + k;
}

int *inner(int *m) { return callee(m, 1); }

__noinline int *outer(int *m)
{
	return inner(m);
}

__noinline int check(int x)
{
	if (x == 99)
		return check(3);
	int a[4];
	a[0] = x;
	return outer(a) == a + 1 && a[0] == x ? 0 : 1;
}

int main(void)
{
	return check(4);
}
