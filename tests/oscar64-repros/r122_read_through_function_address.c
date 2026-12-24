/* OSCAR64 REPRO r122 - COMPILER CRASH: READING A FUNCTION'S CODE THROUGH ITS ADDRESS.
 * A function's address cast to an integer and back to a data pointer, then read:
 * `p = (const unsigned char *)(unsigned)f; return p[0];` makes the compiler segfault
 * (exit 139, no diagnostic) at -O0 and -O2, in v1.32.273 and pin 131 (2026-12-24).
 * The cast alone, `(unsigned)f`, compiles and runs; the read is what crashes. A direct
 * `(const unsigned char *)f` is rejected with error 3012 instead. Found while writing
 * r119-r121, which take function addresses through __asm instead (as r114 does).
 * Expected: compiles (the emulation result is whatever the first opcode is).
 * Workaround: take the address in __asm (`lda #<f`, `lda #>f` into accu).
 * NetHack impact: none (nothing reads code bytes).
 * COMPILE-ONLY
 * FLAGS: -O2
 */
void f(void) {}

int main(void)
{
    const unsigned char *p = (const unsigned char *)(unsigned)f;
    return p[0];
}
