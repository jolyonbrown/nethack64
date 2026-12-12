/* OSCAR64 REPRO r113 - FALLBACK CALL'S RESULT REPLACED BY INPUT POINTER.
 * Only one byte remains. Expected arg("x") to return stash (exit 0).
 * When copy is inlined, save runs but the native return path then loads
 * the original p from P2/P3 over ACCU (exit 1). The IR returns save's
 * result. Found on overflow in sq5's reduced banked VICE test.
 * v1.32.273, the pin and far48, native -Os, right at -O0 (2026-12-12).
 * Workaround: mark copy __noinline (nh_stash_arg in bankgen.py).
 * FLAGS: -n -Os -e
 */
volatile unsigned addr;
unsigned top;
char stack[1024], stash[128];

__noinline char *save(const char *s)
{
	stash[0] = s[0];
	return stash;
}

char *copy(const char *s)
{
	unsigned n = 0;
	while (n < 127 && s[n])
		n++;
	if (top + n + 1 > 1024)
		return save(s);
	char *d = stack + top;
	top += n + 1;
	d[n] = 0;
	while (n--)
		d[n] = s[n];
	return d;
}

__noinline char *arg(const char *p)
{
	addr = (unsigned)p;
	return addr ? copy(p) : (char *)p;
}

const char * volatile data;
int main(void)
{
	top = 1023;
	data = "x";
	return arg(data) != stash;
}
