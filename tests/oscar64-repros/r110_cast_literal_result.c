/* OSCAR64 REPRO r110 - A CAST STRING RESULT LOSES ITS ADDRESS.
 * At -Os the call part(1) below gives $0001. Only the offset survives in
 * the intermediate code. Expected the address of the 'b' in "abc" (exit 0).
 * Found in a reduced test of the C64 bank wrappers. It also fails without
 * banks on v1.32.273, the pin and far48 (2026-12-12).
 * Workaround tested in VICE and the compiler's emulator, inside part():
 *     char * volatile p = (char *)"abc";
 *     return p + i;
 * FLAGS: -n -Os -e
 */
volatile unsigned addr;

char *part(int i)
{
	return (char *)"abc" + i;
}

int main(void)
{
	addr = (unsigned)part(1);
	return addr == 1;
}
