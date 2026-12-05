; Emulator-only caller of the assembled production IRQ, not a game build.
; Loaded at &0A00 after MOS boot; the unchanged runtime is loaded at &0E00.
.setcpu "6502"
.include "production_split_symbols.inc"
OSWRCH = $FFEE
ACCCON = $FE34

.macro OUT value
    lda #value
    jsr OSWRCH
.endmacro

.segment "CODE"
.export _start, scroll_loop, idle_loop, cleanup
_start:
    cld
    OUT 22
    OUT 129
    ; MOS's palette state and the runtime's lower-region state agree.
    ldx #0
@palette:
    lda lower,x
    sta graphics_palette,x
    inx
    cpx #4
    bne @palette
    OUT 19
    OUT 3
    OUT 4
    OUT 0
    OUT 0
    OUT 0
    ldx #0
@upper:
    lda #1
    sta raster_split_palette,x
    inx
    cpx #16
    bne @upper
    lda #0
    sta raster_split_palette
    jsr draw_band
    jsr raster_install_split_irq
    lda #1
    sta raster_split_active
    OUT 28
    OUT 0
    OUT 31
    OUT 39
    OUT 13
    OUT 17
    OUT 3
    lda #30
    sta lines_left
scroll_loop:
    ldx #0
@text:
    lda text,x
    beq @newline
    jsr OSWRCH
    inx
    bne @text
@newline:
    OUT 13
    OUT 10
    dec lines_left
    bne scroll_loop
    ; Five seconds independent of the MOS clock (the game-path test uses PAUSE).
    lda #32
    sta delay_hi
    lda #0
    sta delay_lo
idle_loop:
    ldx #0
@delay:
    dex
    bne @delay
    dec delay_lo
    bne idle_loop
    dec delay_hi
    bne idle_loop
cleanup:
    jsr raster_restore_split_irq
    OUT 22
    OUT 129
    rts

draw_band:
    lda ACCCON
    pha
    ora #4
    sta ACCCON
    lda #<$3000
    sta store + 1
    lda #>$3000
    sta store + 2
fill_row:
    ldx #0
fill_byte:
    lda #$FF
store:
    sta $3000,x
    inx
    bne fill_byte
    inc store + 2
    lda store + 2
    cmp #$4E
    bne @row_continue
    ; Stop after &4DFF: exactly twelve 640-byte character rows.
    jmp @separator
@row_continue:
    jmp fill_row
@separator:
    ldx #0
@black:
    lda #0
    sta $4E00,x
    sta $4F00,x
    cpx #128
    bcs @next
    sta $5000,x
@next:
    inx
    bne @black
    pla
    sta ACCCON
    rts

lower: .byte 0,7,3,4
text: .byte "PRODUCTION SPLIT: BLUE SCROLLING TEXT",0
lines_left: .byte 0
delay_lo: .byte 0
delay_hi: .byte 0
