/* OSCAR64 REPRO r112 - GLOBAL SNAPSHOT RELOADED AFTER INDIRECT CALL.
 * Expected g == before + 1 (exit 0). The native code reads g twice
 * after JSR bcexec and compares g with g + 1 (exit 1).
 * v1.32.273, the pin and far48, native -O0 and -Os (2026-12-12).
 * Found while checking nh_stash_next in a reduced banked test. Use a
 * known initial value or take the snapshot through a volatile pointer.
 * FLAGS: -n -Os -e
 */
unsigned char g;
void (* volatile fn)(void);
void bump(void) { g++; }

__noinline int check(void)
{
	unsigned char before = g;
	fn();
	return g != before + 1;
}

int main(void)
{
	fn = bump;
	return check();
}
