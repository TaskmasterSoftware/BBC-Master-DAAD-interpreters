; The selected profile keeps printable MOS definitions in RAM. Install the
; game's 8x8 rows there and retain the complete raw font in its reserved slot for the few
; DAAD glyph IDs that are MOS control codes. Native text windows/cursor/DELETE
; therefore retain their normal 40x32 behavior.
load_game_text_font:
    lda #0
    sta text_font_active
    sta text_character_set
.if DAAD_V3_TEXT_ONLY
    lda #128
    sta text_font_active
.else
    lda graphics_map_present
    beq @done
    ; Check the bundle identity even for a game that never executes PICTURE.
    lda #0
    sta graphics_offset_lo
    sta graphics_offset_hi
    sta graphics_stream_bound_enabled
    ldx #0
@header:
    jsr graphics_read_byte
    bcs @bad
    cmp bdg_magic,x
    bne @bad
    inx
    cpx #8
    bne @header
    lda #$FF
    sta graphics_font_id
    jsr find_graphics_font
    bcs @bad
    lda graphics_font_offset_lo
    sta graphics_offset_lo
    lda graphics_font_offset_hi
    sta graphics_offset_hi
    lda #<TEXT_FONT_BASE
    sta @store+1
    lda #>TEXT_FONT_BASE
    sta @store+2
    ldx #0
@copy:
    jsr graphics_read_byte
    bcs @bad
@store:
    sta $7800,x
    inx
    bne @copy
    inc @store+2
    lda @store+2
    cmp #>(TEXT_FONT_BASE + $0800)
    bne @copy
    lda #128
    sta text_font_active
.endif
.if DAAD_BPLUS128
    jsr bplus_init_text_font_zones
.endif
    ; Host 128..143 hold DAAD 16..31. All other printable codes retain
    ; their ID. Host 255 is a scratch definition for DAAD 127 and 255.
    ldx #32
@install:
    txa
    cmp #127
    beq @next
    cmp #128
    bcc @define
    cmp #144
    bcs @define
    sec
    sbc #112
@define:
    jsr define_text_glyph
@next:
    inx
    bne @install
@done:
    clc
    rts
.if DAAD_V3_TEXT_ONLY = 0
@bad:
    sec
    rts
.endif
.if DAAD_BPLUS128
; B+ MOS 2.00 maps all soft-character zones to &0C00 unless exploded.
; Point zones &20-&7F and &A0-&FF directly at TEXT_FONT_BASE (&2400-&2BFF),
; keeping &80-&9F in &0C00 so DAAD 16..31 accents do not overwrite raw &2800.
bplus_init_text_font_zones:
    lda #$7F
    sta $0367
    lda #>(TEXT_FONT_BASE + $0100)
    sta $0368
    lda #>(TEXT_FONT_BASE + $0200)
    sta $0369
    lda #>(TEXT_FONT_BASE + $0300)
    sta $036A
    lda #$0C
    sta $036B
    lda #>(TEXT_FONT_BASE + $0500)
    sta $036C
    lda #>(TEXT_FONT_BASE + $0600)
    sta $036D
    lda #>(TEXT_FONT_BASE + $0700)
    sta $036E
    rts
.endif

; A = raw DAAD glyph ID (all 256 IDs accepted), X = MOS printable slot.
; No banked reads or parser scratch are used while outputting a character.
define_text_glyph:
    pha
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    and #7
    clc
    adc #>TEXT_FONT_BASE
    sta @row+2
    pla
    asl a
    asl a
    asl a
    sta @row+1
    lda #23
    jsr OSWRCH
    txa
    jsr OSWRCH
    ldy #0
@row:
    lda $7800,y
    jsr OSWRCH
    iny
    cpy #8
    bne @row
    rts

; Unlike DDB text, input echo must not inherit the alternate-character switch.
emit_text_glyph:
    bit paging_active
    bpl :+
    pha
    lda paging_remaining
    beq @clipped
    dec paging_remaining
    pla
:
    bit text_font_active
    bpl @fallback
    cmp #127
    beq @scratch
    cmp #255
    beq @scratch
    cmp #32
    bcc @accent
    cmp #128
    bcc @write
    cmp #144
    bcc @scratch
    bcs @write
@accent:
    adc #112
    bne @write
@scratch:
    sta text_glyph_value
    txa
    pha
    tya
    pha
    lda text_glyph_value
    ldx #255
    jsr define_text_glyph
    lda #255
    jsr OSWRCH
    pla
    tay
    pla
    tax
    clc
    rts
@write:
    jmp OSWRCH
@clipped:
    pla
    rts
@fallback:
    cmp #127
    bne :+
    lda #' '
:
    cmp #32
    bcs @write
    lda #'?'
    bne @write

emit_ddb_newline:
    lda #13
emit_ddb_character:
    ; Preserve decoder/article/decimal scratch and registers. Buffer resolved
    ; glyph IDs, not token bytes: tokens and object insertions are not breaks.
    pha
    txa
    pha
    tya
    pha
    tsx
    lda $0103,x
    jsr buffer_ddb_character
    pla
    tay
    pla
    tax
    pla
    clc
    rts

buffer_ddb_character:
    cmp #13
    beq @newline
    cmp #10
    beq @newline
    cmp #14
    beq @graphics
    cmp #15
    beq @normal
    cmp #11
    beq @clear
    cmp #12
    beq buffer_key_wait
    cmp #16
    bcc @done
    bit text_character_set
    bpl :+
    ora #128
