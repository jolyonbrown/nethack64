/* OSCAR64 REPRO r101 - AN int INCREMENTED THROUGH A POINTER GETS ITS HIGH BYTE FROM ITS LOW BYTE.
 * A switch whose cases each add or subtract 1 to an int through a pointer parameter: the
 * native code generator shares one tail between the cases, "ADC (ACCU),y" for the high byte,
 * but Y is still 0 there, so the high byte is computed from the low byte: from 9, --(*y)
 * gives $0908 and then $0807. Native code at every level (-O0 too), bytecode right. The pin
 * (109), the far fork to far36, the release, ~/src/oscar64 9408778 (2026-12-04); upstream
 * main 4da3147 is right.
 * NetHack: mkmaze.c's move(), which walkfrom() and okay() use to carve a maze: every okay()
 * saw a cell far outside the maze, so walkfrom() carved nothing, and the first object placed
 * in the maze found no floor: "mazexy: can't find a place!" (the C128 in a comparison game
 * with the host, tools/parity, a level teleport to a filler maze below Medusa, command
 * 1,701; the first random maze any C128 game had made).
 * Expect when fixed: "Emulation result 0".
 * Workaround: none in source; fixed in the pin's 110 (2026-12-08, ADR-0007), first by the
 * far-spaces fork's commit 24 (2026-12-04, far37:
 * upstream's JoinCommonHeadSequence() change, bb4ee04), which links the C128 game from fc71.
 * FLAGS: -e -n -Os
 */
__noinline void move(int *x, int *y, int dir)
{
	switch (dir) {
	case 0: --(*y); break;
	case 1: (*x)++; break;
	case 2: (*y)++; break;
	case 3: --(*x); break;
	}
}

int main(void)
{
	int x = 9, y = 9;

	move(&x, &y, 0);	/* y 8 */
	move(&x, &y, 1);	/* x 10 */
	move(&x, &y, 2);	/* y 9 */
	move(&x, &y, 3);	/* x 9 */
	move(&x, &y, 3);	/* x 8 */
	return (x == 8 && y == 9) ? 0 : 1;
}
