/* LD_PRELOAD: every passwd lookup says "wizard", with the caller's own uid */
#include <pwd.h>
#include <unistd.h>
#include <stddef.h>
static struct passwd w = { "wizard", "x", 0, 0, "", "/", "/bin/sh" };
struct passwd *getpwnam(const char *n) { (void) n; w.pw_uid = getuid(); return &w; }
struct passwd *getpwuid(uid_t u) { w.pw_uid = u; return &w; }
char *getlogin(void) { return "wizard"; }
