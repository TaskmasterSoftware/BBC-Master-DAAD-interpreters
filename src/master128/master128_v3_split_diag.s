.setcpu "6502"

OSWRCH = $FFEE
OSRDCH = $FFE0
IRQ1V  = $0204
IFR    = $FE4D
IER    = $FE4E
VIA_ORA = $FE41
VIA_T1CL = $FE44
VIA_T1CH = $FE45
VIA_ACR = $FE4B
ACCCON = $FE34
ULA_CONTROL = $FE20
ULA_PALETTE = $FE21

SCREEN_TOP = $3000 ; Screen address window; MODE 129 selects its shadow bank.

.macro PRINT_STRING label
    .local loop, done
    ldx #0
loop:
    lda label,x
    beq done
    jsr OSWRCH
    inx
    bne loop
done:
.endmacro

.macro SET_MODE1_PEN logical, physical
    lda #19
    jsr OSWRCH
    lda #logical
    jsr OSWRCH
    lda #physical
    jsr OSWRCH
    lda #0
    jsr OSWRCH
    jsr OSWRCH
    jsr OSWRCH
.endmacro

.segment "CODE"
.export _start, wait_loop, wait_done, split_irq

_start:
    cld
    lda #22
    jsr OSWRCH
    lda #129
    jsr OSWRCH

    ; Text uses the selected MODE 1 palette: black, white, yellow, blue.
    SET_MODE1_PEN 0, 0
    SET_MODE1_PEN 1, 7
    SET_MODE1_PEN 2, 3
    SET_MODE1_PEN 3, 4

    jsr draw_mode2_band
    lda #0
    sta wait_done
    lda #250                ; Five seconds at 50 Hz, independent of keyboard IRQs.
    sta frames_left
    jsr install_split_irq

    ; VDU 28 order is left,bottom,right,top. On the top-origin grid,
    ; bottom=31 and top=12 confine MODE 1 text to rows 12..31.
    lda #28
    jsr OSWRCH
    lda #0
    jsr OSWRCH
    lda #31
    jsr OSWRCH
    lda #39
    jsr OSWRCH
    lda #12
    jsr OSWRCH

    PRINT_STRING title
    PRINT_STRING instructions
    ldx #0
    stx line_number
scroll_lines_loop:
    PRINT_STRING line_prefix
    lda line_number
    clc
    adc #1
    jsr print_two_digits
    lda #13
    jsr OSWRCH
    lda #10
    jsr OSWRCH
    inc line_number
    lda line_number
    cmp #30
    bne scroll_lines_loop
    PRINT_STRING finished
wait_loop:
    lda wait_done
    beq wait_loop

    jsr restore_split_irq
    lda #22
    jsr OSWRCH
    lda #129
    jsr OSWRCH
    PRINT_STRING returned
    rts

; Fill the 12 topmost 8-pixel character rows of the shadow screen. The
; screen address window is &3000..&7FFF; these rows occupy &3000..&4DFF.
; MODE 129 selects shadow RAM behind that address window.
; Both MODE 1 and MODE 2 use 80 screen bytes per raster line.
; In MODE 2, &FF is logical colour 15 and &00 is colour 0.
draw_mode2_band:
    ; Direct stores run below &C000, so temporarily force shadow RAM into the
    ; &3000..&7FFF CPU window instead of writing the hidden main-RAM bank.
    lda ACCCON
    sta old_acccon
    ora #$04                ; ACCCON X: select shadow RAM for CPU accesses.
    sta ACCCON
    lda #<SCREEN_TOP
    sta screen_store + 1
    lda #>SCREEN_TOP
    sta screen_store + 2
    ldy #0
@next_row:
    lda band_rows,y
    sta fill_value
    jsr fill_640_bytes
    iny
    cpy #12
    bne @next_row
    ; Two black raster lines at the bottom of the 96px picture provide a
    ; safe switching interval despite MOS scrolling's interrupt latency.
    ; BBC bitmap layout interleaves eight rasters per character column.
    ldx #0
@separator:
    lda #0
    sta SCREEN_TOP + 11 * 640 + 6,x
    sta SCREEN_TOP + 11 * 640 + 7,x
    sta SCREEN_TOP + 11 * 640 + 256 + 6,x
    sta SCREEN_TOP + 11 * 640 + 256 + 7,x
    cpx #128
    bcs @separator_next
    sta SCREEN_TOP + 11 * 640 + 512 + 6,x
    sta SCREEN_TOP + 11 * 640 + 512 + 7,x
@separator_next:
    txa
    clc
    adc #8
    tax
    bne @separator
    lda old_acccon
    sta ACCCON
    rts

fill_640_bytes:
    lda #$80                ; 640 bytes = &0280.
    sta bytes_left_lo
    lda #$02
    sta bytes_left_hi
    ldx #0
write_bytes_loop:
    lda fill_value
screen_store:
    sta SCREEN_TOP,x
    inx
    bne @decrement
    inc screen_store + 2   ; Advance the self-modified base every 256 bytes.
