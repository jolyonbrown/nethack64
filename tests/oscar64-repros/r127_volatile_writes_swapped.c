/* OSCAR64 REPRO r127 - TWO VOLATILE WRITES COME OUT IN THE WRONG ORDER.
 * From the VIC-II demo lab (2026-12-27, its findings/f12). `char y = p, a = q;
 * P(0xd016) = a; P(0xd011) = y;` (p and q volatile) writes $D011 first: each read is moved
 * to its write, and the pairs swapped. C89 5.1.2.3: volatile accesses keep their order.
 * Expected: the STA $D016 comes before the STA $D011. Emulation result 0.
 * Actual (v1.32.273 and pin 132, -O0 to -O2 and -Os): $D011 first, result 1. Fixed on upstream
 * main 767a772 (the demo lab's check), commit not identified.
 * Workaround: write in __asm where the order matters (the HAL's REU, VIC and VDC writes are
 * already there; src/hal/screen80.c's header notes that Oscar64 may move a volatile access).
 * NetHack impact: none found.
 * FLAGS: -e -Os
 */
#define P(a) (*(volatile unsigned char *)(a))
__export volatile char p, q;
__noinline void two(void) { char y = p, a = q; P(0xd016) = a; P(0xd011) = y; }

static __noinline const unsigned char *code_two(void)
{
    /* the function's address, without a cast from a function pointer (error 3012) */
    unsigned a = __asm {
        lda #<two
        sta accu
        lda #>two
        sta accu + 1
    };
    return (const unsigned char *)a;
}

int main(void)
{
    const unsigned char *f = code_two();
    for (char i = 0; i < 40; i++)
        if (f[i] == 0x8d && f[i + 2] == 0xd0 && (f[i + 1] == 0x16 || f[i + 1] == 0x11))
            return f[i + 1] == 0x16 ? 0 : 1;
    return 2;
}
