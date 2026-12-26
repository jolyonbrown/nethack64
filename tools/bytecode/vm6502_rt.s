; The bytecode interpreter's runtime: entry from C, dispatch, calls and returns, branches,
; switch tables, arithmetic routines, native adapters, traps.  ca65; included by the bench's
; generated source (build/vmbench/bench.s), which supplies the handlers (F.., E..), the
; dispatch tables (JLO/JHI, EJLO/EJHI), the directory (DLO/DHI/DNP/DKIND/DRC), the address
; table (ATLO/ATHI), STACKS and FRAMES_TOP.  See tools/bytecode/vm6502.py for the machine.

IP = $F7            ; the current instruction
FP = $F9            ; cell 0 of the current frame
T0 = $FB            ; scratch pointer
T1 = $FD            ; scratch
SLO = STACKS
SHI = STACKS + $100
STK_EMPTY = $F0

; ---- the mailbox: C fills BCFN and BCARGS, calls BASE, reads BCERR and BCRES ----
        jmp bc_call
BCFN:   .byte 0             ; +3  the function's directory index
BCERR:  .byte 0             ; +4  0, or the trap that stopped it
BCRES:  .res 8              ; +5  the result's cells, low first
BCARGS: .res 32             ; +13 the argument cells, first first
CNT:    .res 3              ; +45 instructions executed (only when built with COUNT)
FMB:    .word 0             ; frame memory base of the current frame
SAVESP: .byte 0
SAVEX:  .byte 0
SAVEX2: .byte 0
TMP:    .word 0
HLEN:   .byte 0
SWT:    .word 0
SWV:    .word 0
SWD:    .word 0
SWK:    .byte 0
SWE:    .word 0
M0:     .res 4
R0:     .res 4
DQ:     .res 4
DR:     .res 4
DV:     .res 4
SGN:    .byte 0

bc_call:
        stx SAVEX
        lda #0
        sta BCERR
        sta CNT
        sta CNT+1
        sta CNT+2
        ldy BCFN
        lda DNP,y
        asl
        sta T1
        ldx #STK_EMPTY
        ldy #0
@args:  cpy T1
        beq @go
        dex
        lda BCARGS,y
        sta SLO,x
        iny
        lda BCARGS,y
        sta SHI,x
        iny
        jmp @args
@go:    lda #<FRAMES_TOP
        sta FP
        sta FMB
        lda #>FRAMES_TOP
        sta FP+1
        sta FMB+1
        stx T1
        tsx
        stx SAVESP
        ldx T1
        lda #>(bc_exit-1)
        pha
        lda #<(bc_exit-1)
        pha
        ldy BCFN
        jmp do_call

bc_exit:
        ; the result's cells are on top, cell 0 deepest: copy them out, low first
        ldy BCFN
        lda DRC,y
        beq @done
        sta T1
        txa
        clc
        adc T1
        tax
        dex
        ldy #0
@res:   lda SLO,x
        sta BCRES,y
        iny
        lda SHI,x
        sta BCRES,y
        iny
        dex
        dec T1
        bne @res
@done:  ldx SAVEX
        rts

; ---- traps: back to C with the reason in BCERR ----
trap_op:    lda #1
            bne trap
trap_far:   lda #2
            bne trap
trap_frame: lda #3
            bne trap
trap_fn:    lda #4
            bne trap
trap_stack: lda #5
trap:       sta BCERR
            ldx SAVESP
            txs
            ldx SAVEX
            rts

; ---- dispatch ----
next:
.ifdef COUNT
        inc CNT
        bne :+
        inc CNT+1
        bne :+
        inc CNT+2
:
.endif
        ldy #0
        lda (IP),y
        tay
        lda JLO,y
        sta J+1
        lda JHI,y
        sta J+2
J:      jmp trap_op

do_escape:
        ldy #1
        lda (IP),y
        tay
        lda EJLO,y
        sta J+1
        lda EJHI,y
        sta J+2
        jmp J

adv1:   inc IP
        bne next
        inc IP+1
        jmp next

advn:   clc
        adc IP
        sta IP
        bcc next
        inc IP+1
        jmp next

