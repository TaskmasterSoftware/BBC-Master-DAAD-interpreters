; Both native formats have 80 bytes per scanline and two bytes per DAAD
; Window 0 cell. Byte-aligned copying therefore needs no per-pixel unpacker.
raster_clear_separator:
    ; Full 96-row pictures are followed by one blank 8-row character cell.
    ; Clear &4E00..&507F without modifying any game window's geometry.
    lda #0
    sta raster_shadow_target + 1
    lda #$4E
    sta raster_shadow_target + 2
@byte:
    lda #0
    jsr raster_shadow_store
    inc raster_shadow_target + 1
    bne :+
    inc raster_shadow_target + 2
:
    lda raster_shadow_target + 2
    cmp #$50
    bne @byte
    lda raster_shadow_target + 1
    bpl @byte
    rts

raster_prepare_viewport:
    lda window_width
    asl a
    sta raster_row_bytes
    ldx #32
    lda raster_split_active
    beq :+
    ldx #12
:
    txa
    sec
    sbc window_top
    bcs :+
    lda #0
:
    cmp window_height
    bcc :+
    lda window_height
:
    sta raster_clip_rows_lo
    lda #0
    sta raster_clip_rows_hi
    asl raster_clip_rows_lo
    rol raster_clip_rows_hi
    asl raster_clip_rows_lo
    rol raster_clip_rows_hi
    asl raster_clip_rows_lo
    rol raster_clip_rows_hi
    rts

raster_write_row:
    ; &3000 + (window_top + row/8)*640 + window_left*16 + row%8.
    lda window_left
    asl a
    asl a
    asl a
    sta raster_shadow_target + 1
    lda #0
    rol a
    sta raster_shadow_target + 2
    asl raster_shadow_target + 1
    rol raster_shadow_target + 2
    lda raster_shadow_target + 2
    clc
    adc #$30
    sta raster_shadow_target + 2
    lda raster_row_index_lo
    lsr a
    lsr a
    lsr a
    clc
    adc window_top
    tax
    beq @row_ready
@cell_row:
    clc
    lda raster_shadow_target + 1
    adc #$80
    sta raster_shadow_target + 1
    lda raster_shadow_target + 2
    adc #2
    sta raster_shadow_target + 2
    dex
    bne @cell_row
@row_ready:
    lda raster_row_index_lo
    and #7
    ora raster_shadow_target + 1 ; The cell address is 16-byte aligned.
    sta raster_shadow_target + 1
    ldx #0
@byte:
    cpx raster_row_bytes
    beq @done
    lda raster_row_buffer,x ; Main RAM is mapped here, including this code.
    jsr raster_shadow_store
    clc
    lda raster_shadow_target + 1
    adc #8
    sta raster_shadow_target + 1
    bcc :+
    inc raster_shadow_target + 2
:
    inx
    bne @byte
@done:
    rts

raster_clear_window:
    jsr raster_prepare_viewport
    lda #0
    ldx #79
@blank:
    sta raster_row_buffer,x
    dex
    bpl @blank
    sta raster_row_index_lo
    sta raster_row_index_hi
@row:
    lda raster_row_index_hi
    cmp raster_clip_rows_hi
    bcc @clear
    bne @done
    lda raster_row_index_lo
    cmp raster_clip_rows_lo
    bcs @done
@clear:
    jsr raster_write_row
    inc raster_row_index_lo
    bne @row
    inc raster_row_index_hi
    bne @row
@done:
    clc
    rts
