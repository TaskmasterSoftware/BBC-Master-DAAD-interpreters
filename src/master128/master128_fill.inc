; Four-connected scanline fill. Solid spans are painted on discovery and
; recycled as a pending stack. SHADE retains a bounded span history because
; its paper/ink may equal the source colour. No second framebuffer is used.
; Record: left low/high, right low/high (inclusive), pixel row.

run_graphics_fill:
    lda graphics_y
    sta graphics_fill_base_y
    lda graphics_draw_flags
    sta graphics_fill_flags
    clc
    lda graphics_x
    adc graphics_delta_x
    sta graphics_fill_candidate_x_lo
    lda graphics_x_hi
    adc graphics_delta_x_hi
    sta graphics_fill_candidate_x_hi
    clc
    lda graphics_fill_base_y
    adc graphics_delta_y
    sta graphics_fill_candidate_y
    lda #0
    adc graphics_delta_y_hi
    jne @done
    jsr graphics_fill_candidate_visible
    jcc @done
    jsr graphics_fill_read_candidate
    sta graphics_fill_target
    lda graphics_fill_flags
    and #2
    bne @prepare
    lda graphics_current_ink
    cmp graphics_fill_target
    bne @prepare
    cmp graphics_current_paper
    jeq @done                       ; both pattern colours already match
@prepare:
    jsr prepare_graphics_shade
    jcs @bad
    lda #0
    sta graphics_fill_count
    sta graphics_fill_count + 1
    sta graphics_fill_head
    sta graphics_fill_head + 1
    lda graphics_fill_shaded
    bne @seed
    lda graphics_fill_flags
    and #2
    beq @overwrite
    lda graphics_fill_flags
    and #1
    jne @done                       ; inverse+OVER writes no set bits
    lda graphics_fill_target
    eor #1
    jmp @colour
@overwrite:
    lda graphics_fill_flags
    and #1
    beq @ink
    lda graphics_current_paper
    jmp @colour
@ink:
    lda graphics_current_ink
@colour:
    sta graphics_fill_colour
    cmp graphics_fill_target
    jeq @done
    jmp @seed
@seed:
    jsr discover_graphics_fill_span
    jcs @bad
@next:
    lda graphics_fill_shaded
    bne @history
    lda graphics_fill_count
    ora graphics_fill_count + 1
    jeq @done
    lda graphics_fill_count
    bne :+
    dec graphics_fill_count + 1
:
    dec graphics_fill_count
    lda graphics_fill_count
    ldx graphics_fill_count + 1
    jmp @record
@history:
    lda graphics_fill_head + 1
    cmp graphics_fill_count + 1
    bne @take_head
    lda graphics_fill_head
    cmp graphics_fill_count
    jeq @done
@take_head:
    lda graphics_fill_head
    ldx graphics_fill_head + 1
    inc graphics_fill_head
    bne @record
    inc graphics_fill_head + 1
@record:
    jsr graphics_fill_span_address
    ldy #0
    jsr graphics_fill_span_load
    sta graphics_fill_scan_left
    iny
    jsr graphics_fill_span_load
    sta graphics_fill_scan_left + 1
    iny
    jsr graphics_fill_span_load
    sta graphics_fill_scan_right
    iny
    jsr graphics_fill_span_load
    sta graphics_fill_scan_right + 1
    iny
    jsr graphics_fill_span_load
    sta graphics_fill_parent_y
    lda #0
    sta graphics_fill_direction
@neighbour:
    lda graphics_fill_parent_y
    ldx graphics_fill_direction
    bne @up
    cmp #0
    beq @other
    sec
    sbc #1
    jmp @row
@up:
    cmp #255
    beq @other
    clc
    adc #1
@row:
    sta graphics_fill_candidate_y
    lda graphics_fill_scan_left
    sta graphics_fill_scan_x
    lda graphics_fill_scan_left + 1
    sta graphics_fill_scan_x + 1
@scan:
    lda graphics_fill_scan_x
    sta graphics_fill_candidate_x_lo
    lda graphics_fill_scan_x + 1
    sta graphics_fill_candidate_x_hi
    jsr discover_graphics_fill_span
    bcs @bad
    lda graphics_fill_skip
    sta graphics_fill_scan_x
    lda graphics_fill_skip + 1
    sta graphics_fill_scan_x + 1
    cmp graphics_fill_scan_right + 1
    bcc @scan
    bne @other
    lda graphics_fill_scan_x
    cmp graphics_fill_scan_right
    bcc @scan
    beq @scan