; a taken branch: Y = the displacement's offset in the instruction, A = the instruction's length
br8:    sta T1+1
        lda (IP),y
        tay
        clc
        lda IP
        adc T1+1
        sta IP
        bcc :+
        inc IP+1
:       tya
        bmi @neg
        clc
        adc IP
        sta IP
        bcc @n
        inc IP+1
@n:     jmp next
@neg:   clc
        adc IP
        sta IP
        bcs @n
        dec IP+1
        jmp next

br16:   clc
        adc IP
        sta T1
        lda IP+1
        adc #0
        sta T1+1
        lda (IP),y
        clc
        adc T1
        sta T1
        iny
        lda (IP),y
        adc T1+1
        sta IP+1
        lda T1
        sta IP
        jmp next

; ---- calls: Y = the directory index, the 6502 address to resume at pushed ----
do_call:
        lda DKIND,y
        beq :+
        lda DLO,y
        sta J+1
        lda DHI,y
        sta J+2
        jmp J               ; a native adapter; its RTS resumes
:       lda DLO,y
        sta T0
        lda DHI,y
        sta T0+1
        lda IP+1
        pha
        lda IP
        pha
        lda FP+1
        pha
        lda FP
        pha
        lda FMB+1
        pha
        lda FMB
        pha
        lda DNP,y
        sta T1              ; argument cells
        ldy #0
        lda (T0),y          ; local cells
        clc
        adc T1
        bcc :+
        jmp trap_frame
:       asl
        sta TMP
        lda #0
        rol
        sta TMP+1           ; the cells' bytes
        sec
        lda FMB
        sbc TMP
        sta FP
        lda FMB+1
        sbc TMP+1
        sta FP+1
        iny
        lda (T0),y          ; frame memory, in 2-byte units (255: a 16-bit count follows)
        cmp #255
        beq @big
        asl
        sta TMP
        lda #0
        rol
        sta TMP+1
        lda #2
        sta HLEN
        bne @fm
@big:   iny
        lda (T0),y
        sta TMP
        iny
        lda (T0),y
        sta TMP+1
        asl TMP
        rol TMP+1
        lda #4
        sta HLEN
@fm:    sec
        lda FP
        sbc TMP
        sta FMB
        lda FP+1
        sbc TMP+1
        sta FMB+1
        cmp #>FRAMES_BOTTOM
        bcs :+
        jmp trap_stack
:       lda T1              ; the arguments: cell np-1 is on top
        beq @noargs
        cmp #64
        bcc :+
        jmp trap_frame
:       asl
        tay
        dey
@arg:   lda SHI,x
        sta (FP),y
        dey
        lda SLO,x
        sta (FP),y
        inx
        dey
        bpl @arg
@noargs:
        clc
        lda T0
        adc HLEN
        sta IP
        lda T0+1
        adc #0
        sta IP+1
        jmp next

do_ret: pla
        sta FMB
        pla
        sta FMB+1
        pla
        sta FP
        pla
        sta FP+1
        pla
        sta IP
        pla
        sta IP+1
        rts

; ---- switch tables (asm.enc_switch); A = the table's offset in the instruction ----
do_switch:
        clc
        adc IP
        sta T0
        lda IP+1
        adc #0
        sta T0+1
        lda SLO,x
        sta SWV
        lda SHI,x
        sta SWV+1
        inx
        stx SAVEX2
        ldy #0
        lda (T0),y
        cmp #2
        bne :+
        jmp sw_dense
:       sta SWK
        iny
        lda (T0),y
        sta TMP             ; n
        lda #0
        sta TMP+1
        ; the table's end: T0 + 4 + n * (3 or 4)
        lda TMP
        asl
        sta SWE
        lda #0
        rol
        sta SWE+1           ; 2n
        lda SWK
        bne @w4
        clc                 ; 3n
        lda SWE
        adc TMP
        sta SWE
        lda SWE+1
        adc #0
        sta SWE+1
        jmp @e
@w4:    asl SWE             ; 4n
        rol SWE+1
@e:     clc
        lda SWE
        adc #4
        sta SWE
        lda SWE+1
        adc #0
        sta SWE+1
        clc
        lda SWE
        adc T0
        sta SWE
        lda SWE+1
        adc T0+1
        sta SWE+1
        ldy #2              ; the default
        lda (T0),y
        sta SWD
        iny
        lda (T0),y
        sta SWD+1
        clc
        lda T0
        adc #4
        sta T0
        bcc :+
        inc T0+1
