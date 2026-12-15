/* OSCAR64 REPRO r116 - A FUNCTION INLINED INTO ONE WITH A STACK FRAME READS THE CALLER'S
 * PARAMETER FROM THE WRONG OFFSET.  CheapInlining() puts inner()'s body, with its call to
 * callee(), into outer(), and pushes a frame for that call (IC_PUSH_FRAME).  outer() already
 * had a common frame, so the push stays dynamic, but outer() was not marked as having a
 * dynamic stack: the native code addresses its parameters through the stack pointer, which
 * the push has just moved.  outer() reads m from "(SP),6" after subtracting another 6, where
 * its argument area for callee() is, and passes that on.  The recursion through callee()
 * gives the functions stack frames (as a cycle through pline() and done() does in NetHack).
 * Native -O2, -Os and -O3; -O0 and -O1 right.  v1.32.273 (oscar64-plain), the pin (126),
 * the far fork far48, upstream main 0092f88 (2026-12-05), 2026-12-15.
 * NetHack: bankgen's result wrapper m_monnam__x5() calls m_monnam__b5(), which Oscar64
 * inlines; its call x_monnam(mtmp, ARTICLE_NONE, NULL, EXACT_NAME, FALSE) got a stale word
 * for mtmp.  done_in_by() names a priest or minion that kills the hero with m_monnam(), so
 * priestname() read a code byte as the god's alignment: "unknown alignment." and "Program
 * in disorder" after "You die..." on the C64 (a comparison game with the host, tools/parity
 * w5, command 2,582: a minion priest of Moloch).  The C128's code is the same; its stale
 * word happened to be harmless there.
 * Expect when fixed: "Emulation result 0".
 * Workaround: none in source; fixed in the far-spaces fork's commit 27 (far49,
 * 2026-12-15): the caller is marked as having a dynamic stack when an inlined frame push
 * remains, so it addresses its parameters through the frame pointer.  With that, r117 (the
 * frame's pop losing its store to SP) matters too: fixed in commit 28.
 * FLAGS: -e -n -Os
 */
int *outer(int *m);

__noinline int *callee(int *p, int k)
{
	if (k == 99)
		return outer(p);	/* never taken: the cycle gives both functions stack frames */
	return p + k;
}

int *inner(int *m) { return callee(m, 1); }

__noinline int *outer(int *m)
{
	return inner(m);
}

int s[4];

int main(void)
{
	return outer(s) == s + 1 ? 0 : 1;
}
