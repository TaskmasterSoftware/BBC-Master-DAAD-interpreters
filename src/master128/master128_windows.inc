; MODE 1 MOS text cells, deliberately independent of picture coordinates.
; Eight structure-of-arrays records; explicit checkpoints are absolute cells.
initialize_windows:
    lda #0
    sta text_window_index
    ldx #103
@clear:
    sta window_state,x
    dex
    bpl @clear
    ldx #7
@defaults:
    lda #32
    sta window_height,x
    lda #31
    sta window_lines,x
    lda #40
    sta window_width,x
    lda #1
    sta window_ink,x
    dex
    bpl @defaults
    rts

; MODE changes DAAD text-window flags, never the physical BBC screen mode.
; Embedded 14/15 share bit zero with MODE's charset setting.
condact_mode:
    ldx text_window_index
    lda parameter_one
    sta window_mode,x
    lsr a
    lda #0
    ror a
    sta text_character_set
    jmp execute_condacts

capture_window_cursor:
    lda #134
    jsr OSBYTE
    txa
    ldx text_window_index
    sta window_cursor_x,x
    tya
    sta window_cursor_y,x
    rts

condact_window:
    lda parameter_one
    and #7
    sta parameter_two
    jsr switch_text_window
    jmp execute_condacts

; Switch output streams while preserving the cursor and colours of both.
; INPUT uses this to echo into its selected window, then restore the active
; print window when the input line is complete.
select_text_window:
    and #7 ; Native bounds safety: never index outside eight records.
    sta flags + 63
    cmp text_window_index
    beq text_window_unchanged
    sta parameter_two
switch_text_window:
    jsr capture_window_cursor
    lda text_ink
    sta window_ink,x
    lda text_paper
    sta window_paper,x
    lda text_character_set
    sta window_character_set,x
    lda parameter_two
    sta text_window_index
    sta flags + 63
    tax
    lda window_ink,x
    sta text_ink
    lda window_paper,x
    sta text_paper
    lda window_character_set,x
    sta text_character_set
    jsr apply_window
text_window_unchanged:
    rts

condact_winat:
    ldx text_window_index
    lda parameter_one
    cmp #32
    bcc :+
    lda #0
:
    sta window_top,x
    lda parameter_two
    cmp #40
    bcc :+
    lda #0
:
    sta window_left,x
    jmp clip_window

condact_winsize:
    ldx text_window_index
    lda parameter_one
    bne :+
    lda #1 ; MOS cannot represent empty text rectangles.
:
    sta window_height,x
    lda parameter_two
    bne :+
    lda #1
:
    sta window_width,x
clip_window:
    lda #32
    sec
    sbc window_top,x
    cmp window_height,x
    bcs :+
    sta window_height,x
:
    lda #40
    sec
    sbc window_left,x
    cmp window_width,x
    bcs window_home
    sta window_width,x
window_home:
    lda #0
    sta window_cursor_x,x
    sta window_cursor_y,x
    jsr reset_text_lines
    jsr apply_window
    jmp execute_condacts

reset_text_lines:
    lda window_height,x
    sec
    sbc #1
    bne :+
    lda #1 ; A one-row BBC window still makes forward progress.
:
    sta window_lines,x
    rts

reset_all_text_lines:
    ldx #7
@window:
    jsr reset_text_lines
    dex
    bpl @window
    rts

condact_centre:
    ldx text_window_index
    lda window_width,x
    lsr a
    sta parameter_one
    lda #20
    sec
    sbc parameter_one
    sta window_left,x
    jmp window_home

apply_window:
    ldx text_window_index
    lda #28
    jsr OSWRCH
    lda window_left,x
    jsr OSWRCH
    lda window_top,x
    clc
    adc window_height,x
    sec
    sbc #1
    jsr OSWRCH
    lda window_left,x
    clc
    adc window_width,x
    sec
    sbc #1
    jsr OSWRCH
    lda window_top,x
    jsr OSWRCH
    jsr apply_text_colours
    lda window_cursor_y,x
    ldy window_cursor_x,x
    jmp position_window_cursor

condact_printat:
    ldx text_window_index
    lda parameter_one
    ldy parameter_two
    jsr position_window_cursor
    jmp execute_condacts

condact_tab:
    ldx text_window_index
    ldy parameter_one
    lda window_cursor_y,x
    jsr position_window_cursor
    jmp execute_condacts

position_window_cursor:
    pha
    cmp window_height,x
    bcs cursor_home
    tya
    cmp window_width,x
    bcs cursor_home
    pla
    jmp emit_window_cursor

cursor_home:
    pla
    lda #0
    tay
emit_window_cursor:
    sta window_cursor_y,x
    tya
    sta window_cursor_x,x
    lda #31
    jsr OSWRCH
    lda window_cursor_x,x
    jsr OSWRCH
    lda window_cursor_y,x
    jmp OSWRCH

condact_saveat:
    jsr capture_window_cursor
    lda window_cursor_x,x
    clc
    adc window_left,x
    sta window_saved_x,x
    lda window_cursor_y,x
    clc
    adc window_top,x
    sta window_saved_y,x
    jmp execute_condacts

condact_backat:
    ldx text_window_index
    lda window_saved_x,x
    sec
    sbc window_left,x
    bcc @home
    tay
    lda window_saved_y,x
    sec
    sbc window_top,x
    bcc @home
    jsr position_window_cursor
    jmp execute_condacts
@home:
    lda #0
    tay
    jsr emit_window_cursor
    jmp execute_condacts
