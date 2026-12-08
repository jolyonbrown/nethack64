/* OSCAR64 REPRO r102 - y % 2 SHIFTS THE REGISTER THAT STILL HOLDS y.
 * y is loaded into two zero page registers, one for y % 2 and one for the address of
 * cols[x][y]. The native optimiser computes y % 2 as LSR of its copy (only the carry is
 * wanted, and that copy is dead afterwards); CrossBlockZPFlood() then merges the two copies,
 * finding the LSR as the copy's last use, and renames it: LSR of the register the address is
 * still computed from, so every odd column is written in row y/2. Native code at -Os, -O0
 * and the default level; bytecode right. The pin (109), the far fork to far37, the release
 * (2026-12-04); upstream main c592e66 too ("Emulation result 99").
 * NetHack: sp_lev.c load_maze()'s first fill of a maze level,
 * (y < 2 || ((x % 2) && (y % 2))) ? STONE : HWALL: 113 of the castle's walls stayed stone on
 * the C128 (a comparison game with the host, tools/parity, command 2,001, Dlvl 26). It needs
 * x and y in memory (load_maze() has many locals; here their addresses are taken), the
 * `filling` branch and the recursion.
 * Expect when fixed: "Emulation result 0".
 * Workaround: none in source; fixed in the pin's 112 (2026-12-08, ADR-0007), first by the
 * far-spaces fork's commit 25 (2026-12-04, far38:
 * CheckCrossBlockZPFlood() refuses a last use that also writes the register), which links
 * the C128 game from fc74. far38 changed four more functions of the game the same way
 * (mklev, savelev, inven_inuse, digactualhole: the spare copy was ACCU).
 * FLAGS: -e -n -Os
 */
struct rm { int glyph; signed char typ; char pad[5]; };
struct rm locs[40][21];
struct rm *cols[40];
int xmax, ymax, depth;
signed char filling;
signed char *volatile px, *volatile py;

__noinline void fill(int again)
{
	signed char x, y;

	px = &x; py = &y;
	for (x = 2; x <= xmax; x++)
		for (y = 0; y <= ymax; y++)
			if (filling == -1)
				cols[x][y].typ = (y < 2 || ((x % 2) && (y % 2))) ? 0 : 2;
			else
				cols[x][y].typ = filling;
	if (again && depth++ < 1)
		fill(0);
}

volatile int vx = 37, vy = 19, vf = -1;

int main(void)
{
	int x, y, bad = 0;

	xmax = vx; ymax = vy; filling = vf;
	for (x = 0; x < 40; x++)
		cols[x] = locs[x];
	fill(1);
	for (x = 2; x <= 37; x++)
		for (y = 0; y <= 19; y++)
			if (locs[x][y].typ != ((y < 2 || (x & 1 && y & 1)) ? 0 : 2))
				bad++;
	return bad > 99 ? 99 : bad;
}