:       ldx TMP
@loop:  txa
        bne :+
        jmp sw_go
:       ldy #0
        lda (T0),y
        cmp SWV
        bne @next
        lda SWK
        bne @wkey
        lda SWV+1
        bne @next
        ldy #1
        bne @hit
@wkey:  iny
        lda (T0),y
        cmp SWV+1
        bne @next
        iny
@hit:   lda (T0),y
        sta SWD
        iny
        lda (T0),y
        sta SWD+1
        jmp sw_go
@next:  lda #3              ; the entry's size: one add, so the carry is not lost
        ldy SWK
        beq :+
        lda #4
:       clc
        adc T0
        sta T0
        bcc :+
        inc T0+1
:       dex
        jmp @loop

sw_dense:
        ; lo (u16) at 1, count at 3, default at 4, then count displacements
        ldy #3
        lda (T0),y
        sta TMP
        asl
        sta SWE
        lda #0
        rol
        sta SWE+1
        clc
        lda SWE
        adc #6
        sta SWE
        lda SWE+1
        adc #0
        sta SWE+1
        clc
        lda SWE
        adc T0
        sta SWE
        lda SWE+1
        adc T0+1
        sta SWE+1
        ldy #4
        lda (T0),y
        sta SWD
        iny
        lda (T0),y
        sta SWD+1
        sec                 ; index = value - lo
        ldy #1
        lda SWV
        sbc (T0),y
        sta SWV
        iny
        lda SWV+1
        sbc (T0),y
        bne sw_go           ; out of range: the default
        lda SWV
        cmp TMP
        bcs sw_go
        asl
        tay
        bcc :+
        inc T0+1
:       clc
        tya
        adc #6
        tay
        bcc :+
        inc T0+1
:       lda (T0),y
        sta SWD
        iny
        bne :+
        inc T0+1
:       lda (T0),y
        sta SWD+1
sw_go:  ldx SAVEX2
        clc
        lda SWE
        adc SWD
        sta IP
        lda SWE+1
        adc SWD+1
        sta IP+1
        jmp next

; ---- 16-bit routines: b at X, a at X+1; the result at X+1, b popped ----
mul16:  lda SLO+1,x
        sta M0
        lda SHI+1,x
        sta M0+1
        lda #0
        sta R0
        sta R0+1
        ldy #16
@l:     asl R0
        rol R0+1
        asl SLO,x
        rol SHI,x
        bcc @n
        clc
        lda R0
        adc M0
        sta R0
        lda R0+1
        adc M0+1
        sta R0+1
@n:     dey
        bne @l
        inx
        lda R0
        sta SLO,x
        lda R0+1
        sta SHI,x
        rts

; DQ = a / b, DR = a % b, unsigned (a at X+1, b at X)
divmodu16:
        lda SLO+1,x
        sta DQ
        lda SHI+1,x
        sta DQ+1
        lda #0
        sta DR
        sta DR+1
        ldy #16
@l:     asl DQ
        rol DQ+1
        rol DR
        rol DR+1
        sec
        lda DR
        sbc SLO,x
        sta T1
        lda DR+1
        sbc SHI,x
        bcc @n
        sta DR+1
        lda T1
        sta DR
        inc DQ
@n:     dey
        bne @l
        rts

divu16: jsr divmodu16
        inx
        lda DQ
        sta SLO,x
        lda DQ+1
        sta SHI,x
        rts

remu16: jsr divmodu16
        inx
        lda DR
        sta SLO,x
        lda DR+1
        sta SHI,x
        rts

; signed: both made positive, SGN bit 7 = the quotient's sign, bit 6 = the remainder's
sabs16: lda #0
        sta SGN
        lda SHI+1,x
        bpl :+
        lda #$c0
        sta SGN
        sec
        lda #0
        sbc SLO+1,x
        sta SLO+1,x
        lda #0
        sbc SHI+1,x
        sta SHI+1,x
