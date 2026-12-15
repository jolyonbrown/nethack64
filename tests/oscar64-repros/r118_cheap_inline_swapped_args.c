/* OSCAR64 REPRO r118 - A FUNCTION INLINED BY CHEAP INLINING LOSES AN ARGUMENT IT PASSES ON
 * IN ANOTHER ORDER.  CheapInlining() replaces each parameter load of the inlined function by
 * the value the caller stored for it, found by searching back from the call, while it puts
 * the inlined body's own argument stores in front of the call as it goes.  A later search can
 * find one of those: inner(a, b) calling callee(b, a) took the store of b meant for callee's
 * first argument as its a, and that store was dropped.  The recursion gives the functions
 * stack frames.  Native -O1 and above; -O0 right.  v1.32.273 (oscar64-plain), the pin (126),
 * far48, upstream main 0092f88 (2026-12-05), 2026-12-15.  Found by Codex reviewing the fix
 * for r116.
 * NetHack: see compat #128 (the relink's OSCAR64_CHEAPINLINE diagnostic).
 * Expect when fixed: "Emulation result 0".
 * Workaround: none in source; fixed in the far-spaces fork's commit 29 (far49, 2026-12-15).
 * FLAGS: -e -n -Os
 */
int outer(int a, int b);

__noinline int callee(int a, int b)
{
	if (a == 99)
		return outer(a, b);	/* never taken */
	return a - b;
}

int inner(int a, int b) { return callee(b, a); }

__noinline int outer(int a, int b)
{
	return inner(a, b);
}

int main(void)
{
	return outer(3, 8) != 5 || outer(7, 9) != 2;
}