@other:
    inc graphics_fill_direction
    lda graphics_fill_direction
    cmp #2
    bcc @neighbour
    jmp @next
@done:
    lda graphics_fill_base_y
    sta graphics_y
    lda graphics_fill_flags
    sta graphics_draw_flags
    clc
    rts
@bad:
    lda graphics_fill_base_y
    sta graphics_y
    sec
    rts

graphics_fill_read_candidate:
    lda graphics_fill_candidate_x_lo
    sta graphics_pixel_x_lo
    lda graphics_fill_candidate_x_hi
    sta graphics_pixel_x_hi
    lda graphics_fill_candidate_y
    sta graphics_y
    jmp read_graphics_pixel

; A/X = 16-bit record index. Patch bounded RAM-resident access instructions.
graphics_fill_span_address:
    sta graphics_fill_record
    stx graphics_fill_record + 1
    stx graphics_fill_span_load + 2
    asl a
    rol graphics_fill_span_load + 2
    asl a
    rol graphics_fill_span_load + 2
    clc
    adc graphics_fill_record
    sta graphics_fill_span_load + 1
    lda graphics_fill_span_load + 2
    adc graphics_fill_record + 1
    sta graphics_fill_span_load + 2
    clc
    lda graphics_fill_span_load + 1
    adc #<graphics_fill_spans
    sta graphics_fill_span_load + 1
    sta graphics_fill_span_store + 1
    lda graphics_fill_span_load + 2
    adc #>graphics_fill_spans
    sta graphics_fill_span_load + 2
    sta graphics_fill_span_store + 2
    rts
graphics_fill_span_load:
    lda $FFFF, y
    rts
graphics_fill_span_store:
    sta $FFFF, y
    rts

discover_graphics_fill_span:
    clc
    lda graphics_fill_candidate_x_lo
    adc #1
    sta graphics_fill_skip
    lda graphics_fill_candidate_x_hi
    adc #0
    sta graphics_fill_skip + 1
    jsr graphics_fill_candidate_visible
    jcc @done
    lda graphics_clip_left_lo
    sta graphics_fill_min
    lda graphics_clip_left_hi
    sta graphics_fill_min + 1
    sec
    lda graphics_clip_right_lo
    sbc #1
    sta graphics_fill_max
    lda graphics_clip_right_hi
    sbc #0
    sta graphics_fill_max + 1
    lda graphics_fill_shaded
    jeq @read
    ; Find the free interval between previously visited spans on this row.
    ; This stops unchanged pattern pixels from reconnecting into old work.
    lda #0
    sta graphics_fill_index
    sta graphics_fill_index + 1
@seen:
    lda graphics_fill_index + 1
    cmp graphics_fill_count + 1
    bne @check
    lda graphics_fill_index
    cmp graphics_fill_count
    jeq @read
@check:
    lda graphics_fill_index
    ldx graphics_fill_index + 1
    jsr graphics_fill_span_address
    ldy #4
    jsr graphics_fill_span_load
    cmp graphics_fill_candidate_y
    jne @advance
    ldy #0
    jsr graphics_fill_span_load
    sta graphics_fill_left
    iny
    jsr graphics_fill_span_load
    sta graphics_fill_left + 1
    iny
    jsr graphics_fill_span_load
    sta graphics_fill_right
    iny
    jsr graphics_fill_span_load
    sta graphics_fill_right + 1
    lda graphics_fill_candidate_x_hi
    cmp graphics_fill_left + 1
    bcc @before
    bne @check_right
    lda graphics_fill_candidate_x_lo
    cmp graphics_fill_left
    bcc @before
@check_right:
    lda graphics_fill_candidate_x_hi
    cmp graphics_fill_right + 1
    bcc @visited
    bne @after
    lda graphics_fill_candidate_x_lo
    cmp graphics_fill_right
    bcc @visited
    beq @visited
@after:
    lda graphics_fill_right + 1
    cmp graphics_fill_min + 1
    bcc @advance
    bne @new_min
    lda graphics_fill_right
    cmp graphics_fill_min
    bcc @advance
@new_min:
    clc
    lda graphics_fill_right
    adc #1
    sta graphics_fill_min
    lda graphics_fill_right + 1
    adc #0
    sta graphics_fill_min + 1
    jmp @advance
@before:
    lda graphics_fill_left + 1
    cmp graphics_fill_max + 1
    bcc @new_max
    bne @advance
    lda graphics_fill_left
    cmp graphics_fill_max
    bcs @advance