:       lda SHI,x
        bpl :+
        lda SGN
        eor #$80
        sta SGN
        sec
        lda #0
        sbc SLO,x
        sta SLO,x
        lda #0
        sbc SHI,x
        sta SHI,x
:       jmp divmodu16

divs16: jsr sabs16
        inx
        lda DQ
        sta SLO,x
        lda DQ+1
        sta SHI,x
        bit SGN
        bpl :+
        jmp neg16x
:       rts

rems16: jsr sabs16
        inx
        lda DR
        sta SLO,x
        lda DR+1
        sta SHI,x
        bit SGN
        bvc :+
        jmp neg16x
:       rts

neg16x: sec
        lda #0
        sbc SLO,x
        sta SLO,x
        lda #0
        sbc SHI,x
        sta SHI,x
        rts

; shifts by the cell at X (the count), the value at X+1
shl16:  lda SLO,x
        inx
        cmp #16
        bcs zero16
        tay
shli16: cpy #0
        beq :++
:       asl SLO,x
        rol SHI,x
        dey
        bne :-
:       rts
zero16: lda #0
        sta SLO,x
        sta SHI,x
        rts
shru16: lda SLO,x
        inx
        cmp #16
        bcs zero16
        tay
shrui16: cpy #0
        beq :++
:       lsr SHI,x
        ror SLO,x
        dey
        bne :-
:       rts
shrs16: lda SLO,x
        inx
        cmp #16
        bcc :+
        lda #15
:       tay
shrsi16: cpy #0
        beq :++
:       lda SHI,x
        cmp #$80
        ror SHI,x
        ror SLO,x
        dey
        bne :-
:       rts

rotl16: lda SLO,x
        and #15
        tay
        inx
        cpy #0
        beq :++
:       lda SHI,x
        asl
        rol SLO,x
        rol SHI,x
        dey
        bne :-
:       rts

; min and max: keep a (X+1) or replace it with b (X)
mins16: lda SLO,x           ; b < a signed: take b
        cmp SLO+1,x
        lda SHI,x
        sbc SHI+1,x
        bvc :+
        eor #$80
:       bmi takeb16
        inx
        rts
maxs16: lda SLO+1,x         ; a < b signed: take b
        cmp SLO,x
        lda SHI+1,x
        sbc SHI,x
        bvc :+
        eor #$80
:       bmi takeb16
        inx
        rts
minu16: lda SLO,x
        cmp SLO+1,x
        lda SHI,x
        sbc SHI+1,x
        bcc takeb16
        inx
        rts
maxu16: lda SLO+1,x
        cmp SLO,x
        lda SHI+1,x
        sbc SHI,x
        bcc takeb16
        inx
        rts
takeb16: lda SLO,x
        sta SLO+1,x
        lda SHI,x
        sta SHI+1,x
        inx
        rts
subsatu16:
        sec
        lda SLO+1,x
        sbc SLO,x
        sta T1
        lda SHI+1,x
        sbc SHI,x
        bcs :+
        inx
        jmp zero16
:       inx
        sta SHI,x
        lda T1
        sta SLO,x
        rts

; ---- 32-bit routines: b's low cell at X+1, high at X; a's at X+3, X+2 ----
mul32:  lda SLO+3,x
        sta M0
        lda SHI+3,x
        sta M0+1
        lda SLO+2,x
        sta M0+2
        lda SHI+2,x
        sta M0+3
        lda #0
        sta R0
        sta R0+1
        sta R0+2
        sta R0+3
        ldy #32
@l:     asl R0
        rol R0+1
        rol R0+2
        rol R0+3
        asl SLO+1,x
        rol SHI+1,x
        rol SLO,x
        rol SHI,x
        bcc @n
        clc
        lda R0
        adc M0
        sta R0
        lda R0+1
        adc M0+1
        sta R0+1
        lda R0+2
        adc M0+2
        sta R0+2
        lda R0+3
        adc M0+3
        sta R0+3
@n:     dey
        bne @l
        inx
        inx
        lda R0
        sta SLO+1,x
        lda R0+1
        sta SHI+1,x
        lda R0+2
        sta SLO,x
        lda R0+3
        sta SHI,x
        rts

