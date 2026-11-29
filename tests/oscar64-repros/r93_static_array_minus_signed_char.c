/* OSCAR64 REPRO r93 - A STATIC ARRAY INDEXED BY MINUS A SIGNED CHAR LOSES THE SIGN.
 * tab[-c], tab[-c - 1] and tab[-(c + 1)], c a signed char read from memory and tab an array
 * at a fixed address, become "the address of tab minus c" in 16 bits with c's high byte taken
 * as 0, not as c's sign: for c = -2, tab[-(c + 1)] reads tab - 255 ("LDA #<tab-1; SBC c; ...;
 * LDA #>tab; SBC #0"), not tab[1]. Every level, -O0 too: the pin (v1.32.273 + its patches,
 * 2db41d8a), the release, upstream 4da3147 and the far fork (2026-11-29). An index with a
 * positive term (tab[10 - c], tab[-c + 10]), a pointer variable (q[-c]) or an int c is right.
 * NetHack: sp_lev.c, six places that turn a special level's "random" entry (stored as -1 to
 * -10) into a slot of its shuffled list: robjects[-(o->class + 1)] in create_object() (the
 * castle's objects of class object[1] read 'a' from robjects - 255: the panic
 * "create_object: unexpected object class 'a'", found 2026-11-29 on fc60), rloc_x[- *x - 1]
 * and rloc_y[] in get_location(), rmonst[- m->class - 1], ralign[-m->align - 1] (twice).
 * Expect when fixed: "Emulation result 0".
 * Workaround: tab[-1 - c], which comes out right for c from -1 to -10 (an 8-bit index, 0 to 9,
 * as sp_lev.c's guards ensure); sp_lev.c's six places use it.
 * FLAGS: -e -Os -n
 */
static char tab[10] = { 0, 1, 2, 3, 4, 5, 6, 7, 8, 9 };
struct ob { signed char a, cls; };
volatile signed char gv[10] = { -1, -2, -3, -4, -5, -6, -7, -8, -9, -10 };

__noinline int pick(struct ob *o)
{
	return tab[-(o->cls + 1)];
}

int main(void)
{
	int i, bad = 0;
	struct ob o;

	for (i = 0; i < 10; i++) {
		o.cls = gv[i];
		if (pick(&o) != i)
			bad++;
	}
	return bad;
}