@new_max:
    sec
    lda graphics_fill_left
    sbc #1
    sta graphics_fill_max
    lda graphics_fill_left + 1
    sbc #0
    sta graphics_fill_max + 1
@advance:
    inc graphics_fill_index
    jne @seen
    inc graphics_fill_index + 1
    jmp @seen
@visited:
    jsr graphics_fill_skip_right
    clc
    rts
@read:
    jsr graphics_fill_read_candidate
    cmp graphics_fill_target
    jne @done
    lda graphics_fill_candidate_x_lo
    sta graphics_fill_left
    sta graphics_fill_right
    lda graphics_fill_candidate_x_hi
    sta graphics_fill_left + 1
    sta graphics_fill_right + 1
@left:
    lda graphics_fill_left + 1
    cmp graphics_fill_min + 1
    bne @left_pixel
    lda graphics_fill_left
    cmp graphics_fill_min
    beq @right
@left_pixel:
    sec
    lda graphics_fill_left
    sbc #1
    sta graphics_pixel_x_lo
    lda graphics_fill_left + 1
    sbc #0
    sta graphics_pixel_x_hi
    jsr read_graphics_pixel
    cmp graphics_fill_target
    bne @right
    lda graphics_pixel_x_lo
    sta graphics_fill_left
    lda graphics_pixel_x_hi
    sta graphics_fill_left + 1
    jmp @left
@right:
    lda graphics_fill_right + 1
    cmp graphics_fill_max + 1
    bne @right_pixel
    lda graphics_fill_right
    cmp graphics_fill_max
    beq @append
@right_pixel:
    clc
    lda graphics_fill_right
    adc #1
    sta graphics_pixel_x_lo
    lda graphics_fill_right + 1
    adc #0
    sta graphics_pixel_x_hi
    jsr read_graphics_pixel
    cmp graphics_fill_target
    bne @append
    lda graphics_pixel_x_lo
    sta graphics_fill_right
    lda graphics_pixel_x_hi
    sta graphics_fill_right + 1
    jmp @right
@append:
    lda graphics_fill_count + 1
    cmp #>GRAPHICS_FILL_CAPACITY
    jcs @bad
    lda graphics_fill_count
    ldx graphics_fill_count + 1
    jsr graphics_fill_span_address
    ldy #0
    lda graphics_fill_left
    jsr graphics_fill_span_store
    iny
    lda graphics_fill_left + 1
    jsr graphics_fill_span_store
    iny
    lda graphics_fill_right
    jsr graphics_fill_span_store
    iny
    lda graphics_fill_right + 1
    jsr graphics_fill_span_store
    iny
    lda graphics_fill_candidate_y
    jsr graphics_fill_span_store
    inc graphics_fill_count
    bne :+
    inc graphics_fill_count + 1
:
    jsr graphics_fill_skip_right
    lda graphics_fill_shaded
    bne @pattern
    lda graphics_fill_left
    sta graphics_block_left_lo
    lda graphics_fill_left + 1
    sta graphics_block_left_hi
    lda graphics_fill_right
    sta graphics_block_right_lo
    lda graphics_fill_right + 1
    sta graphics_block_right_hi
    lda graphics_fill_candidate_y
    sta graphics_block_bottom
    sta graphics_block_top
    lda graphics_current_ink
    pha
    lda graphics_fill_colour
    sta graphics_current_ink
    jsr draw_graphics_block
    pla
    sta graphics_current_ink
    clc
    rts
@pattern:
    lda graphics_fill_left
    sta graphics_fill_pixel_x_lo
    lda graphics_fill_left + 1
    sta graphics_fill_pixel_x_hi
    lda graphics_fill_candidate_y
    sta graphics_fill_pixel_y
@pixel:
    jsr apply_graphics_fill_pattern
    lda graphics_fill_pixel_x_hi
    cmp graphics_fill_right + 1
    bne @increment
    lda graphics_fill_pixel_x_lo
    cmp graphics_fill_right
    beq @done
@increment:
    inc graphics_fill_pixel_x_lo
    bne @pixel
    inc graphics_fill_pixel_x_hi
    jmp @pixel
@done:
    clc
    rts
@bad:
    sec
    rts

graphics_fill_skip_right:
    clc
    lda graphics_fill_right
    adc #1
    sta graphics_fill_skip
    lda graphics_fill_right + 1
    adc #0
    sta graphics_fill_skip + 1
    rts
