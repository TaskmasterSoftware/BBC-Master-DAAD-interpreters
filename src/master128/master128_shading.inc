; Native four-colour fill kernel; screen access uses the selected platform
; profile's display memory.
shade_pointer = graphics_fill_record
shade_masks = graphics_fill_min
shade_patterns = graphics_fill_max
shade_edge = graphics_fill_index
shade_last_edge = graphics_fill_index+1
shade_remaining = graphics_fill_left
shade_phase = graphics_fill_left+1
shade_shift = graphics_fill_right
shade_paper = graphics_fill_right+1
shade_seen = graphics_fill_candidate_x_lo

shade_address:
    lda graphics_y
    eor #255
    tax
    and #7
    sta shade_pointer
    txa
    lsr a
    lsr a
    lsr a
    lsr a
    sta shade_pointer+1
    lda #0
    ror a ; The fourth shift retained the row's low-byte &80 bit.
    ora shade_pointer
    sta shade_pointer
    txa
    and #$f8
    lsr a
    lsr a
    clc
    adc shade_pointer+1
    sta shade_pointer+1
    lda graphics_pixel_x_lo
    and #$fc
    asl a
    tax
    lda graphics_pixel_x_hi
    rol a
    tay
    clc
    txa
    adc shade_pointer
    sta shade_pointer
    tya
    adc shade_pointer+1
    sta shade_pointer+1
    ; MOS's byte-address screen origin includes hardware scrolling.
    clc
    lda shade_pointer
    adc $0350
    sta shade_pointer
    lda shade_pointer+1
    adc $0351
    bpl :+
    adc #$b0 ; Sum is at most &CF, so C=0; wrap the 20K screen.
:
    sta shade_pointer+1
    rts

read_graphics_pixel:
    jsr shade_address
.if DAAD_BPLUS128
    ldy #0
    lda (shade_pointer),y
    tax
.else
    php
    sei
    lda ACCCON
    pha
    ora #4
    sta ACCCON
    ldy #0
    lda (shade_pointer),y
    tax
    pla
    sta ACCCON
    txa
    plp
.endif
    sta graphics_plot_y_lo
    lda graphics_pixel_x_lo
    and #3
    tax
    lda graphics_plot_y_lo
    cpx #0
    beq @aligned
@shift:
    asl a
    dex
    bne @shift
@aligned:
    tax
    and #8
    cmp #1
    lda #0
    rol a
    cpx #$80
    bcc :+
    ora #2
:
    rts

shade_paint_span:
    lda graphics_fill_candidate_y
    sta graphics_y
    lda graphics_fill_left
    sta graphics_pixel_x_lo
    lda graphics_fill_left+1
    sta graphics_pixel_x_hi
    jsr shade_address
    lda graphics_fill_right
    and #3
    tax
    lda shade_right_masks,x
    sta shade_last_edge
    lda graphics_fill_right+1
    lsr a
    lda graphics_fill_right
    ror a
    lsr a
    sta shade_remaining
    lda graphics_pixel_x_hi
    lsr a
    lda graphics_pixel_x_lo
    ror a
    lsr a
    tax
    and #1
    sta shade_phase
    txa
    sta shade_shift
    sec
    lda shade_remaining
    sbc shade_shift
    clc
    adc #1
    sta shade_remaining
    lda graphics_pixel_x_lo
    and #3
    tax
    lda shade_left_masks,x
    sta shade_edge
    lda graphics_y
    eor #255
    and #7
    tax
    lda graphics_glyph_rows,x
    sta shade_shift
    lda graphics_fill_flags
    and #1
    beq :+
    lda shade_shift
    eor #255
    sta shade_shift
:
    ldx #0
@half:
    lda #0
    sta shade_masks,x
    ldy #4
@bit:
    asl shade_shift
    rol shade_masks,x
    dey
    bne @bit
    lda shade_masks,x
    asl a
    asl a
    asl a
    asl a
    ora shade_masks,x
    sta shade_masks,x
    lda graphics_current_paper
    tay
    lda shade_colours,y
    sta shade_paper
    lda graphics_current_ink
    tay
    lda shade_colours,y
    eor shade_paper
    and shade_masks,x
    eor shade_paper
    sta shade_patterns,x
    inx
    cpx #2
    bne @half
    lda #0
    sta shade_seen
    ldx shade_phase
    lda shade_pointer
    and #$f8
    tay
    lda shade_pointer
    and #7
    sta shade_pointer
.if DAAD_BPLUS128 = 0
    php
    sei
    lda ACCCON
    pha
    ora #4
    sta ACCCON
.endif
@byte:
    dec shade_remaining
    bne :+
    lda shade_edge
    and shade_last_edge
    sta shade_edge
:
    lda (shade_pointer),y
    sta shade_phase
    lda graphics_fill_flags
    and #2
    bne @over
    lda shade_patterns,x
    eor shade_phase
    and shade_edge
    eor shade_phase
    jmp @store
@over:
    lda shade_masks,x
    and #$0f
    and shade_edge
    beq :+
    sta shade_seen
:
    eor shade_phase
@store:
    sta (shade_pointer),y
    lda shade_remaining
    beq @unmap
    txa
    eor #1
    tax
    tya
    clc
    adc #8
    tay
    bcc :+
    inc shade_pointer+1
    bpl :+
    lda #$30
    sta shade_pointer+1
:
    lda #255
    sta shade_edge
    jmp @byte
@unmap:
.if DAAD_BPLUS128 = 0
    pla
    sta ACCCON
    plp
.endif
    ; Leave MOS GCOL exactly as the last actually painted pixel would.
    lda graphics_fill_flags
    and #2
    beq @normal_colour
    lda shade_seen
    beq @done
    lda #2
    bne @colour
@normal_colour:
    ; Isolate the last covered pixel in the effective (already inverted)
    ; mask. X still selects the last four-pixel half of the pattern.
    lda shade_last_edge
    asl a
    eor #255
    and shade_last_edge
    and shade_masks,x
    cmp #1
    lda #0
    sbc #0
    and #1
@colour:
    sta graphics_draw_flags
    jsr set_graphics_draw_colour
@done:
    clc
    rts

shade_colours: .byte $00,$0f,$f0,$ff
shade_left_masks: .byte $ff,$77,$33,$11
shade_right_masks: .byte $88,$cc,$ee,$ff
.if DAAD_BPLUS128 = 0
.assert * < $3000, lderror, "shade kernel must execute below shadow RAM"
.endif
