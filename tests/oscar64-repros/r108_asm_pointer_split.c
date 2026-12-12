/* OSCAR64 REPRO r108 - A 16-BIT LOCAL USED AS (PTR),Y IN __ASM IS SPLIT ACROSS REGISTERS.
 * fill() walks a pointer dst in a loop and stores through it in assembler (sta (dst),y).
 * The compiler keeps dst's low byte in a temporary and its high byte in the parameter's
 * register (or nowhere), so the asm's (dst),y uses a high byte that is never set, or the
 * loop's dst = src is dropped: every store goes to the first address. Pin (122), -Os -xb,
 * 2026-12-12 (also with dst a local copy of the parameter: src/hal/screen80.c rows(), whose
 * scroll then cleared one row of the C64 screen and hung its self-test).
 * Found writing the C64 squeeze's lever L1 (docs/C64-SQUEEZE-PLAN.md); compat #118.
 * Expect when fixed: "Emulation result 0".
 * Workaround: pass the pointer through a volatile global and copy it to a fixed zero page
 * pair inside the asm block (screen80.c: s80_pa via $FB/$FC).
 * FLAGS: -e -Os -xb
 */
char buf[4];

__noinline void fill(unsigned dst, unsigned stride)
{
	for (char y = 0; y < 4; y++)
	{
		unsigned src = dst + stride;
		__asm {
			lda #1
			ldy #0
			sta (dst),y
		}
		dst = src;
	}
}

int main(void)
{
	fill((unsigned)buf, 1);
	return (buf[1] != 1) | (buf[3] != 1) << 1;
}
