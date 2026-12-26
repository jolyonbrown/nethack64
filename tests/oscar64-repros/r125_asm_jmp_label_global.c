/* OSCAR64 REPRO r125 - an __asm block's JMP to its own label goes to a global function of
 * that name defined in a file compiled earlier
 * NetHack: src/hal/screen80.c's draw() ended its fast path with "jmp done"; in the whole
 * game, which compiles end.c first, that went to NetHack's done() (through its bank stub),
 * and the C64 crashed at the first space it drew (2026-12-26). The plain PRG has no done(),
 * so make test and the bench passed. Branches (bmi done) stay local; only the JMP is taken.
 * With done() defined earlier in the same file the label is rejected (error 3023:
 * Duplicate label definition), and with the other file compiled after, the label wins.
 * The __asm is in r125_asm_jmp_label_global.inc, which #pragma compile compiles after this
 * file, as the game compiles screen80.c after end.c.
 * Expect when fixed: emulation result 0 (the local label wins, or the clash is an error).
 * Workaround: labels no global uses (screen80.c's draw() prefixes them dl_).
 * FLAGS: -e
 */
#pragma compile("r125_asm_jmp_label_global.inc")

volatile char hit;

void done(void)
{
	hit = 2;
}

void f(void);

int main(void)
{
	hit = 0;
	f();
	return hit == 1 ? 0 : 1;
}
