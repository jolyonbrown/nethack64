# NetHack 3.4.3 for the Commodore 64 - build entry point.
#
#   make            EasyFlash cartridge  -> build/nethack-ef.crt   (primary target)
#   make prg        plain C64 program    -> build/nethack.prg      (quick iteration)
#   make prg128     the C128 build (VDC) -> build/nethack128.prg   (T2.13)
#   make run        build the cart and launch VICE with a 2 MB REU (ADR-0008: 2 MB minimum)
#   make run-prg    same for the .prg
#   make test       headless self-tests in VICE (AUTOTEST builds, debug cartridge)
#   make repros     re-run the Oscar64 compatibility repros (tests/oscar64-repros)
#   make upstream   fetch + verify NetHack 3.4.3 into upstream/nethack-3.4.3
#   make port-tree  derive port/ from upstream (ANSI + Oscar64 normalisation)
#   make memmap     summarise the last build's memory map
#   make clean
#
# Tools are found on PATH (tools/setup-*.sh links oscar64 to the ADR-0007 compiler and
# oscar64-plain to the plain release); override e.g.  make OSCAR64=oscar64-plain

OSCAR64  ?= oscar64
VICE     ?= x64sc
PYTHON   ?= python3
REUSIZE  ?= 2048
# EasyFlash hardware sub-type written into the .crt header:
#   0 = standard EasyFlash (default)
#   1 = "REU-aware" EasyFlash on Ultimate-family hardware ($DF00-$DF1F left
#       to the REU).  See docs/HARDWARE.md before relying on it.
CRT_SUBTYPE ?= 0

BUILD    := build
GEN      := $(BUILD)/gen
SRCS     := src/main.c src/hal/sys.c src/hal/reuprobe.c src/hal/screen80.c src/hal/rng.c
HDRS     := $(wildcard src/*.h src/hal/*.h) $(GEN)/font4x8.h
# the C128 in its own mode (T2.13): the VDC for the 80 columns, no KERNAL
SRCS128  := src/main.c src/hal/sys128.c src/hal/reuprobe.c src/hal/vdc80.c src/hal/rng.c
HDRS128  := $(wildcard src/*.h src/hal/*.h) $(GEN)/fontvdc.h

# -Os: code density matters more than speed for this project (see docs/ARCHITECTURE.md)
# -xb: the program never returns to BASIC (main ends in a reset), so with the pin's -Ot
#      (part of -Os) main need not keep BASIC's zero page and its callees save less
# -g : source-level debug info, .lbl labels for VICE, annotated .asm
OSCFLAGS ?= -Os -xb -g
OSC      := $(OSCAR64) $(OSCFLAGS) -i=src -i=$(GEN)

CRT      := $(BUILD)/nethack-ef.crt
PRG      := $(BUILD)/nethack.prg

.PHONY: all ef prg prg128 run run-prg test repros font upstream port-tree memmap clean help

all: ef

help:
	@sed -n '2,15p' Makefile

ef: $(CRT)
prg: $(PRG)

$(GEN)/font4x8.h: tools/mkfont4x8.py
	@mkdir -p $(GEN)
	$(PYTHON) tools/mkfont4x8.py $@

$(GEN)/fontvdc.h: tools/mkfont4x8.py
	@mkdir -p $(GEN)
	$(PYTHON) tools/mkfont4x8.py --vdc $@

font: $(GEN)/font4x8.h $(GEN)/fontvdc.h

# -tf=crt : EasyFlash image; bank 0 is copied to RAM at boot (oscar64 "main" region)
# the header name/sub-type are then set by tools/crtinfo.py (CRT format 1.1)
$(CRT): $(SRCS) $(HDRS)
	@mkdir -p $(BUILD)
	$(OSC) -tf=crt -o=$@ $(SRCS)
	@$(PYTHON) tools/crtinfo.py $@ --name "NETHACK-C64" --subtype $(CRT_SUBTYPE)

$(PRG): $(SRCS) $(HDRS)
	@mkdir -p $(BUILD)
	$(OSC) -o=$@ $(SRCS)

PRG128   := $(BUILD)/nethack128.prg
prg128: $(PRG128)

$(PRG128): $(SRCS128) $(HDRS128)
	@mkdir -p $(BUILD)
	$(OSC) -tm=c128 -o=$@ $(SRCS128)

# ---- self-test builds ----------------------------------------------------
$(BUILD)/test-ef.crt: $(SRCS) $(HDRS)
	@mkdir -p $(BUILD)
	$(OSC) -dAUTOTEST -tf=crt -o=$@ $(SRCS)

$(BUILD)/test.prg: $(SRCS) $(HDRS)
	@mkdir -p $(BUILD)
	$(OSC) -dAUTOTEST -o=$@ $(SRCS)

$(BUILD)/test128.prg: $(SRCS128) $(HDRS128)
	@mkdir -p $(BUILD)
	$(OSC) -dAUTOTEST -tm=c128 -o=$@ $(SRCS128)

test: $(BUILD)/test.prg $(BUILD)/test-ef.crt $(BUILD)/test128.prg
	VICE=$(VICE) $(PYTHON) tests/run_selftests.py $(BUILD)
	$(PYTHON) tests/c64_boot_test.py

repros:
	OSCAR64=$(OSCAR64) $(PYTHON) tests/oscar64-repros/run.py

# ---- running interactively -------------------------------------------------
run: $(CRT)
	$(VICE) -reu -reusize $(REUSIZE) -cartcrt $(CRT)

run-prg: $(PRG)
	$(VICE) -reu -reusize $(REUSIZE) -autostartprgmode 1 -autostart $(PRG)

# ---- NetHack source -----------------------------------------------------------
upstream:
	tools/fetch-nethack.sh

port-tree: upstream
	tools/prepare-port-tree.sh

memmap:
	$(PYTHON) tools/memmap.py $(BUILD)/*.map

clean:
	rm -rf $(BUILD)
