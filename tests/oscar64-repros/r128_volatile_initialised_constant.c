/* OSCAR64 REPRO r128 - AN INITIALISED VOLATILE THAT C NEVER WRITES IS READ AS A CONSTANT.
 * From the VIC-II demo lab (2026-12-27, its findings/f15). `volatile char v = 5;` with no
 * write in the program: `*(volatile char *)0xd020 = v;` becomes LDA #5, though a monitor,
 * another program or an interrupt may change v (C89 6.5.3: a volatile may be modified in
 * ways unknown to the implementation). Without the initialiser, or with a store in an
 * __asm block, v is read (checked 2026-12-27: the far runtime's nh_rpage, which only its
 * __asm writes, is read in sq10's listing).
 * Expected: main reads v. Emulation result 0.
 * Actual (v1.32.273 and pin 132, -O2 and -Os; -O0 and -O1 are right): LDA #5, result 1. Fixed on upstream main
 * 767a772 (the demo lab's check), commit not identified.
 * Workaround: no initialiser (set it at run time), or read it in __asm.
 * NetHack impact: none found (no initialised volatile is left only to others to write).
 * FLAGS: -e -Os
 */
__export volatile char v = 5;
__noinline void show(void) { *(volatile char *)0xd020 = v; }

static __noinline const unsigned char *code_show(void)
{
    unsigned a = __asm {
        lda #<show
        sta accu
        lda #>show
        sta accu + 1
    };
    return (const unsigned char *)a;
}

int main(void)
{
    const unsigned char *f = code_show();
    for (char i = 0; i < 20; i++)
        if (f[i] == 0xa9 && f[i + 1] == 5)
            return 1;   /* LDA #5 */
    return 0;
}
