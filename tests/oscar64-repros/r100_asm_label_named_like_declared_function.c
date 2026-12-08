/* OSCAR64 REPRO r100 - AN __asm LABEL WITH THE NAME OF A FUNCTION DECLARED IN ANOTHER FILE.
 * A label inside an __asm block whose name is a function that another file declared (and
 * nothing defines) is not used for that block's branches: "beq free" to the block's own
 * "free:" is assembled as BEQ with offset 0, which falls through to the next instruction.
 * No error and no warning. In one file the same thing is "error 3023: Duplicate label
 * definition". Native code and bytecode. The pin (109), the far fork to far36, the release
 * (2026-12-03); upstream main 4da3147 refuses it ("error 3027: Invalid branch target
 * 'free'"), so it no longer makes wrong code.
 * NetHack: the far runtime's page fault handler (tools/bank/farrt.py, nh_far_fault) had a
 * label "free" for a frame that holds no page, and NetHack's headers declare free(), which
 * the port never defines. Every free frame's first use was evicted as space 0, page 0: at
 * start-up twelve never-filled frames were written to REU $000000, the first page of bank
 * 64, where water_damage() starts. The first time the hero got wet the C128 hit a BRK there
 * (Medusa's level, a wizard-mode comparison game with the host, command 1,608).
 * Wider (2026-12-08): any forward branch in an __asm block takes a global of the label's name;
 * crt.c's multiply branches forward to "zero" and "one", so a program's global "one" makes a
 * multiply by 1 give 0 (autotest/asmlabelglobaltest.c). Fixed in the pin's 120-122
 * (2026-12-08, ADR-0007): a branch takes its block's own label; then upstream's error.
 * Expect when fixed: "Emulation result 0" (or an error that names the label).
 * Workaround: no generic label names in the runtime's __asm; farrt.py's is now "vacant".
 * The second file is r100_asm_label_named_like_declared_function.inc (not a .c, so run.py
 * takes it as no repro of its own).
 * FLAGS: -e -n -Os
 */
void free(void *p);	/* NetHack's system.h and the port's stdlib.h declare it so */

unsigned char hits;
void call(unsigned char y);

#pragma compile("r100_asm_label_named_like_declared_function.inc")

int main(void)
{
	call(0);	/* Y = 0: the INC is skipped */
	call(1);
	return hits - 1;
}
