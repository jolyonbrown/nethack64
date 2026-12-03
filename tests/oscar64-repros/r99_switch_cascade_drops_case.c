/* OSCAR64 REPRO r99 - A SWITCH LOSES THE CASE THAT FOLLOWS A RANGE OF CASES.
 * The native code generator's CompressSwitchCascade() folds a chain of compares on one value
 * into fewer branches. It tested the new compare's constant where it meant the previous one,
 * and did not check that the block leaves the carry alone: with cases 1-6 sharing a block and
 * case 7 its own, "v <= 6" and "v == 7" became one CMP #7 / BCC, and 7 went to the default.
 * Native code at every level here (in mattacku() at -Os); bytecode right. v1.32.273
 * (oscar64-plain), ~/src/oscar64 9408778, the pin (107), the far fork to far35 (2026-12-03).
 * Upstream main 4da3147 is right: fixed by 322d7d4 (2026-09-21, "Fix issue in switch cascade
 * optimization"), found by bisecting.
 * NetHack: mhitu.c's mattacku() switches on the attack type; AT_HUGS is 7, after AT_CLAW to
 * AT_STNG (1-6, one block), so on the C128 no monster ever hugged. Found by the comparison
 * with the host (tools/parity, a wizard-mode bot game, command 1,284: an owlbear's hug after
 * "Die?" missing, the generator 4 draws behind, then a scorpion's sting poisoned).
 * Expect when fixed: "Emulation result 0".
 * Workaround: none in source; fixed in the pin's 108 (2026-12-03, ADR-0007), first by the
 * far-spaces fork's commit 24 (2026-12-03, far36: upstream's CompressSwitchCascade()
 * change), which links the C128 game from fc69.
 * FLAGS: -e -n -Os
 */
int calls[8];

__noinline void hit(int k)
{
	calls[k]++;
}

__noinline void sw(unsigned char t, int range2)
{
	switch (t) {
	case 1: case 3: case 2: case 6: case 5: case 4: case 16:
		if (!range2) hit(0);
		break;
	case 7:
		hit(1);
		break;
	case 15:
		hit(2);
		break;
	case 13:
		if (!range2) hit(3);
		break;
	case 11:
		if (!range2) hit(4);
		break;
	case 12:
		if (range2) hit(5);
		break;
	case 10:
		if (range2) hit(6);
		break;
	case 254:
		hit(7);
		break;
	}
}

volatile int base = 0;

int main(void)
{
	int t;

	for (t = 0; t < 256; t++)
		sw(base + t, 0);
	return calls[0] == 7 && calls[1] == 1 && calls[2] == 1 && calls[3] == 1 && calls[4] == 1
		&& calls[5] == 0 && calls[6] == 0 && calls[7] == 1 ? 0 : 1;
}
