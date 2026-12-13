/* Run with run_sq7.py against the generated C64 port and its eight-frame cache. */
#include "hack.h"
#include "nhbank.h"
#include "screen80.h"
#include "func_tab.h"

static int probe_command(void) { return 317; }
/* Match the mutable seven-byte rows and the wizard insertion in cmd.c. */
struct ext_func_tab extcmdlist[34] = {
	{ "probe", "test", probe_command, TRUE }
};
#pragma fardefault()

extern void nh_far_init(void);
extern int n_dgns;
extern const char * const flash_types[];

static unsigned pos;
static char image[1024], nearbuf[64];
static volatile unsigned char vectors[7];

static void finish(char status)
{
	*(volatile char *)0xd7ff = status;
	for (;;) ;
}

/* Enough of the file layer for save_dungeon and restore_dungeon, no branches. */
void bwrite(int fd, genericptr_t p, unsigned n)
{
	memcpy(image + pos, p, n);
	pos += n;
}

int mread(int fd, genericptr_t p, unsigned n)
{
	memcpy(p, image + pos, n);
	pos += n;
	return n;
}

unsigned nh_dgnalloc(unsigned n) { finish(20); return 0x8000; }
void nh_dgnfree(unsigned p, unsigned n) { finish(21); }
void panic(const char *s, ...) { finish(22); }

/* Read physical RAM as the HAL does. Save the RTI and all six vector bytes. */
static void snapshot(void)
{
	__asm {
		php
		sei
		lda $01
		pha
		lda #$34
		sta $01
		lda $ff40
		sta vectors
		lda $fffa
		sta vectors + 1
		lda $fffb
		sta vectors + 2
		lda $fffc
		sta vectors + 3
		lda $fffd
		sta vectors + 4
		lda $fffe
		sta vectors + 5
		lda $ffff
		sta vectors + 6
		pla
		sta $01
		plp
	}
}

#pragma code(nhbank_2)
__noinline void format(char *out)
{
	/* sformat must regain bank 2 for both the next directive and its %s. */
	sprintf(out, "%d %s %ld %s", -1234, "EF", 1234567L, "back");
	if (nh_bank != 2 || strcmp(out, "-1234 EF 1234567 back"))
		finish(2);
}
#pragma code(code)

int main(void)
{
	char saved[7];
	char *p = (char *)0xfc00;
	nh_far_init();
	s80_init(1, 0);
	snapshot();
	for (int i = 0; i < 7; i++) saved[i] = vectors[i];
	if (saved[0] != 0x40 || saved[1] != 0x40 || saved[2] != 0xff)
		finish(3);
	format(nearbuf);
	format(p + 768);
	if (nh_bank || strcmp(p + 768, nearbuf)) finish(4);

	for (unsigned i = 0; i < 1024; i++)
		p[i] = (char)(i ^ (i >> 8) ^ 0x5a);
	s80_clear();
	s80_putc_at(79, 24, 'Z');
	if (s80_char_at(79, 24) != 'Z') finish(5);
	/* Displace all four pages, including the last TLB entry for space 6. */
	for (int i = 1; i <= 12; i++) *(p - i * 256) = (char)i;
	for (unsigned i = 0; i < 1024; i++)
		if (p[i] != (char)(i ^ (i >> 8) ^ 0x5a)) finish(6);
	snapshot();
	for (int i = 0; i < 7; i++) if (saved[i] != vectors[i]) finish(7);

	n_dgns = MAXDUNGEON;
	for (int i = 0; i < MAXDUNGEON; i++) {
		dungeons[i].dname[0] = 'A' + i;
		dungeons[i].dname[1] = 0;
		dungeons[i].depth_start = 320 + i;
		dungeons[i].ledger_start = 0;
		dungeons[i].num_dunlevs = 0;
	}
	save_dungeon(1, TRUE, FALSE);
	for (int i = 0; i < MAXDUNGEON; i++) {
		if (image[2 + i * 48] != 'A' + i) finish(8);
		dungeons[i].dname[0] = '?';
		dungeons[i].depth_start = -1;
	}
	pos = 0;
	restore_dungeon(1);
	for (int i = 0; i < MAXDUNGEON; i++) {
		const char *s = NH_DTEXT(dungeons[i].dname);
		if (s[0] != 'A' + i || s[1] || dungeons[i].depth_start != 320 + i)
			finish(9);
	}
	nh_farmove(0x8000, 7, (unsigned)nearbuf, 0, strlen(nearbuf) + 1);
	for (int i = 0; i < 5; i++)
		if (strcmp(nh_hname(0x8000, 7, strlen(nearbuf) + 1), nearbuf)) finish(10);
	NhRect query = { 2, 3, 4, 5 };
	init_rect();
	NhRect *r = get_rect(&query);
	if (!r || r->hx != COLNO - 1 || r->hy != ROWNO - 1) finish(11);
	/* An index unknown to the optimiser keeps the tables in the link. */
	int j = vectors[0] >> 6;
	if (strcmp(monexplain[j], "ant or other insect") ||
	    strcmp(objexplain[j], "strange object") ||
	    strcmp(oclass_names[j], "illegal objects") ||
	    strcmp(flash_types[j], "bolt of fire")) finish(12);
	extcmdlist[j] = extcmdlist[0];
	const struct ext_func_tab *entry = &extcmdlist[j];
	if (strcmp(entry->ef_txt, "probe") || (*entry->ef_funct)() != 317)
		finish(13);
	finish(0);
	return 0;
}
