/* OSCAR64 REPRO r94 - A CALL THROUGH A POINTER WHOSE TYPE HAS A UNION PARAMETER, DECLARED IN
 * TWO FILES, OVERWRITES THE CALLER'S PARAMETERS.
 * CheckFastcall places each function's parameter area above the areas of every function it
 * may call; for a call through a pointer it takes every address-taken function whose type
 * IsSame() as the pointer's. Each file parses its own copy of the union, and IsSame()
 * compares unions only by identity (r80), so the function in the other file is not counted
 * as a callee: what it calls gets parameter areas that overlap the caller's, and the call
 * overwrites them. Here caller(1, 2, 3) returns 88: part_deep's parameters land on caller's.
 * -O0 and the default level, native, and bytecode (-Os and -O2 lay it out otherwise by
 * chance): v1.32.273 (oscar64-plain), ~/src/oscar64 9408778, the pin, the far fork
 * (2026-11-29). In one file, or with a struct for the union, it is right.
 * NetHack: windowprocs.win_add_menu takes `const anything *` (union any_s), so no call of
 * add_menu() counted tty_add_menu() and its callees. The C128's wizard-mode level menu
 * (dungeon.c's print_branch(), 2026-11-29 on fc62): after each add_menu() the
 * lchoices pointer, a parameter in the static area, had been overwritten by tty_add_menu's
 * own call, so the letter and index were incremented somewhere else in memory, the loop's
 * branch pointer was lost and the Mines' stair never listed. Every menu built by a
 * function with parameters live across add_menu() is exposed.
 * Expect when fixed: "Emulation result 0".
 * Workaround: none in source that keeps add_menu()'s type. Fixed by the pin's commit 100
 * (2026-12-01; the far-spaces fork's commit 23, 2026-11-29): unions compared as structs
 * are, by tag and size, r80's scratch fix.
 * The second file is r94_union_param_pointer_call.inc.
 * FLAGS: -e -n
 */
union u_s { int a; char b; };
struct procs { int (*add)(int, union u_s *); };
extern struct procs wprocs;

__noinline int caller(int x, int y, int z)
{
	union u_s u;
	u.a = x;
	wprocs.add(y, &u);
	return x + y + z;
}

#pragma compile("r94_union_param_pointer_call.inc")

int main(void)
{
	return caller(1, 2, 3) - 6;
}
