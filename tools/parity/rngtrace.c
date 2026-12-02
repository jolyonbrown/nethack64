/* LD_PRELOAD: srand48/lrand48 with glibc's arithmetic, each call logged to $NH_RNG_LOG:
   call number, the 48-bit state after it, the result, and the caller as an offset into
   its object (for addr2line) */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <execinfo.h>
static unsigned long long X;
static FILE *f;
static unsigned long n;
static void lg(long r, void *ra)
{
	Dl_info d;
	unsigned long off = 0;
	if (!f) {
		const char *p = getenv("NH_RNG_LOG");
		f = fopen(p ? p : "/dev/null", "w");
		setvbuf(f, 0, _IOLBF, 0);
	}
	void *bt[6];
	int nb = backtrace(bt, 6), i;
	(void) ra;
	fprintf(f, "%lu %012llx %ld", ++n, X, r);
	for (i = 1; i < nb && i < 5; i++) {
		off = 0;
		if (dladdr(bt[i], &d) && d.dli_fbase)
			off = (unsigned long) ((char *) bt[i] - (char *) d.dli_fbase);
		fprintf(f, " %lx", off);
	}
	fputc('\n', f);
}
void srand48(long s)
{
	X = (((unsigned long long) (unsigned long) (unsigned int) s) << 16 | 0x330E) & 0xffffffffffffULL;
	lg(-1, __builtin_return_address(0));
}
long lrand48(void)
{
	X = (X * 0x5DEECE66DULL + 0xB) & 0xffffffffffffULL;
	long r = (long) (X >> 17);
	lg(r, __builtin_return_address(0));
	return r;
}
