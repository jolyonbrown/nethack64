/* OSCAR64 REPRO r119 - A VOLATILE READ WHOSE VALUE IS DISCARDED IS NOT PERFORMED.
 * Found by the VIC-II demo lab (2026-12-24, its findings/f1). C89 3.5.3 and 5.1.2.3: an
 * access to a volatile object is a side effect and must be performed. The usual victim is
 * reading a register for its side effect, e.g. acknowledging a CIA interrupt (`cia1.icr;`).
 * Expected: each t_* starts with an absolute read of its register. Emulation result 0.
 * Actual (v1.32.273 and pin 131, every level -O0 to -O3): (void)*p, *p and s.a compile to a bare RTS,
 * result 7. Upstream main 767a772 performs the (void) form only (demo lab's check).
 * Workaround: read into a local, `char x = *p;` (t_local, kept in every build).
 * NetHack impact: none found; no discarded volatile reads in src/ (grep, 2026-12-24).
 * FLAGS: -e -O2
 */
#define V(a) (*(volatile unsigned char *)(a))
struct S { volatile unsigned char a; };
__noinline void t_cast(void)   { (void)V(0xdc0d); }
__noinline void t_bare(void)   { V(0xdd0d); }
__noinline void t_member(void) { (*(struct S *)0xd01e).a; }

static char reads(const unsigned char *f, unsigned addr)
{
    /* LDA, LDX, LDY or BIT absolute of addr */
    return (f[0] == 0xad || f[0] == 0xae || f[0] == 0xac || f[0] == 0x2c)
        && f[1] == (addr & 0xff) && f[2] == (addr >> 8);
}

static __noinline const unsigned char *code_t_cast(void)
{
    /* the function's address, without a cast from a function pointer (error 3012) */
    unsigned a = __asm {
        lda #<t_cast
        sta accu
        lda #>t_cast
        sta accu + 1
    };
    return (const unsigned char *)a;
}

static __noinline const unsigned char *code_t_bare(void)
{
    /* the function's address, without a cast from a function pointer (error 3012) */
    unsigned a = __asm {
        lda #<t_bare
        sta accu
        lda #>t_bare
        sta accu + 1
    };
    return (const unsigned char *)a;
}

static __noinline const unsigned char *code_t_member(void)
{
    /* the function's address, without a cast from a function pointer (error 3012) */
    unsigned a = __asm {
        lda #<t_member
        sta accu
        lda #>t_member
        sta accu + 1
    };
    return (const unsigned char *)a;
}

int main(void)
{
    t_cast(); t_bare(); t_member();
    return (reads(code_t_cast(), 0xdc0d) ? 0 : 1)
         | (reads(code_t_bare(), 0xdd0d) ? 0 : 2)
         | (reads(code_t_member(), 0xd01e) ? 0 : 4);
}
