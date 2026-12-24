/* OSCAR64 REPRO r120 - __hwinterrupt SAVES Y WHEN THE HANDLER USES X, AND X WHEN IT USES Y.
 * Found by the VIC-II demo lab (2026-12-24, its findings/f2). The interrupt prologue's call
 * `CollectZeroPageSet(zpLocal, zpGlobal, yreg, xreg, true)` (NativeCodeGenerator.cpp,
 * pin line 69362) passes the two flags swapped against the declaration (xreg, yreg), so
 * the interrupted program's index register is destroyed. Right at -O0; wrong from -O1.
 * Upstream main 767a772 has the right order.
 * Expected: the handler's prologue saves X (PHA, TXA, PHA). Emulation result 0.
 * Actual (v1.32.273 and pin 131, -O1 to -O3): it saves Y (TYA, PHA), result 1; with the
 * swap fixed, result 0 at all five levels (2026-12-24).
 * Workaround: none in source short of using both registers or writing the handler in asm;
 * fix: swap the two arguments back (a one-line pin candidate, TO-DECIDE 2026-12-24).
 * NetHack impact: none; nothing in port/ or src/ uses __interrupt or __hwinterrupt.
 * FLAGS: -e -O2
 */
#define V(a) (*(volatile unsigned char *)(a))
__hwinterrupt void irq(void)
{
    char t = V(0xdd04);
    char v = ((volatile char *)0x10ff)[t];
    V(0xd019) = 0xff;
}

static __noinline const unsigned char *code_irq(void)
{
    /* the function's address, without a cast from a function pointer (error 3012) */
    unsigned a = __asm {
        lda #<irq
        sta accu
        lda #>irq
        sta accu + 1
    };
    return (const unsigned char *)a;
}

int main(void)
{
    const unsigned char *f = code_irq();
    *(void **)0x0314 = irq;     /* keep it, without touching the emulator's vectors */
    for (char i = 0; i < 6; i++)
        if (f[i] == 0x8a)       /* TXA */
            return 0;
    return 1;
}
