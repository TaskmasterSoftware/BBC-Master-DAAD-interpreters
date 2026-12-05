.setcpu "6502"

OSWRCH      = $FFEE
OSRDCH      = $FFE0
OSBYTE      = $FFF4
PAGE_HI     = $0018
PAGE_LO     = $0019
LOAD_BASE   = $0E00
FONT_BASE   = $7800
HIMEM_FLOOR = $8000

.macro PRINT_STRING text
    .local print_loop, print_done
    ldx #$00
print_loop:
    lda text,x
    beq print_done
    sta temp_char
    stx temp_x
    lda temp_char
    jsr OSWRCH
    ldx temp_x
    inx
    bne print_loop
print_done:
.endmacro

.segment "CODE"
.export _start

_start:
    cld

    ; Enter shadow MODE 4 (Master mode 132) through the MOS VDU handler.
    lda #22
    jsr OSWRCH
    lda #132
    jsr OSWRCH

    lda PAGE_LO
    sta page_lo
    lda PAGE_HI
    sta page_hi

    ; OSBYTE &84 returns current HIMEM in X (low) and Y (high).
    lda #$84
    ldx #$00
    ldy #$00
    jsr OSBYTE
    stx himem_lo
    sty himem_hi

    PRINT_STRING title
    PRINT_STRING mode_line
    PRINT_STRING page_label
    lda page_lo
    sta value_lo
    lda page_hi
    sta value_hi
    jsr print_hex16
    jsr print_newline

    PRINT_STRING himem_label
    lda himem_lo
    sta value_lo
    lda himem_hi
    sta value_hi
    jsr print_hex16
    jsr print_newline

    PRINT_STRING font_label
    jsr print_newline

    lda page_lo
    cmp #<LOAD_BASE
    beq page_low_ok
    jmp bad_page
page_low_ok:
    lda page_hi
    cmp #>LOAD_BASE
    beq page_ok
    jmp bad_page

page_ok:
    lda himem_hi
    cmp #>HIMEM_FLOOR
    bcs himem_ok
    jmp bad_himem

himem_ok:
    ; Resident span is PAGE through the byte below the reserved font slot.
    sec
    lda #<FONT_BASE
    sbc page_lo
    sta span_lo
    lda #>FONT_BASE
    sbc page_hi
    sta span_hi

    PRINT_STRING span_label
    lda span_lo
    sta value_lo
    lda span_hi
    sta value_hi
    jsr print_hex16
    jsr print_newline

    PRINT_STRING image_label
    lda #<image_size
    sta value_lo
    lda #>image_size
    sta value_hi
    jsr print_hex16
    jsr print_newline

    ; Remaining bytes are only an address-space estimate; later runtime
    ; workspace, state, and stack requirements have not yet been subtracted.
    sec
    lda span_lo
    sbc #<image_size
    sta value_lo
    lda span_hi
    sbc #>image_size
    sta value_hi
    PRINT_STRING free_label
    jsr print_hex16
    jsr print_newline

    PRINT_STRING workspace_note
    PRINT_STRING return_note
    jsr wait_for_key
    rts

bad_page:
    PRINT_STRING bad_page_message
    PRINT_STRING page_label
    lda page_lo
    sta value_lo
    lda page_hi
    sta value_hi
    jsr print_hex16
    jsr print_newline
    PRINT_STRING return_note
    jsr wait_for_key
    rts

bad_himem:
    PRINT_STRING bad_himem_message
    PRINT_STRING himem_label
    lda himem_lo
    sta value_lo
    lda himem_hi
    sta value_hi
    jsr print_hex16
    jsr print_newline
    PRINT_STRING return_note
    jsr wait_for_key
    rts

wait_for_key:
    jsr OSRDCH
    rts

print_newline:
    lda #13
    jsr OSWRCH
    lda #10
    jsr OSWRCH
    rts

print_hex16:
    lda #'&'
    jsr OSWRCH
    lda value_hi
    lsr a
    lsr a
    lsr a
    lsr a
    jsr print_hex_digit
    lda value_hi
    and #$0F
    jsr print_hex_digit
    lda value_lo
    lsr a
    lsr a
    lsr a
    lsr a
    jsr print_hex_digit
    lda value_lo
    and #$0F
    jsr print_hex_digit
    rts

print_hex_digit:
    cmp #10
    bcc hex_decimal
    clc
    adc #('A' - 10)
    bne hex_output
hex_decimal:
    clc
    adc #'0'
hex_output:
    jsr OSWRCH
    rts

title:
    .byte "BBC MASTER 128",13,10,"DAAD MACHINE-CODE BOOT V3",13,10,0
mode_line:
    .byte "MODE 132 shadow screen",13,10,0
page_label:
    .byte "PAGE: ",0
himem_label:
    .byte "HIMEM: ",0
font_label:
    .byte "Font slot: &7800-&7FFF",0
span_label:
    .byte "Resident span: ",0
image_label:
    .byte "Bootstrap image: ",0
free_label:
    .byte "Remaining pre-workspace: ",0
workspace_note:
    .byte "Workspace still to be budgeted",13,10,0
return_note:
    .byte "Press a key to return to BASIC.",13,10,0
bad_page_message:
    .byte "Expected PAGE=&0E00; stop.",13,10,0
bad_himem_message:
    .byte "HIMEM below font reservation.",13,10,0

page_lo:
    .byte $00
page_hi:
    .byte $00
himem_lo:
    .byte $00
himem_hi:
    .byte $00
span_lo:
    .byte $00
span_hi:
    .byte $00
value_lo:
    .byte $00
value_hi:
    .byte $00
temp_char:
    .byte $00
temp_x:
    .byte $00

image_end:
image_size = image_end - _start
