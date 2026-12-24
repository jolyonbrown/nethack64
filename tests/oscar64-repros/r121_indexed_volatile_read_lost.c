/* OSCAR64 REPRO r121 - ONE OF SEVERAL INDEXED VOLATILE READS THROUGH TWO LIVE INDICES IS LOST.
 * Found by the VIC-II demo lab (2026-12-24, its findings/f3). Of three reads,
 * tab1[t], tab2[u], tab1'[t], the middle one ($1000,u) is not performed. C89 5.1.2.3.
 * Fixed on upstream main 767a772, commit not identified (demo lab's check).
 * Expected: t_two reads $1000 indexed. Emulation result 0.
 * Actual (v1.32.273 and pin 131, -O1 to -O3): no read of $1000, result 1 (right at -O0).
 * Workaround: none known in C; do such reads in __asm.
 * NetHack impact: none found.
 * FLAGS: -e -O2
 */
#define V(a) (*(volatile unsigned char *)(a))
__noinline void t_two(void)
{
    char t = V(0xdd04), u = V(0x02);
    char a = ((volatile char *)0x10ff)[t];
    char b = ((volatile char *)0x1000)[u];
    char c = ((volatile char *)0x10fe)[t];
    V(0xd020) = 3;
}

static __noinline const unsigned char *code_t_two(void)
{
    /* the function's address, without a cast from a function pointer (error 3012) */
    unsigned a = __asm {
        lda #<t_two
        sta accu
        lda #>t_two
        sta accu + 1
    };
    return (const unsigned char *)a;
}

int main(void)
{
    const unsigned char *f = code_t_two();
    t_two();
    for (char i = 0; i < 40; i++)
        if ((f[i] == 0xbd || f[i] == 0xb9 || f[i] == 0xbe || f[i] == 0xbc)
            && f[i + 1] == 0x00 && f[i + 2] == 0x10)
            return 0;
    return 1;
}
