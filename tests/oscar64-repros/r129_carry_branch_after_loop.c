/* OSCAR64 REPRO r129 - A BRANCH ON A CARRY THAT A LOOP BETWEEN HAS SET.
 * From the C64 build sq27 (2026-12-31): tty_create_nhwindow's NHW_MENU/NHW_TEXT case zeroes
 * fields in a loop that ends CPY #imm / BNE, then rejoins the BASE case's tail by BCC, a jump
 * that counts on the carry left clear by the switch's earlier CMP #6. The loop's CPY sets the
 * carry, so the BCC falls through into the default case: "Tried to create window type 25957"
 * (two bytes of ttyDisplay) at start-up. Here case 4/5's block ends
 *     LDA #0 / LDY #7 / loop: INY / STA (ACCU),y / CPY #$0a / BNE loop / LDY #$0b / BCC tail
 * and types 4 and 5 reach `bad = type`.
 * Expected: f(6), f(5), f(4), f(3) never reach the default. Emulation result 0.
 * Actual (v1.32.273, pin 132, upstream main c592e662 of 2026-12-31; -Os, also with -xb;
 * right at -O0, -O1, -O2 and -O3): result 5.
 * Workaround: none at the source level that holds as code moves; tools/bank/carryscan.py finds
 * the shape in a link's banks (a BCC after such a loop, with only carry-keeping instructions
 * between, can never be taken). For sq27, ttyDisplay stays far, which takes wintty.c back to code
 * without it (sq28).
 * NetHack impact: start-up panic in sq27 only; the scan finds no other site in sq26, sq27 or fc102.
 * The exact layout matters: small changes to this file (a `break` in the loop, a simpler alloc)
 * make the bug vanish.
 * FLAGS: -e -Os
 */
struct D { unsigned char rows, cols; };
struct W {
    short rows, cols, curx, cury, maxrow, maxcol;
};

struct D dd = { 25, 80 }, *disp = &dd;
struct W *wins[20];
int bad;
static struct W pool[8];
static int npool;

__noinline void *alloc(unsigned n) { return &pool[npool++]; }

__noinline int f(int type)
{
    struct W *w;
    int i, newid;

    w = (struct W *) alloc(sizeof(struct W));
    switch (type) {
    case 6:
        w->cols = disp->cols;
    case 3:
        break;
    case 4:
    case 5:
        w->maxrow = w->maxcol = 0;
        break;
    default:
        bad = type;
    }
    for (newid = 0; newid < 20; newid++) {
        if (wins[newid] == 0) {
        }
    }
    return newid;
}

int main(void)
{
    int t;
    for (t = 6; t >= 3; t--) {
        f(t);
        if (bad)
            return t;
    }
    return 0;
}
