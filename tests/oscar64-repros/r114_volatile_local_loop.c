/* OSCAR64 REPRO r114 - the optimiser drops a volatile local loop counter.
 * Expected: delay must initialise, read and update i. Emulation result 0.
 * Actual (pin 126 and far48, -Os): just RET in .int, RTS in .asm, result 1.
 * -O0 retains the loop. -O2 crashes the compiler on this file.
 * Found in src/main.c's C128 speed check, which then timed only timer setup.
 * Workaround: use a counted assembler loop for the timed interval.
 * FLAGS: -e -Os
 */
__noinline void delay(void)
{
    for (volatile unsigned i = 0; i < 500; i++)
        ;
}

int main(void)
{
    delay();
    unsigned char opcode = __asm {
        lda delay
        sta accu
    };
    return opcode == 0x60;
}
