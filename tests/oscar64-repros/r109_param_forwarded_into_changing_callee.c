/* OSCAR64 REPRO r109 - A PARAMETER PASSED ON IS READ BACK AFTER THE CALLEE CHANGED IT.
 * is_opt(optnam) passes optnam straight on as ccmp()'s second argument in a loop.
 * GlobalOptimizer lets the caller's parameter share the callee's parameter slot
 * (mForwardParam) and reads it from there again after each call, checking only the caller's
 * own argument for writes: ccmp() advances its parameter (s++), so from the second round
 * is_opt() compares against the advanced pointer and finds nothing. -O2, -Os and -O3 (-O0
 * and -O1 right). The pin (122) and the far fork (far45), 2026-12-12; an upstream bug.
 * NetHack (compat #119): the far-characters strcmp() writes its translated pointers back
 * into its parameters, so options.c's is_wc_option() loop compared against a page-cache
 * frame after the first call, and fc90's O menu listed 17 window-port options the host
 * hides (found by a BotHack game replayed on the C128). A diagnostic build counted 314
 * such forwards in fc90.
 * Expect when fixed: "Emulation result 0".
 * Workaround: none in source; fixed in the far fork (far46-far47, tools/oscar64-upstream/
 * patches/far-spaces/0026-0027: no forwarding into a parameter the callee changes, in C or
 * in __asm, nor into one of another type), proposed for the pin.
 * FLAGS: -e -Os
 */
char s1[4], s2[4], s3[4], in[4];

struct opt { const char *name; int flag; };
struct opt tab[] = { { s1, 1 }, { s2, 2 }, { s3, 3 }, { 0, 0 } };

__noinline char ccmp(const char *a, const char *s)
{
	while (*a && *a == *s)
	{
		a++;
		s++;
	}
	return *a - *s;
}

__noinline int is_opt(const char *optnam)
{
	int k = 0;
	while (tab[k].name)
	{
		if (ccmp(tab[k].name, optnam) == 0)
			return k + 1;
		k++;
	}
	return 0;
}

char * volatile vin;

int main(void)
{
	s1[0] = 'c'; s1[1] = 'a';
	s2[0] = 'c'; s2[1] = 'b';
	s3[0] = 'c'; s3[1] = 'c';
	in[0] = 'c'; in[1] = 'c';
	vin = in;
	return is_opt(vin) != 3;
}