@decrement:
    sec
    lda bytes_left_lo
    sbc #1
    sta bytes_left_lo
    lda bytes_left_hi
    sbc #0
    sta bytes_left_hi
    ora bytes_left_lo
    bne write_bytes_loop
    clc
    lda screen_store + 1
    adc #$80
    sta screen_store + 1
    bcc @done
    inc screen_store + 2
@done:
    rts

install_split_irq:
    sei
    lda IRQ1V
    sta old_irq1v
    lda IRQ1V + 1
    sta old_irq1v + 1
    lda IER
    and #$7F
    sta old_ier
    lda VIA_ACR
    sta old_acr
    and #$BF                ; One-shot T1: only one boundary IRQ per frame.
    sta VIA_ACR
    lda VIA_ORA             ; Clear a pending vertical-sync CA1 flag.
    lda VIA_T1CL            ; Clear a pending T1 flag before taking ownership.
    lda #<split_irq
    sta IRQ1V
    lda #>split_irq
    sta IRQ1V + 1
    lda old_ier
    ora #$42                ; Enable System VIA CA1 (VSync) and T1.
    ora #$80
    sta IER
    cli
    rts

restore_split_irq:
    sei
    lda VIA_ORA
    lda VIA_T1CL
    lda old_acr
    sta VIA_ACR
    lda #$40
    sta IER                 ; Disable our T1 source.
    lda #$02
    sta IER                 ; Disable our CA1 source.
    lda old_ier
    eor #$7F
    sta IER                 ; Clear sources that were not enabled before.
    lda old_ier
    ora #$80
    sta IER                 ; Restore the prior System VIA enables.
    lda old_irq1v
    sta IRQ1V
    lda old_irq1v + 1
    sta IRQ1V + 1
    cli
    rts

; The MOS enters IRQ1V with the interrupted A saved at &FC. Handled VIA
; events return directly; all other events chain to the original handler.
split_irq:
    stx saved_x
    sty saved_y
    lda IFR
    and #$02
    bne @vsync
    lda IFR
    and #$40
    bne @timer
    lda $FC
    ldx saved_x
    ldy saved_y
    jmp (old_irq1v)

@vsync:
    lda VIA_ORA             ; Acknowledge CA1.
    lda #$14                ; MODE 2, no cursor.
    sta ULA_CONTROL
    lda #$07                ; MODE 2 pen 0 -> black (physical 0 XOR 7).
    sta ULA_PALETTE
    lda #$F6                ; MODE 2 pen 15 -> red.
    sta ULA_PALETTE
    lda #<SPLIT_DELAY
    sta VIA_T1CL
    lda #>SPLIT_DELAY
    sta VIA_T1CH            ; Start the initial split-position countdown.
    lda frames_left
    beq @handled
    dec frames_left
    bne @handled
    lda #1
    sta wait_done
    jmp @handled

@timer:
    lda VIA_T1CL            ; Acknowledge T1.
    lda #$F3                ; Restore pen 15's MODE 1 alias to blue (physical 4).
    sta ULA_PALETTE
    lda #$18                ; MODE 1, no cursor, below the picture band.
    sta ULA_CONTROL
@handled:
    lda $FC
    ldx saved_x
    ldy saved_y
    rti

print_two_digits:
    ldx #0
@tens:
    cmp #10
    bcc @ones
    sec
    sbc #10
    inx
    bne @tens
@ones:
    sta digit_ones
    txa
    clc
    adc #'0'
    jsr OSWRCH
    lda digit_ones
    clc
    adc #'0'
    jmp OSWRCH

title:
    .byte "MODE 2 ABOVE MODE 1: MASTER DIAGNOSTIC",13,10,0
instructions:
    .byte "Red 12-row band; blue text below.",13,10
    .byte "This window scrolls only below the 96px boundary.",13,10
    .byte "Check for colour bleed, jitter, or a shifted boundary.",13,10,0
line_prefix:
    .byte "SCROLL LINE ",0
finished:
    .byte "SCROLL DONE. Auto returns to BASIC in about 5 seconds.",13,10,0
returned:
    .byte "Split IRQ removed; returned to BASIC.",13,10,0

; Logical colour 15 bands alternate with black so row placement and clipping
; are visible. The final band ends exactly at the proposed 96px split.
band_rows:
    .byte $FF,$FF,$00,$FF,$00,$00,$FF,$FF,$00,$FF,$00,$FF

; BeebEm's rendered text starts at PixmapLine 128 (character row 12).
; The original 8448 estimate switched at PixmapLine 136, after the first
; text row. Subtract one 8-raster character row: 8 * 64 = 512 VIA ticks.
; Allow a further scanline (64 ticks) for interrupt latency while scrolling;
; the two black separator rasters keep that earlier switch invisible.
; This is an emulator-tested setting, not a calibrated Master value.
SPLIT_DELAY = 7872

line_number: .byte 0
digit_ones:  .byte 0
fill_value:  .byte 0
bytes_left_lo: .byte 0
bytes_left_hi: .byte 0
frames_left: .byte 0
wait_done:  .byte 0
saved_x:    .byte 0
saved_y:    .byte 0
old_irq1v:  .word 0
old_ier:    .byte 0
old_acr:    .byte 0
old_acccon: .byte 0
