/* r94's second file: the same union and table type, as a second file including one header */
union u_s { int a; char b; };
struct procs { int (*add)(int, union u_s *); };

volatile int sink;

__noinline int part_deep(int a, int b, int c)
{
	sink = a + b + c;
	return a - b;
}

int part_add(int n, union u_s *p)
{
	return part_deep(n * 3, p->a * 5, 77);
}

struct procs wprocs = { part_add };
