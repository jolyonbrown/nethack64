/* r100's second file: its own label "free", which main's file declared as a function */
extern unsigned char hits;

__asm skipzero
{
		cpy #0
		beq free
		inc hits
free:	rts
}

__noinline void call(unsigned char y)
{
	__asm {
		ldy y
		jsr skipzero
	}
}