:
    cmp #32
    beq @space
    cmp #160
    beq @space
    pha
    lda text_word_length
    cmp #40
    bne :+
    jsr flush_text_word
:
    lda text_wrap_state
    and #$40 ; Pending text must retain MOS's already-advanced right edge.
    sta text_wrap_state
    ldx text_word_length
    pla
    sta text_word,x
    inc text_word_length
    rts
@space:
    pha
    jsr flush_text_word
    pla
    bit text_wrap_state
    bmi @done
    lsr text_wrap_state ; A printed separator clears the previous edge.
    jsr write_ddb_glyph
    jsr capture_window_cursor
    lda window_cursor_x,x
    bne @done
    lda #$40 ; MOS eagerly wrapped; ordinary repeated spaces still print.
    sta text_wrap_state
    rts
@normal:
    lda #0
    beq @set
@graphics:
    lda #128
@set:
    sta text_character_set
@done:
    rts
@newline:
    jsr flush_text_word
    bit text_wrap_state ; Bit 6 records an eager MOS wrap.
    bvs @reset
    jsr ddb_line_feed
@reset:
    lda text_wrap_state
    and #$80 ; An exact-fit word still suppresses following separators.
    sta text_wrap_state
    rts
@clear:
    jsr finish_text_output
    jmp clear_text_window

clear_text_window:
    ldx text_window_index
    jsr reset_text_lines
    lda #12
    jmp OSWRCH
buffer_key_wait:
    jsr flush_text_word
    jmp OSRDCH

; Original Spectrum uses a 40-byte word buffer even in narrower windows.
; Words longer than that stream in bounded chunks; never borrow input/cache
; memory (queued speech and banked readers can both be live during output).
flush_text_word:
    lda text_word_length
    beq @done
    jsr capture_window_cursor
    lda window_width,x
    sec
    sbc window_cursor_x,x
    cmp text_word_length
    bne :+
    bit text_wrap_state
    bvs :+ ; Spectrum is still at the preceding row's lazy right edge.
    lda #$80 ; Original tests the remaining space BEFORE moving a word.
    sta text_wrap_state
:
    bcs @fits
    lda window_cursor_x,x
    beq @fits
    jsr ddb_line_feed
@fits:
    ldx #0
@write:
    lda text_word,x
    jsr write_ddb_glyph
    inx
    cpx text_word_length
    bcc @write
    ; MOS wraps eagerly, whereas Spectrum advances on the next glyph.
    ; Remember the boundary so a following separator does not add a line.
    jsr capture_window_cursor
    lda #0
    sta text_word_length
    ldy window_cursor_x,x
    bne :+
    lda text_wrap_state
    ora #$40
:
    sta text_wrap_state
@done:
    rts

; Count actual MOS wraps, including narrow-window streaming of long words.
; Typed command echo intentionally bypasses this path.
write_ddb_glyph:
    jsr emit_text_glyph
    txa
    pha
    tya
    pha
    jsr capture_window_cursor
    lda window_cursor_x,x
    bne :+
    jsr count_text_line
:
    pla
    tay
    pla
    tax
    rts

ddb_line_feed:
    bit paging_active
    bpl :+
    rts
:
    jsr OSNEWL
count_text_line:
    bit paging_active
    bpl :+
    rts
:
    ldx text_window_index
    dec window_lines,x
    beq :+
    rts
:
    jsr reset_text_lines
    lda window_mode,x
    and #2
    beq :+
    rts
:
    ; Preserve the interrupted token/object/decimal decoder and pending word.
    ; This bounded frame also protects an object's outer substitution frame.
    ldx #0
@save:
    lda paging_context,x
    pha
    inx
    cpx #paging_context_end-paging_context
    bne @save
    lda #128
    sta paging_active
    lda #0
    sta text_word_length
    sta text_wrap_state
    sta object_description_mode
    sta object_insertion_mode
    sta object_message_substitute
    sta object_message_skip_period
    sta text_character_set
    lda #1
    sta text_no_final_newline
    ldx text_window_index
    lda window_width,x
    sec
    sbc #1 ; Clip More to one row; never scroll away the text being read.
    sta paging_remaining
    lda #32
    sta message_index
    jsr print_ddb_system_message
    jcs data_error
    jsr flush_text_word
    lda flags + 49
    and #2
    jsr wait_for_optional_timeout
    ldx text_window_index
    lda window_width,x
    sec
    sbc #1
    sec
    sbc paging_remaining
    tax
    beq @restore
@erase:
    lda #127
    jsr OSWRCH
    dex
    bne @erase
@restore:
    ldx #paging_context_end-paging_context-1
@pop:
    pla
    sta paging_context,x
    dex
    bpl @pop
    lda #0
    sta paging_active
paging_done:
    rts

finish_text_output:
    jsr flush_text_word
    lda #0
    sta text_wrap_state
    rts

restore_game_text_font:
    jsr flush_text_word
    lda text_font_active
    beq @done
.if DAAD_BPLUS128
    lda #20
.else
    lda #25
.endif
    ldx #0
    ldy #0
    jsr OSBYTE ; Restore the MOS font on both normal and error exits.
@done:
    rts
