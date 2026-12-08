/* OSCAR64 REPRO r103 - AN OVERLAPPING ZERO PAGE COPY BECOMES A LOOP THAT COPIES DOWNWARDS.
 * After sobj(n, x, y) returns, x and y are still in its argument registers P2-P5, and the
 * call unb(x, y) wants them in P0-P3: LDA P2 / STA P0 ... LDA P5 / STA P3, a copy whose
 * source and destination overlap. At -Os BlockSizeCopyReduction() makes any run of three
 * or more such copies a loop, LDX #3 / LDA P2,x / STA P0,x / DEX / BPL, which copies the
 * last byte first: P2 and P3 get y before they are read for P0 and P1, so unb() gets (y, y).
 * Native -Os only; the default level, -O0 and -O2 keep the straight copies. The pin (109),
 * the release and the far fork to far39 (2026-12-05); upstream main 0092f88 too (it keeps
 * the order for a volatile copy only).
 * NetHack: dig.c mdig_tunnel(), if (!sobj_at(BOULDER, mtmp->mx, mtmp->my))
 * unblock_point(mtmp->mx, mtmp->my): a digging monster's tunnel stayed blocked to vision
 * and the square (y, y) was opened instead. On the C128 an umber hulk dug a Gehennom maze
 * (Dlvl 35), and a spellcaster across its tunnel could not see the hero, so it did not
 * summon monsters where the host's did (a comparison game with the host, tools/parity,
 * command 2,973). Any call that passes on arguments of the call before it is exposed.
 * Expect when fixed: "Emulation result 0".
 * Workaround: none in source; fixed in the pin's 114 (2026-12-08, ADR-0007), first by the
 * far-spaces fork's commit 27 (2026-12-05, far40:
 * no loop when a copy's source and destination may overlap), which links the C128 game
 * from fc79.
 * FLAGS: -e -n -Os
 */
struct m { char pad[12]; signed char mx, my; };
struct m mon[2];
int gx, gy, hits;

__noinline int sobj(int n, int x, int y)
{
	return n == x + y;
}

__noinline void unb(int x, int y)
{
	gx = x; gy = y;
}

__noinline void dig(struct m *mtmp)
{
	if (!sobj(427, mtmp->mx, mtmp->my))
		unb(mtmp->mx, mtmp->my);
}

int main(void)
{
	mon[0].mx = 14; mon[0].my = 5;
	mon[1].mx = 3; mon[1].my = 4;
	hits = sobj(7, mon[1].mx, mon[1].my);
	dig(&mon[hits]);
	unb(1, 2);
	dig(&mon[0]);
	return gx == 14 && gy == 5 ? 0 : 1;
}
