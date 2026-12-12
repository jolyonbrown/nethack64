/* OSCAR64 REPRO r111 - NESTED DISPATCH OVERWRITES A LIVE PARAMETER.
 * Expected hold(123) to return 124 (exit 0). Actual 457 (exit 1): hold
 * keeps x in P0/P1 while inner writes leaf's first argument there.
 * v1.32.273, the pin and far48, native -O0 and -Os (2026-12-12).
 * Found in sq5's first shared string trampoline. Workaround: keep
 * each entry's original direct call path, sharing only the preparation.
 * FLAGS: -n -Os -e
 */
volatile unsigned a, b, sink;

__noinline unsigned dispatch(unsigned (*fn)(void))
{
	return fn();
}

__noinline unsigned inner(void);
__noinline unsigned hold(unsigned x)
{
	dispatch(inner);
	return x + 1;
}

__noinline unsigned outer(void)
{
	return hold(a);
}

__noinline unsigned leaf(unsigned x, unsigned y)
{
	sink = y;
	return x + 1;
}

__noinline unsigned inner(void)
{
	return leaf(b, b);
}

int main(void)
{
	a = 123;
	b = 456;
	return dispatch(outer) != 124;
}
