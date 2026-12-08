/* OSCAR64 REPRO r104 - A STORE TO AN ARGUMENT REGISTER IS MOVED ABOVE A CALL THAT READS IT.
 * roll() computes x2 - x1 and y2 - y1 for the sg() calls before it calls dist(x1, y1, x2, y2),
 * and keeps a byte of a difference in Y over the call (dist() leaves Y alone). The store of
 * that byte into sg()'s argument register, STY P0 or P1, is then moved up past JSR dist:
 * MoveStoreYUp() (and MoveStoreXUp(), MoveGenericLoadStoreUp()) stop only at an instruction
 * that names the same zero page address, not at a JSR that reads it as a parameter, so
 * dist() gets the difference where x1 should be. Native code at the default level; -O0,
 * -Os, -O2 and -O3 schedule this example differently and are right. The pin (109), the
 * release and the far fork to far41 (2026-12-06); upstream main 0092f88 right: fixed by
 * 6b9d95d (2026-09-27, "Fix load/store cross function reordering": MayReference(), which
 * asks a JSR whether it references the address).
 * NetHack: trap.c launch_obj(), dist = distmin(x1, y1, x2, y2) then dx = sgn(x2 - x1),
 * dy = sgn(y2 - y1): at -Os the high byte of y2 - y1 went to P1, distmin()'s x1 high byte,
 * so a rolling boulder going north or west got dist = 256 and rolled on off the map, and
 * m_at() beyond it found the same ogre lord again (a comparison game with the host,
 * tools/parity, r2, command 2,206: the ogre lord hit twice on the C128, once on the host).
 * Expect when fixed: "Emulation result 0".
 * Workaround: none in source; fixed in the pin's 116 (2026-12-08, ADR-0007), first by the
 * far-spaces fork's commit 29 (2026-12-06, far42:
 * upstream's checks), which links the C128 game from fc82.
 * FLAGS: -e -n
 */
__noinline int dist(int x0, int y0, int x1, int y1)
{
	int dx = x0 - x1, dy = y0 - y1;
	if (dx < 0) dx = -dx;
	if (dy < 0) dy = -dy;
	return dx < dy ? dy : dx;
}

__noinline int sg(int n, int k)
{
	return n < 0 ? -k : (n != 0) * k;
}

__noinline int roll(int x1, int y1, int x2, int y2)
{
	int d = dist(x1, y1, x2, y2);
	int dx = sg(x2 - x1, 1);
	int dy = sg(y2 - y1, 1);
	return d * 16 + dx * 4 + dy;
}

int main(void)
{
	int a = roll(33, 17, 33, 13);
	int b = roll(10, 4, 14, 4);
	return (a == 4 * 16 - 1 ? 0 : 1) | (b == 4 * 16 + 4 ? 0 : 2);
}