divmodu32:
        lda SLO+3,x
        sta DQ
        lda SHI+3,x
        sta DQ+1
        lda SLO+2,x
        sta DQ+2
        lda SHI+2,x
        sta DQ+3
        lda SLO+1,x
        sta DV
        lda SHI+1,x
        sta DV+1
        lda SLO,x
        sta DV+2
        lda SHI,x
        sta DV+3
        lda #0
        sta DR
        sta DR+1
        sta DR+2
        sta DR+3
        ldy #32
@l:     asl DQ
        rol DQ+1
        rol DQ+2
        rol DQ+3
        rol DR
        rol DR+1
        rol DR+2
        rol DR+3
        sec
        lda DR
        sbc DV
        sta M0
        lda DR+1
        sbc DV+1
        sta M0+1
        lda DR+2
        sbc DV+2
        sta M0+2
        lda DR+3
        sbc DV+3
        bcc @n
        sta DR+3
        lda M0+2
        sta DR+2
        lda M0+1
        sta DR+1
        lda M0
        sta DR
        inc DQ
@n:     dey
        bne @l
        inx
        inx
        rts

put32q: lda DQ
        sta SLO+1,x
        lda DQ+1
        sta SHI+1,x
        lda DQ+2
        sta SLO,x
        lda DQ+3
        sta SHI,x
        rts
put32r: lda DR
        sta SLO+1,x
        lda DR+1
        sta SHI+1,x
        lda DR+2
        sta SLO,x
        lda DR+3
        sta SHI,x
        rts

divu32: jsr divmodu32
        jmp put32q
remu32: jsr divmodu32
        jmp put32r

neg32a: sec                 ; negate a (X+3, X+2)
        lda #0
        sbc SLO+3,x
        sta SLO+3,x
        lda #0
        sbc SHI+3,x
        sta SHI+3,x
        lda #0
        sbc SLO+2,x
        sta SLO+2,x
        lda #0
        sbc SHI+2,x
        sta SHI+2,x
        rts
neg32b: sec                 ; negate b (X+1, X)
        lda #0
        sbc SLO+1,x
        sta SLO+1,x
        lda #0
        sbc SHI+1,x
        sta SHI+1,x
        lda #0
        sbc SLO,x
        sta SLO,x
        lda #0
        sbc SHI,x
        sta SHI,x
        rts
neg32r: sec                 ; negate the result (X+1, X)
        jmp neg32b

sabs32: lda #0
        sta SGN
        lda SHI+2,x
        bpl :+
        lda #$c0
        sta SGN
        jsr neg32a
:       lda SHI,x
        bpl :+
        lda SGN
        eor #$80
        sta SGN
        jsr neg32b
:       jmp divmodu32

divs32: jsr sabs32
        jsr put32q
        bit SGN
        bpl :+
        jmp neg32b
:       rts
rems32: jsr sabs32
        jsr put32r
        bit SGN
        bvc :+
        jmp neg32b
:       rts

; not needed by the bench yet
shl32:
shru32:
shrs32:
mins32:
maxs32:
minu32:
maxu32: jmp trap_op

; ---- native adapters: arguments on the stack as for a bytecode callee, the result left in
;      their place; RTS resumes the calling form ----
nat_strcpy:                 ; strcpy(dst, src): dst at X+1, src at X
        lda SLO,x
        sta T0
        lda SHI,x
        sta T0+1
        lda SLO+1,x
        sta T1
        lda SHI+1,x
        sta T1+1
        ldy #0
:       lda (T0),y
        sta (T1),y
        beq :+
        iny
        bne :-
        inc T0+1
        inc T1+1
        jmp :-
:       inx
        rts

nat_strchr:                 ; strchr(s, c): s at X+1, c at X
        lda SLO+1,x
        sta T0
        lda SHI+1,x
        sta T0+1
        ldy #0
@l:     lda (T0),y
        cmp SLO,x
        beq @f
        cmp #0
        beq @nf
        iny
        bne @l
        inc T0+1
        jmp @l
@f:     tya
        clc
        adc T0
        sta SLO+1,x
        lda T0+1
        adc #0
        sta SHI+1,x
        inx
        rts
@nf:    lda #0
        sta SLO+1,x
        sta SHI+1,x
        inx
        rts

nat_panic:
        jmp trap_op
