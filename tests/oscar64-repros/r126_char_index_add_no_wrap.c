/* OSCAR64 REPRO r126 - A CHAR INDEX STEPPED BY A CONSTANT IN A LOOP DOES NOT WRAP AT 256.
 * From the VIC-II demo lab (2026-12-27, its findings/f14). With `char w`,
 * `for (...) { w += 7; out[k] = table[w]; }` is compiled as LDA table+7,x with x the old w,
 * so for w >= 249 it reads up to 7 bytes behind the table instead of wrapping (C89 6.2.1.2:
 * an unsigned char's arithmetic wraps). Reading first, then adding, is right; so is
 * table[(char)(w + 7)]. Also for a signed char cast to unsigned char. Not outside a loop.
 * Expected: out[36] is 6 (3 + 37 * 7 = 262). Emulation result 0.
 * Actual (v1.32.273 and pin 132, -O2 and -Os, so the game's -Os -xb): result 1. -O1 is
 * right. Fixed on upstream main 767a772 (the demo lab's check), commit not identified.
 * Workaround: read before the step, or index with (char)(w + K).
 * NetHack impact: none found; it needs a char index meant to wrap past 255 (a hash, a ring
 * buffer), and the comparison set plays on the C64 as on the host.
 * FLAGS: -e -Os
 */
__export char table[256], behind[8], out[40];
__noinline void walk(char w) { for (char k = 0; k < 40; k++) { w += 7; out[k] = table[w]; } }
int main(void)
{
    for (int i = 0; i < 256; i++) table[i] = i;
    for (char i = 0; i < 8; i++) behind[i] = 0xee;
    walk(3);
    return out[36] == 6 ? 0 : 1;
}
