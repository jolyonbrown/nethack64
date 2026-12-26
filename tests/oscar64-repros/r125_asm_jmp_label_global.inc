/* r125's other file, compiled after done() is defined: an __asm block whose JMP names its
 * own label "done" */
extern volatile char hit;

void f(void)
{
	__asm {
		lda #1
		sta hit
		jmp done
		lda #3
		sta hit
done:	nop
	}
}
