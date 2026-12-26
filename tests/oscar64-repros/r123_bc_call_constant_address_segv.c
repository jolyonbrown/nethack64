/* OSCAR64 REPRO r123 - COMPILER CRASH: -bc, A CALL THROUGH A POINTER MADE FROM A CONSTANT.
 * With -bc (byte code for all functions), calling a function pointer cast from an integer
 * constant, `((void (*)(void))0x5000)();`, segfaults the compiler (exit 139, no diagnostic)
 * at -O0 and -O2, in v1.32.273 and pin 132 (2026-12-26). The same through a global
 * variable (`fp = (bcfn)0x5000; fp();`) crashes too. Native code (the default) compiles
 * and runs it. Found building the bytecode interpreter bench (tools/bytecode/vmbench.py)
 * with -bc, to time Oscar64's own byte code against ours.
 * Expected: compiles (the emulation result is whatever runs at $5000; COMPILE-ONLY).
 * Workaround: call the address from __asm (`__asm { jsr $5000 }`).
 * NetHack impact: none (the game is native code; -bc is not used).
 * COMPILE-ONLY
 * FLAGS: -O2 -bc
 */
typedef void (*fn_t)(void);

int main(void)
{
    ((fn_t)0x5000)();
    return 0;
}
