/* OSCAR64 REPRO r97 - A RESULT STORED OVER THE POINTER IT IS STILL READ THROUGH.
 * tell(f) returns p->pos - (p->back >= 0), p from a call (in ACCU). The result is built
 * in T and copied to ACCU at the head of the exit block, which the -1L path joins too.
 * JoinCommonHeadSequence() moves that copy up into the predecessors (their last stores
 * to T become stores to ACCU); CanMoveStoreUp() checked what follows each store for uses
 * of T and for memory the new store may alias, but not for uses of ACCU: the predecessor
 * still reads p->pos through (ACCU),y after the moved STA ACCU, so only the low byte is
 * right. Native, -O1 and up; -O0 and bytecode are right. v1.32.273 (oscar64-plain),
 * ~/src/oscar64 9408778, the pin (101), the far fork to far33, upstream main 4da3147
 * (2026-12-02).
 * NetHack: the C64 port's ftell() (port/sys/c64/c64sys.c): init_rumors() read the rumors
 * file's offsets as $00050043 and $2e450040 for 67 and 42816, so every rumor read missed and
 * random engravings fell back to their own short list. Found by the comparison with the
 * host (tools/parity, a wizard-mode bot game, command 721: the level teleport to Dlvl 7).
 * Expect when fixed: "Emulation result 0".
 * Workaround: none in source; fixed in the pin's 104 (2026-12-02, ADR-0007), first by the
 * far-spaces fork's commit 25 (2026-12-02, far34:
 * CanMoveStoreUp() refuses when anything after the store reads or writes its destination),
 * which links the C128 game.
 * FLAGS: -e -n -Os
 */
struct nh_fd {
	char used, wr, dirty;
	unsigned char dir;
	long pos, size;
	unsigned first, blk, bidx;
	int back;
};
struct nh_fd fds[4];

__noinline struct nh_fd *fdp(int fd)
{
	return fd >= 0 && fd < 4 && fds[fd].used ? &fds[fd] : (struct nh_fd *) 0;
}

__noinline long tell(int f)
{
	struct nh_fd *p = f > 0 && f < 7 ? fdp(f - 1) : (struct nh_fd *) 0;

	return p ? p->pos - (p->back >= 0) : -1L;
}

volatile int which = 2;

int main(void)
{
	fds[1].used = 1;
	fds[1].pos = 42816L;
	fds[1].back = -1;
	return tell(which) == 42816L ? 0 : 1;
}
