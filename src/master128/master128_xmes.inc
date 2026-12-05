; V3-only RAM-resident external text. The byte stream is Spectrum-compatible:
; XOR-FF characters/tokens, F5 terminator, low-byte-first XMES operand.

copy_v3_runtime_map:
    lda #0
    sta xmes_size_lo
    sta xmes_size_hi
.if DAAD_V3_RASTER
    sta graphics_size_lo
    sta graphics_size_hi
.endif
    lda asset_map_flags
.if DAAD_V3_RASTER
    and #$FC
.else
    and #$FD
.endif
    jne @bad
    lda map_source_lo
    sta @count + 1
    sta @load + 1
    lda map_source_hi
    sta @count + 2
    sta @load + 2
@count:
    lda $FFFF
    jeq @bad
    cmp #MAX_EXTENTS + 1
    jcs @bad
    sta map_count
    asl a
    asl a
    asl a
    sec
    sbc map_count
    clc
    adc #3
    sta map_copy_length
    tax ; X retains the start of the optional size words.
    lda asset_map_flags
    ldy #2
@sizes:
    lsr a
    bcc :+
    inc map_copy_length
    inc map_copy_length
:
    dey
    bne @sizes
    ldy #0
@copy:
@load:
    lda $FFFF, y
    sta ddb_map, y
    iny
    cpy map_copy_length
    bne @copy
    lda ddb_map + 1
    sta xmes_start_lo
    lda ddb_map + 2
    sta xmes_start_hi
    ora xmes_start_lo
    beq @bad
.if DAAD_V3_RASTER
    lda asset_map_flags
    and #1
    beq @messages
    lda ddb_map, x
    sta graphics_size_lo
    inx
    lda ddb_map, x
    sta graphics_size_hi
    inx
    ora graphics_size_lo
    beq @bad
    clc
    lda xmes_start_lo
    adc graphics_size_lo
    sta xmes_start_lo
    lda xmes_start_hi
    adc graphics_size_hi
    sta xmes_start_hi
    bcs @bad
.endif
@messages:
    lda asset_map_flags
    and #2
    beq @end
    lda ddb_map, x
    sta xmes_size_lo
    inx
    lda ddb_map, x
    sta xmes_size_hi
    ora xmes_size_lo
    beq @bad
@end:
    clc
    lda xmes_start_lo
    adc xmes_size_lo
    sta xmes_end_lo
    lda xmes_start_hi
    adc xmes_size_hi
    sta xmes_end_hi
    rts ; Overflow rejects a combined map exceeding 65535 bytes.
@bad:
    sec
    rts

condact_xmes:
    lda ddb_version
    cmp #3
    jne invalid_condact
    lda parameter_one
    sta text_cursor_lo
    lda parameter_two
    sta text_cursor_hi
    lda #0
    sta xmes_budget_lo
    lda #2 ; At most 511 encoded bytes plus the terminator.
    sta xmes_budget_hi
    lda #1
    sta xmes_text_active
    sta text_no_final_newline
    jsr print_ddb_text_body
    php
    lda #0
    sta xmes_text_active
    sta text_no_final_newline
    plp
    bcs xmes_error
    jmp execute_condacts
xmes_error:
    PRINT_LITERAL xmes_error_text
    jmp abort_to_basic

; Only the message's own cursor uses XM RAM. Dictionary tokens and object
; descriptions still read from the DDB through their ordinary paths.
read_xmes_character:
    lda xmes_budget_lo
    ora xmes_budget_hi
    beq @bad
    lda xmes_budget_lo
    bne :+
    dec xmes_budget_hi
:
    dec xmes_budget_lo
    lda text_cursor_hi
    cmp xmes_size_hi
    bcc @inside
    bne @bad
    lda text_cursor_lo
    cmp xmes_size_lo
    bcs @bad
@inside:
    clc
    lda text_cursor_lo
    adc xmes_start_lo
    sta read_offset_lo
    lda text_cursor_hi
    adc xmes_start_hi
    sta read_offset_hi
    bcs @bad
    lda #1
    sta xmes_map_read
    jsr read_file_byte
    php
    pha
    lda #0
    sta xmes_map_read
    pla
    plp
    rts
@bad:
    sec
    rts

xmes_error_text:
    .byte "XMES DATA ERROR",13,10,0
