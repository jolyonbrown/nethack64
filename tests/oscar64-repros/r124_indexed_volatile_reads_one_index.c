/* OSCAR64 REPRO r124 - INDEXED VOLATILE READS THROUGH ONE INDEX ARE LOST.
 * The second form of compat #131 (r121), from the VIC-II demo lab (2026-12-26, its
 * findings/f3b): four reads of a volatile array at base+x, x loaded from an ordinary
 * global; the two in the middle ($10fe,x and $10fd,x) are not performed. C89 5.1.2.3.
 * With the globals declared volatile all four are kept. Fixed on upstream main 767a772
 * (demo lab's check of the listing at -O1 to -O3), commit not identified.
 * Expected: t_one reads $10fe and $10fd indexed. Emulation result 0.
 * Actual (v1.32.273 and pin 132, -O2): neither read, result 3.
 * Workaround: none known in C; do such reads in __asm.
 * NetHack impact: none found.
 * FLAGS: -e -O2
 */
char d, k;
#define P ((volatile char *)0x1000)
#define R(n) do { char v = P[(n) + x]; } while (0)
__noinline void t_one(void)
{
    char x = d, y = k;
    R(0xff); R(0xfe); R(0xfd); R(0xfc);
    *(volatile char *)0xd020 = 3;
    do { __asm volatile { } } while (--y);
    *(volatile char *)0xd020 = 4;
}

static __noinline const unsigned char *code_t_one(void)
{
    /* the function's address, without a cast from a function pointer (error 3012) */
    unsigned a = __asm {
        lda #<t_one
        sta accu
        lda #>t_one
        sta accu + 1
    };
    return (const unsigned char *)a;
}

static char reads(const unsigned char *f, unsigned char lo)
{
    for (char i = 0; i < 60; i++)
        if ((f[i] == 0xbd || f[i] == 0xb9 || f[i] == 0xbe || f[i] == 0xbc)
            && f[i + 1] == lo && f[i + 2] == 0x10)
            return 1;
    return 0;
}

int main(void)
{
    const unsigned char *f = code_t_one();
    d = 1;
    k = 2;
    t_one();
    return (reads(f, 0xfe) ? 0 : 1) | (reads(f, 0xfd) ? 0 : 2);
}
