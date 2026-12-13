.setcpu "6502"
.macpack longbranch

.ifndef DAAD_V3_TEXT_ONLY
DAAD_V3_TEXT_ONLY = 0
.endif
.ifndef DAAD_V3_RASTER
DAAD_V3_RASTER = 0
.endif
.ifndef DAAD_BPLUS128
DAAD_BPLUS128 = 0
.endif

.if DAAD_BPLUS128
TEXT_FONT_BASE = $2400
BPLUS_ACTIVE_BANK = $23FE
BPLUS_RESIDENT_BANK = $23FF
.else
TEXT_FONT_BASE = $7800
.endif

OSWRCH = $FFEE
OSNEWL = $FFE7
OSRDCH = $FFE0
OSBYTE = $FFF4
OSWORD = $FFF1
OSFILE = $FFDD
ULA_CONTROL = $FE20
ULA_PALETTE = $FE21
.if DAAD_BPLUS128 = 0
IFR = $FE4D
IER = $FE4E
VIA_ORA = $FE41
VIA_T1CL = $FE44
VIA_T1CH = $FE45
VIA_ACR = $FE4B
ACCCON = $FE34
USER_T1CL = $FE64
USER_T1CH = $FE65
USER_T1LL = $FE66
USER_T1LH = $FE67
USER_ACR = $FE6B
USER_IFR = $FE6D
USER_IER = $FE6E
.endif

DDB_BASE = $8400
DDB_SPECTRUM_ID = 1
DDB_BBC_ID = 9
DDB_BBC_MASTER_SUBMACHINE = 1
DDB_BBC_BPLUS_SUBMACHINE = 2
SYSMESS_UNKNOWN_INPUT = 6
SYSMESS_NO_RESPONSE = 8
DAAD_LANGUAGE_ENGLISH = 1
DAAD_LANGUAGE_SPANISH = 2
.ifndef DAAD_LANGUAGE_PROFILE
DAAD_LANGUAGE_PROFILE = DAAD_LANGUAGE_ENGLISH
.endif

MAX_EXTENTS = 8
MAX_PROCESS_CALLS = 10
PROCESS_FRAME_BYTES = 8
PROCESS_FRAME_CAPACITY = MAX_PROCESS_CALLS + 1
PROCESS_STACK_BYTES = PROCESS_FRAME_BYTES * PROCESS_FRAME_CAPACITY
PROCESS_CONTINUATION_BYTES = PROCESS_FRAME_CAPACITY * 2
READ_CACHE_SIZE = 32
.if DAAD_V3_TEXT_ONLY = 0
GRAPHICS_FILL_CAPACITY = 512
.include "master128_fill_workspace.inc"
.endif

.macro SAFE_READ_BYTE
    jsr read_required_byte
.endmacro

.macro SAFE_READ_WORD
    jsr read_required_word
.endmacro

.macro PRINT_LITERAL string_label
    ldx #<string_label
    ldy #>string_label
    jsr print_c_string_xy
.endmacro

.segment "CODE"
.if DAAD_BPLUS128
.segment "BPLUS_ENTRY"
.export _start
_start:
    jmp bplus_start
    jmp bplus_extension_peek
    jmp bplus_extension_next
bplus_start:
    pha
    lda BPLUS_RESIDENT_BANK
    sta BPLUS_ACTIVE_BANK
    sta $F4
    sta $FE30
    pla
    jmp start_interpreter
.segment "CODE"
.else
.export _start
.if DAAD_V3_TEXT_ONLY
.export run_process_zero, flags, xmes_error ; Real-ROM test boundaries.
.endif
.if DAAD_V3_RASTER
.if DAAD_BPLUS128 = 0
.export raster_split_installed, raster_split_saved_user_ier
.endif
.export condact_xmes, condact_pause
.export validate_raster_pack, raster_display_picture, raster_lz_next
.export condact_anykey
.export execute_condacts
.export raster_full_row_bytes, raster_output_index, raster_encoded_end_lo
.export raster_data_end_lo, graphics_offset_lo, raster_rows_left_lo
.export raster_token, raster_run_length, raster_codec, raster_row_buffer
.endif

_start:
    jmp start_interpreter
; Stable BBC extension entry points, identical in both language builds.
; &0E03 reads the current inline byte; &0E06 advances then reads it.
    jmp extension_peek
    jmp extension_next
.endif
.export paging_active ; Test/debug symbol; no extra resident bytes.

.if DAAD_V3_TEXT_ONLY = 0
; Banked screen access must execute below the shadow address window.
.include "master128_shading.inc"
.endif

.if DAAD_V3_RASTER
.if DAAD_BPLUS128 = 0
; CPU code and the source buffer live in main RAM. Only this low-memory
; trampoline may enable shadow mapping: fetching code above &3000 while X
; is set would execute screen bytes instead. Each byte restores ACCCON and I.
raster_shadow_store:
    php
    sei
    tay
    lda ACCCON
    pha
    ora #4
    sta ACCCON
    tya
raster_shadow_target:
    sta $FFFF
    pla
    sta ACCCON
    plp
    rts
.assert * < $3000, lderror, "shadow trampoline must execute below &3000"
.else
; The B+ uses a normal MODE 1 screen in main RAM. Runtime code stays in SWR,
; so screen writes do not page out the instructions that issue them.
raster_shadow_store:
raster_shadow_target:
    sta $FFFF
    rts
.endif
.endif

start_interpreter:
    ; CALL supplies the extent-map pointer in X/Y.
    stx map_source_lo
    sty map_source_hi
.if DAAD_V3_TEXT_ONLY
    sta asset_map_flags
.endif
.if DAAD_V3_TEXT_ONLY = 0 .or DAAD_V3_RASTER
    sta graphics_map_present
.endif
    php
    pla
    sta entry_processor_status
    cld
    tsx
    stx entry_stack_pointer
    lda #0
    sta ram_snapshot_valid ; A new CALL starts a new snapshot session.
    sta text_font_active

initialize_game:
.if DAAD_V3_RASTER
.if DAAD_BPLUS128 = 0
    lda #0
    sta raster_split_installed
    sta raster_split_active
    sta raster_split_timer_pending
.else
    lda #0
    sta raster_split_active
.endif
.endif
    jsr clear_runtime_state
    lda #<save_filename
    sta save_control
    lda #>save_filename
    sta save_control + 1
    jsr initialize_video
    jsr copy_runtime_map
    jcs map_error
    jsr validate_ddb
    jcs ddb_error
    jsr initialize_extensions
    jsr load_game_text_font
    jcs data_error
.if DAAD_V3_RASTER
    jsr validate_raster_pack
    jcs data_error
.endif
.if DAAD_LANGUAGE_PROFILE = DAAD_LANGUAGE_SPANISH
    jsr cache_spanish_hablar_id
.endif
    lda #$FF
    sta current_verb
    sta current_noun
    sta flags + 33
    sta flags + 34
    jsr run_process_zero
.if DAAD_V3_RASTER
.if DAAD_BPLUS128 = 0
    jsr raster_restore_split_irq
.endif
.endif
    jsr restore_game_text_font
    lda entry_processor_status
    pha
    plp
    rts

clear_runtime_state:
    jsr initialize_flags
    lda #0
    ; initialize_flags returns X=0 after clearing all 256 flags.
@objects:
    sta objects, x
    inx
    cpx #255
    bne @objects

    inx ; Object loop stops at 255.
@parser_low:
    sta parser_state_start, x
    inx
    bne @parser_low
    ; The low parser page loop wrapped X back to zero.
@parser_high:
    cpx #(PARSER_STATE_BYTES - 256)
    beq @parser_done
    sta parser_state_start + 256, x
    inx
    jmp @parser_high
@parser_done:

    ldx #PROCESS_STACK_BYTES - 1
@process_stack:
    sta process_stack, x
    dex
    bpl @process_stack

    ldx #PROCESS_CONTINUATION_BYTES - 1
@continuations:
    sta process_entry_next, x
    dex
    bpl @continuations

    rts

; Text and vector drawing use independent logical pens but one MOS palette.
; MODE is selected only on startup/full EXIT, never for an ordinary DISPLAY:
; selecting the mode again would clear existing pixels and reset text state.
initialize_video:
    jsr initialize_windows
    lda #22
    jsr OSWRCH
.if DAAD_BPLUS128
    lda #1
.else
    lda #129
.endif
    jsr OSWRCH
    ldx #3
@defaults:
    lda default_palette, x
    sta graphics_palette, x
    dex
    bpl @defaults
    lda #1
    sta text_ink
    ; clear_runtime_state already zeroed text_paper for this cold path.
    jsr restore_default_palette
    jmp apply_window

apply_text_colours:
    lda #17
    jsr OSWRCH
    lda text_ink
    jsr OSWRCH
    lda #17
    jsr OSWRCH
    lda text_paper
    ora #128
    jmp OSWRCH

; Section 4.5 defaults apply before the database's Process 0 initialization.
; A full EXIT restart reuses this; RESTART deliberately preserves game flags.
.include "master128_windows.inc"
.include "master128_text_font.inc"

initialize_flags:
    lda #0
    ldx #0
@clear:
    sta flags, x
    inx
    bne @clear
    lda #128 ; Full-screen MODE 1 is graphics-capable (no mouse/border).
    sta flags + 29
    lda #4
    sta flags + 37
    lda #10
    sta flags + 52
    lda #$FF
    sta flags + 44
    sta flags + 45
    sta null_object_position
.if DAAD_LANGUAGE_PROFILE = DAAD_LANGUAGE_SPANISH
    sta flags + 46
    sta flags + 47
.endif
    rts

; The BASIC loader passes a compact extent map in X/Y:
; count, DDB-size (LE), then count records of
; file-offset (LE), bank, bank-offset (LE), length (LE).
; This routine copies only the map, never the DDB contents.
copy_runtime_map:
.if DAAD_V3_TEXT_ONLY
    jmp copy_v3_runtime_map
.else
    lda map_source_lo
    sta copy_map_count_load + 1
    sta copy_map_data_load + 1
    lda map_source_hi
    sta copy_map_count_load + 2
    sta copy_map_data_load + 2

copy_map_count_load:
    lda $FFFF
    cmp #1
    bcc copy_map_bad
    cmp #MAX_EXTENTS + 1
    bcs copy_map_bad
    sta map_count

    ; 3 + 7*count, with count already checked in 1..8.
    asl a
    asl a
    asl a
    sec
    sbc map_count
    clc
    adc #3
    sta map_copy_length
.if DAAD_V3_TEXT_ONLY = 0 .or DAAD_V3_RASTER
    lda graphics_map_present
    beq @copy_length_ready
    lda map_copy_length
    clc
    adc #2
    sta map_copy_length
@copy_length_ready:
.endif
@copy_start:
    ldx #0
@copy:
copy_map_data_load:
    lda $FFFF, x
    sta ddb_map, x
    inx
    cpx map_copy_length
    bne copy_map_loop

    lda ddb_map
    cmp map_count
    bne copy_map_bad
    lda ddb_map + 1
    ora ddb_map + 2
    beq copy_map_bad
.if DAAD_V3_TEXT_ONLY = 0 .or DAAD_V3_RASTER
    lda graphics_map_present
    beq @graphics_map_ready
    lda map_copy_length
    sec
    sbc #2
    tax
    lda ddb_map, x
    sta graphics_size_lo
    inx
    lda ddb_map, x
    sta graphics_size_hi
    lda graphics_size_lo
    ora graphics_size_hi
    beq copy_map_bad
@graphics_map_ready:
.endif
    clc
    rts

copy_map_bad:
    sec
    rts

copy_map_loop:
    jmp copy_map_data_load
.endif

validate_ddb:
    lda #0
    sta read_offset_lo
    sta read_offset_hi
    SAFE_READ_BYTE
    cmp #1
    jcc @unsupported
    cmp #4
    jcs @unsupported
    sta ddb_version

    lda #1
    sta read_offset_lo
    lda #0
    sta read_offset_hi
    SAFE_READ_BYTE
    lsr a
    lsr a
    lsr a
    lsr a
    cmp #DDB_BBC_ID
    beq @check_bbc_submachine
    ; Existing Spectrum DDBs remain useful for cross-target regression tests.
    cmp #DDB_SPECTRUM_ID
    jne @unsupported
    jmp @machine_id_ready
@check_bbc_submachine:
    lda #2
    sta read_offset_lo
    lda #0
    sta read_offset_hi
    SAFE_READ_BYTE
.if DAAD_BPLUS128
    cmp #DDB_BBC_BPLUS_SUBMACHINE
.else
    cmp #DDB_BBC_MASTER_SUBMACHINE
.endif
    jne @unsupported
@machine_id_ready:

    ; Keep the compressed-text table in its sideways-RAM bank. Text references
    ; are expanded on demand so no second copy of the DDB is needed.
    lda #8
    sta read_offset_lo
    lda #0
    sta read_offset_hi
    SAFE_READ_WORD
    lda word_lo
    ora word_hi
    beq @no_compressed_text
    jsr pointer_to_file_offset
    jcs @unsupported
    lda pointer_offset_lo
    sta compressed_text_lo
    lda pointer_offset_hi
    sta compressed_text_hi
    jmp @compressed_text_ready
@no_compressed_text:
    lda #0
    sta compressed_text_lo
    sta compressed_text_hi
@compressed_text_ready:

    ; Check that the database end pointer agrees with the loaded file size.
    lda #32
    ldx ddb_version
    cpx #1
    bne :+
    lda #30
:
    sta read_offset_lo
    lda #0
    sta read_offset_hi
    SAFE_READ_WORD
    lda ddb_map + 1
    sta expected_end_lo
    lda ddb_map + 2
    clc
    adc #$84
    sta expected_end_hi
    lda word_lo
    cmp expected_end_lo
    jne @unsupported
    lda word_hi
    cmp expected_end_hi
    jne @unsupported

    lda #7
    sta read_offset_lo
    lda #0
    sta read_offset_hi
    SAFE_READ_BYTE
    jeq @unsupported
    sta process_count

    lda #4
    sta read_offset_lo
    SAFE_READ_BYTE
    sta location_count

    lda #3
    sta read_offset_lo
    SAFE_READ_BYTE
    sta object_count

    lda #5
    sta read_offset_lo
    SAFE_READ_BYTE
    sta message_count

    lda #6
    sta read_offset_lo
    SAFE_READ_BYTE
    sta system_message_count

    ; All supported Spectrum versions use the same process/table offsets.
    lda #10
    sta read_offset_lo
    SAFE_READ_WORD
    jsr pointer_to_file_offset
    jcs @unsupported
    lda pointer_offset_lo
    sta process_table_lo
    lda pointer_offset_hi
    sta process_table_hi

    lda #16
    sta read_offset_lo
    SAFE_READ_WORD
    lda word_lo
    ora word_hi
    beq @no_message_table
    jsr pointer_to_file_offset
    jcs @unsupported
    lda pointer_offset_lo
    sta message_table_lo
    lda pointer_offset_hi
    sta message_table_hi
    jmp @message_table_ready
@no_message_table:
    lda message_count
    jne @unsupported
@message_table_ready:

    lda #18
    sta read_offset_lo
    SAFE_READ_WORD
    lda word_lo
    ora word_hi
    beq @no_system_message_table
    jsr pointer_to_file_offset
    jcs @unsupported
    lda pointer_offset_lo
    sta system_table_lo
    lda pointer_offset_hi
    sta system_table_hi
    jmp @system_table_ready
@no_system_message_table:
    lda #0
    sta system_table_lo
    sta system_table_hi
@system_table_ready:

    lda #22
    sta read_offset_lo
    SAFE_READ_WORD
    jsr pointer_to_file_offset
    jcs @unsupported
    lda pointer_offset_lo
    sta vocabulary_lo
    lda pointer_offset_hi
    sta vocabulary_hi

    lda #14
    sta read_offset_lo
    SAFE_READ_WORD
    lda word_lo
    ora word_hi
    beq @no_location_table
    jsr pointer_to_file_offset
    jcs @unsupported
    lda pointer_offset_lo
    sta location_table_lo
    lda pointer_offset_hi
    sta location_table_hi
    jmp @location_table_ready
@no_location_table:
    lda #0
    sta location_table_lo
    sta location_table_hi
@location_table_ready:

    lda #20
    sta read_offset_lo
    SAFE_READ_WORD
    lda word_lo
    ora word_hi
    beq @no_connections
    jsr pointer_to_file_offset
    jcs @unsupported
    lda pointer_offset_lo
    sta connections_table_lo
    lda pointer_offset_hi
    sta connections_table_hi
    jmp @connections_ready
@no_connections:
    lda #0
    sta connections_table_lo
    sta connections_table_hi
@connections_ready:

    lda #12
    sta read_offset_lo
    lda #0
    sta read_offset_hi
    SAFE_READ_WORD
    lda word_lo
    ora word_hi
    beq @no_object_text_table
    jsr pointer_to_file_offset
    jcs @unsupported
    lda pointer_offset_lo
    sta object_text_table_lo
    lda pointer_offset_hi
    sta object_text_table_hi
    jmp @object_text_table_ready
@no_object_text_table:
    lda #0
    sta object_text_table_lo
    sta object_text_table_hi
@object_text_table_ready:

    lda #24
    sta read_offset_lo
    SAFE_READ_WORD
    lda word_lo
    ora word_hi
    beq @no_object_table
    jsr pointer_to_file_offset
    jcs @unsupported
    lda pointer_offset_lo
    sta object_initial_lo
    lda pointer_offset_hi
    sta object_initial_hi
    jmp @object_table_ready
@no_object_table:
    lda #0
    sta object_initial_lo
    sta object_initial_hi
@object_table_ready:

    lda #26
    sta read_offset_lo
    SAFE_READ_WORD
    lda word_lo
    ora word_hi
    beq @object_names_ready
    jsr pointer_to_file_offset
    bcs @unsupported
    lda pointer_offset_lo
    sta object_names_lo
    lda pointer_offset_hi
    sta object_names_hi
@object_names_ready:
    lda #28
    sta read_offset_lo
    lda #0
    sta read_offset_hi
    SAFE_READ_WORD
    lda word_lo
    ora word_hi
    beq @no_object_weight_table
    jsr pointer_to_file_offset
    bcs @unsupported
    lda pointer_offset_lo
    sta object_weight_table_lo
    lda pointer_offset_hi
    sta object_weight_table_hi
    jmp @object_weight_table_ready
@no_object_weight_table:
    lda #0
    sta object_weight_table_lo
    sta object_weight_table_hi
@object_weight_table_ready:
    ; V1 ends its header at byte 30: only V2/V3 have user attributes.
    lda ddb_version
    cmp #1
    beq @object_extra_ready
    lda #30
    sta read_offset_lo
    lda #0
    sta read_offset_hi
    SAFE_READ_WORD
    lda word_lo
    ora word_hi
    beq @object_extra_ready
    jsr pointer_to_file_offset
    bcs @unsupported
    lda pointer_offset_lo
    sta object_extra_table_lo
    lda pointer_offset_hi
    sta object_extra_table_hi
@object_extra_ready:

    lda #0
    sta current_location
    sta flags + 38
    sta flags + 254
    jsr restore_initial_objects
    clc
    rts

@unsupported:
    sec
    rts

; Startup and RESET share only the banked object copy. No SETCO, process,
; parser, video or snapshot initialization belongs here.
restore_initial_objects:
    lda #0
    sta flags + 1
    sta object_copy_index
@copy_objects:
    lda object_copy_index
    cmp object_count
    beq @objects_ready
    clc
    adc object_initial_lo
    sta read_offset_lo
    lda object_initial_hi
    adc #0
    sta read_offset_hi
    SAFE_READ_BYTE
    ldx object_copy_index
    sta objects, x
    cmp #254
    bne @object_counted
    inc flags + 1
@object_counted:
    inc object_copy_index
    jmp @copy_objects
@objects_ready:
    rts

; Convert the absolute word returned by read_file_word to a file offset.
; The first supported database is Spectrum v3, with base address &8400.
pointer_to_file_offset:
    lda word_hi
    cmp #$84
    bcc @bad
    sec
    sbc #$84
    sta pointer_offset_hi
    lda word_lo
    sta pointer_offset_lo

    lda pointer_offset_hi
    cmp ddb_map + 2
    bcc @ok
    bne @bad
    lda pointer_offset_lo
    cmp ddb_map + 1
    bcs @bad
@ok:
    clc
    rts
@bad:
    sec
    rts

read_command:
    jsr reset_all_text_lines
    lda confirmation_letter
    bne @clear_line ; Modal replies do not use PARSE's input stream.
    lda text_window_index
    sta input_main_cursor
    lda flags + 41
    and #7
    bne @input_stream
    lda input_main_cursor ; Stream zero means the current stream at input time.
@input_stream:
    jsr select_text_window
    lda flags + 49
    and #$E0
    cmp #$E0 ; INPUT option 4 recalls text only after a partial-line timeout.
    bne @clear_line
    jsr echo_input_line
    jmp @begin_wait
@clear_line:
    lda #0
    sta input_length
    sta input_overflow
    sta input_line
@begin_wait:
    lda #0
    sta input_wait_timed
    lda confirmation_letter
    bne @read_key
    lda flags + 49
    and #$7F
    sta flags + 49
    lda flags + 48
    beq @read_key
    lda #1
    sta input_wait_timed
    jsr start_key_timeout

@read_key:
    lda input_wait_timed
    beq @blocking_key
    jsr wait_for_timed_key
    bcc @key_received
    ; An empty input frame follows PARSE's ordinary failure continuation.
    ; The DDB's main loop can test TIMEOUT and call Process 2 again; neither
    ; a process number nor a host-side game loop belongs in the parser.
    lda flags + 49
    ora #$C0 ; Original V2 exposes the edit buffer for recall, even if empty.
    sta flags + 49
    lda input_main_cursor
    jsr select_text_window
    clc
    rts
@blocking_key:
    jsr OSRDCH
@key_received:
    cmp #27
    jeq @exit
    cmp #13
    beq @finished
    cmp #8
    beq @delete_key
    cmp #127
    beq @delete_key

    cmp #$61
    bcc @uppercase
    cmp #$7B
    bcs @uppercase
    sec
    sbc #$20
@uppercase:
    sta input_char
    ; Always drain and echo the whole line. Reject overflow rather than
    ; executing a truncated GET ALL whose exclusion might have been lost.
    jsr emit_text_glyph
    ldx input_length
    cpx #127
    bcs @overflow
    lda input_char
    sta input_line, x
    inc input_length
    inx
    lda #0
    sta input_line,x
    jmp @restart_timeout
@overflow:
    lda #1
    sta input_overflow
    jmp @restart_timeout

@delete_key:
    ; BBC DELETE is VDU 127. Accept backspace from emulators too, but
    ; echo DELETE so both erase rather than merely move the cursor left.
    lda input_overflow
    bne @echo_delete
    lda input_length
    jeq @read_key ; Empty DELETE is not an accepted first character.
    dec input_length
    ldx input_length
    lda #0
    sta input_line, x
@echo_delete:
    ; Once overflowed, keep rejecting this line even after editing. There
    ; may be unrecorded characters; never execute a truncated command.
    lda #127
    jsr OSWRCH
    jmp @restart_timeout
@restart_timeout:
    lda confirmation_letter
    jne @read_key
    lda flags + 48
    beq @stop_timeout
    lda flags + 49
    and #1 ; TIME option 1 permits a timeout on the first character only.
    bne @stop_timeout
    jsr start_key_timeout
    lda #1
    bne @set_timeout
@stop_timeout:
    lda #0
@set_timeout:
    sta input_wait_timed
    jmp @read_key

@finished:
    ldx input_length
    bne @terminate
    lda confirmation_letter
    jeq @clear_line
    lda ddb_version
    cmp #2
    jeq @read_key ; V2's modal editor ignores an empty CR.
@terminate:
    lda #0
    sta input_line, x
    jsr OSNEWL
    lda confirmation_letter
    bne @complete
    lda flags + 49
    and #$3F
    sta flags + 49
    jsr finish_input_stream
@complete:
    clc
    rts
@exit:
    lda confirmation_letter
    bne @exit_unredirected
    lda input_main_cursor
    jsr select_text_window
@exit_unredirected:
    sec
    rts

; Clear the input window when requested, restore the print stream, and
; optionally reprint completed input. Timeout recall happens on the next edit.
finish_input_stream:
    lda flags + 49
    and #8
    beq @restore_stream
    jsr clear_text_window
@restore_stream:
    lda input_main_cursor
    jsr select_text_window
    lda flags + 49
    and #$10
    beq @done
    jsr echo_input_line
    jmp OSNEWL
@done:
    rts
echo_input_line:
    ldx #0
@print_character:
    lda input_line, x
    beq @done
    jsr emit_text_glyph
    inx
    bne @print_character
@done:
    rts

; Extract one vocabulary-driven sentence. Each word is padded/truncated to
; five characters, but its entire spelling is consumed before the next word.
; Slot assignment follows the independently tested English/Spanish V2 rules.
parse_command:
    lda input_overflow
    jne @no_sentence
@next_token:
    ldx input_cursor
@skip_spaces:
    lda input_literal_mode
    beq @read_character
    cpx input_literal_end
    jeq @finished
@read_character:
    lda input_line, x
    jeq @finished
    cmp #'"'
    jeq @literal
    cmp #' '
    beq @space
    jsr input_word_character
    bcs @start_token
    inx
    stx input_cursor
    jmp @conjunction ; All punctuation separates logical sentences in V2.
@space:
    inx
    bne @skip_spaces
@start_token:
    stx input_cursor
.if DAAD_LANGUAGE_PROFILE = DAAD_LANGUAGE_SPANISH
    stx input_token_start
.endif
    lda #' '
    ldx #4
@clear_word:
    sta input_word, x
    dex
    bpl @clear_word
    lda #0
    sta input_word_length
@copy_word:
    ldx input_cursor
    lda input_literal_mode
    beq @word_character
    cpx input_literal_end
    beq @lookup
@word_character:
    lda input_line, x
    beq @lookup
    cmp #'"'
    beq @lookup
    cmp #' '
    beq @lookup
    jsr input_word_character
    bcc @lookup
    ldx input_word_length
    cpx #5
    bcs @consume_char
    sta input_word, x
    inc input_word_length
@consume_char:
    inc input_cursor
    jmp @copy_word
@lookup:
    jsr find_word
    bcc @recognized
@unrecognized:
    lda current_verb
    cmp #$FF
    jeq @next_token
    lda ddb_version
    cmp #3
    jne @next_token
    lda flags + 53
    ora #32 ; V3 records an unrecognized word after the verb.
    sta flags + 53
    jmp @next_token
@recognized:
    cmp #6
.if DAAD_V3_TEXT_ONLY
    jeq @pronoun
.else
    beq @pronoun
.endif
    cmp #7
    beq @unrecognized
    cmp #0
    beq @verb
    cmp #2
    beq @noun
    cmp #3
    beq @adjective
    cmp #4
    jeq @preposition
    cmp #1
    jeq @adverb
    cmp #5
    jeq @conjunction
    jmp @next_token
@verb:
    ldx #33
    jmp @first_slot
@noun:
    lda current_verb
    cmp #$FF
    bne @noun_slot
    ; Conversion nouns below 20 act as verbs only without an explicit verb.
    lda candidate_word
    cmp #20
    bcc @conversion_noun
    bcs @noun_slot ; V2 accepts noun-only sentences in either stream.
@conversion_noun:
.if DAAD_V3_TEXT_ONLY
    ; V3 chooses the conversion verb only after scanning the sentence.
    ; A subsequent real verb takes priority; unknown words before that
    ; real verb must not set UNRECWRD.
    ldx ddb_version
    cpx #3
    beq @noun_slot
.endif
    ; Original V2 stores conversion nouns in both Verb and Noun 1.
    sta flags + 34
    sta current_noun
    jmp @verb
@noun_slot:
    ldx #34
    lda flags + 34
    cmp #$FF
    beq @first_slot
.if DAAD_LANGUAGE_PROFILE = DAAD_LANGUAGE_ENGLISH
    cmp candidate_word ; English compound-noun synonyms occupy one noun slot.
    jeq @next_token
.endif
    ldx #44
    bne @first_slot
@adjective:
.if DAAD_LANGUAGE_PROFILE = DAAD_LANGUAGE_SPANISH
    ; Spanish adjectives qualify the preceding noun, not the first empty
    ; adjective slot. No noun yet means there is nothing to qualify.
    lda flags + 44
    cmp #$FF
    bne @second_adjective
    lda flags + 34
    cmp #$FF
    jeq @next_token
    ldx #35
    jmp @first_slot
@second_adjective:
    ldx #45
    jmp @first_slot
.else
    ; English keeps an adjective before Noun 1 in Adjective 1; adjectives
    ; after that noun belong to Adjective 2 (including EXCEPT targets).
    lda flags + 34
    cmp #$FF
    bne @english_second_adjective
    ldx #35
    lda flags + 35
    cmp #$FF
    beq @first_slot
.if DAAD_V3_TEXT_ONLY
    lda ddb_version
    cmp #3
    jeq @next_token ; A second pre-noun adjective is ignored in Spectrum V3.
.endif
@english_second_adjective:
    ldx #45
    jmp @first_slot
.endif
@pronoun:
    ldx #0
    lda flags + 34
    cmp #$FF
    beq @pronoun_slot
.if DAAD_LANGUAGE_PROFILE = DAAD_LANGUAGE_ENGLISH
    cmp flags + 46
    jeq @next_token
.endif
    ldx #10
@pronoun_slot:
    lda flags + 34,x
    cmp #$FF
    jne @next_token
    lda flags + 46
    sta flags + 34,x
    lda flags + 47
    sta flags + 35,x
    lda flags + 34
    sta current_noun
    jmp @next_token
@preposition:
    lda ddb_version
    cmp #3
    bne @set_preposition
    lda flags + 34
    cmp #$FF
    bne @set_preposition
    lda flags + 53
    ora #16 ; V3 records a preposition before Noun 1.
    sta flags + 53
@set_preposition:
    ldx #43
    bne @first_slot
@adverb:
    ldx #36
@first_slot:
    lda flags, x
    cmp #$FF
    jne @next_token
    lda candidate_word
    sta flags, x
    cpx #33
    bne @cache_noun
    sta current_verb
.if DAAD_LANGUAGE_PROFILE = DAAD_LANGUAGE_SPANISH
    jsr spanish_apply_enclitic
.endif
@cache_noun:
    cpx #34
    bne @continue
    sta current_noun
@continue:
    jmp @next_token
@conjunction:
    ; Retain the cursor at the next clause for a later DDB-driven PARSE 0.
    ; Skip the separator and spaces, but never create an empty queued phrase.
    ldx input_cursor
@skip_clause_spaces:
    lda input_literal_mode
    beq @clause_character
    cpx input_literal_end
    beq @no_queued_clause
@clause_character:
    lda input_line, x
    beq @no_queued_clause
    cmp #' '
    bne @queued_clause
    inx
    bne @skip_clause_spaces
@queued_clause:
    stx input_cursor
    lda #1
    sta input_pending
    jmp @finished
@no_queued_clause:
    lda #0
    sta input_pending
    jmp @finished
@literal:
    ; Main parsing excludes the quoted phrase from its own logical sentence.
    ; Offsets share the 127-character input buffer; no second line is needed.
    lda input_literal_cursor
    bne @invalid_literal ; There is only one secondary stream per main LS.
    inx
    stx input_literal_cursor
@find_literal_end:
    lda input_line, x
    beq @invalid_literal
    cmp #'"'
    beq @literal_end
    inx
    bne @find_literal_end
@invalid_literal:
    lda #0
    sta input_literal_cursor
    jmp @no_sentence
@literal_end:
    stx input_literal_end
    inx
    stx input_cursor
    jmp @next_token
@finished:
    lda current_verb
    cmp #$FF
    bne @sentence
    lda current_noun
    cmp #$FF
    beq @no_sentence
.if DAAD_V3_TEXT_ONLY
    ldx ddb_version
    cpx #3
    bne :+
    cmp #20
    bcs :+
    sta current_verb
    sta flags + 33
    jmp @sentence
:
.endif
    ; Only conjunction-linked phrases inherit a verb. Their pronoun remains
    ; the noun of the last explicitly supplied verb, not each item in a list.
    lda input_clause_verb
    sta current_verb
    sta flags + 33
    clc
    rts
@sentence:
    sta input_clause_verb
    ; Section 4.5 pronoun flags retain the most recent non-proper Noun 1.
    lda current_noun
    cmp #$FF
    beq @sentence_ready
    cmp #50
    bcc @sentence_ready
    sta flags + 46
    lda flags + 35
    sta flags + 47
@sentence_ready:
    clc
    rts
@no_sentence:
    sec
    rts

; C set for a vocabulary character, clear for punctuation. SPACE, quotes and
; the terminator are handled separately by the scanner. The real Spanish V2
; parser also treats glyph codes 21..31 as letters.
input_word_character:
    cmp #'0'
    bcc @special
    cmp #'9'+1
    bcc @word
    cmp #'A'
    bcc @separator
    cmp #'Z'+1
    bcc @word
@separator:
    clc
    rts
@special:
.if DAAD_LANGUAGE_PROFILE = DAAD_LANGUAGE_SPANISH
    cmp #21
    bcc @separator
    cmp #32
    bcc @word
.endif
    clc
    rts
@word:
    sec
    rts

.if DAAD_LANGUAGE_PROFILE = DAAD_LANGUAGE_SPANISH
; Resolve HABLAR from this database's vocabulary. The Spanish suffix rule
; would otherwise mistake HABLA's final "LA" for an enclitic pronoun.
cache_spanish_hablar_id:
    ldx #4
@word:
    lda @hablar,x
    sta input_word,x
    dex
    bpl @word
    jsr find_word
    bcs @missing
    cmp #0
    bne @missing
    lda candidate_word
    sta spanish_hablar_id
    rts
@missing:
    lda #$FF
    sta spanish_hablar_id
    rts
@hablar:
    .byte "HABLA"

; A Spanish verb ending in -LO/-LA/-LOS/-LAS supplies an implicit pronoun.
; Insert its stored referent before later explicit nouns, matching the
; Spanish sentence-slot behavior. HABLAR is exempt by its vocabulary ID.
spanish_apply_enclitic:
    lda current_verb
    cmp spanish_hablar_id
    beq @done
    ; V3 suppresses enclitics for verbs 240..254 when Flag 53 bit 2 is set.
    cmp #240
    bcc @check_suffix
    lda ddb_version
    cmp #3
    bne @check_suffix
    lda flags + 53
    and #4
    bne @done
@check_suffix:
    lda input_cursor
    sec
    sbc input_token_start
    cmp #3
    bcc @done
    tay

    ldx input_cursor
    dex
    lda input_line, x
    cmp #'S'
    bne @suffix_vowel
    ; A plural suffix also needs at least one preceding verb character.
    cpy #4
    bcc @done
    dex
    lda input_line, x
@suffix_vowel:
    cmp #'O'
    beq @check_two_letter_l
    cmp #'A'
    bne @done
@check_two_letter_l:
    dex
    lda input_line, x
    cmp #'L'
    bne @done
@inject_pronoun:
    lda flags + 46
    cmp #$FF
    beq @done
    sta flags + 34
    sta current_noun
    lda flags + 47
    sta flags + 35
@done:
    ldx #33 ; This routine is called only after storing the verb slot.
    rts
.endif

; Return vocabulary type in A and ID in candidate_word, C clear on match.
find_word:
    lda vocabulary_lo
    sta vocabulary_cursor_lo
    lda vocabulary_hi
    sta vocabulary_cursor_hi

@next_word:
    lda vocabulary_cursor_lo
    sta read_offset_lo
    lda vocabulary_cursor_hi
    sta read_offset_hi
    SAFE_READ_BYTE
    beq @not_found

    lda #0
    sta vocabulary_char_index
@compare_char:
    SAFE_READ_BYTE
    eor #$FF
    ldx vocabulary_char_index
    cmp input_word, x
    bne @skip_word
    inc vocabulary_char_index
    lda vocabulary_char_index
    cmp #5
    beq @match
    jsr advance_read_offset
    jmp @compare_char
@match:
    jsr read_next_required_byte
    sta candidate_word
    jsr read_next_required_byte
    clc
    rts

@skip_word:
    clc
    lda vocabulary_cursor_lo
    adc #7
    sta vocabulary_cursor_lo
    lda vocabulary_cursor_hi
    adc #0
    sta vocabulary_cursor_hi
    jmp @next_word

@not_found:
    sec
    rts

run_process_zero:
    lda #0
    jmp start_root_process

start_root_process:
    sta current_process
    lda #0
    sta process_succeeded
initialize_root_process:
    lda #0
    sta process_depth
    ldx #0
    lda current_process
    sta process_stack, x
    lda #0
    sta process_stack + 1, x
    sta process_stack + 2, x
    jsr clear_process_frame_tail
    jmp enter_current_process

clear_process_frame_tail:
    lda #$FF
    sta process_stack + 3, x
    sta process_stack + 4, x
    sta process_stack + 5, x
    lda #0
    sta process_stack + 6, x
    sta process_stack + 7, x
    rts

enter_current_process:
    jsr get_process_bounds
    jcs data_error
    lda process_start_lo
    sta entry_cursor_lo
    lda process_start_hi
    sta entry_cursor_hi

next_entry:
    ; Entries are four bytes; a short trailing zero marks the process end.
    lda entry_cursor_hi
    cmp process_end_hi
    bcc @has_room
    jne @process_finished
    lda entry_cursor_lo
    cmp process_end_lo
    jcs @process_finished
@has_room:
    lda process_end_lo
    sec
    sbc entry_cursor_lo
    sta entry_remaining_lo
    lda process_end_hi
    sbc entry_cursor_hi
    sta entry_remaining_hi
    lda entry_remaining_hi
    bne @entry_record
    lda entry_remaining_lo
    cmp #4
    bcc @process_finished

@entry_record:
    lda entry_cursor_lo
    sta entry_next_lo
    lda entry_cursor_hi
    sta entry_next_hi
    clc
    lda entry_next_lo
    adc #4
    sta entry_next_lo
    lda entry_next_hi
    adc #0
    sta entry_next_hi

    lda entry_cursor_lo
    sta read_offset_lo
    lda entry_cursor_hi
    sta read_offset_hi
    SAFE_READ_BYTE
    sta entry_verb

    jsr read_next_required_byte
    sta entry_noun

    jsr advance_read_offset
    SAFE_READ_WORD
    jsr pointer_to_file_offset
    lda pointer_offset_lo
    sta condact_cursor_lo
    lda pointer_offset_hi
    sta condact_cursor_hi

    lda entry_verb
    cmp #$FF
    beq @verb_matches
    cmp current_verb
    bne @skip_entry
@verb_matches:
    lda entry_noun
    cmp #$FF
    beq @entry_matches
    cmp current_noun
    beq @entry_matches

@skip_entry:
    jmp next_process_entry

@process_finished:
    jsr continue_doall
    bcc @resume_doall
    jmp return_current_process
@resume_doall:
    jmp execute_condacts

@entry_matches:
    jmp execute_condacts

execute_condacts:
    lda condact_cursor_lo
    sta read_offset_lo
    lda condact_cursor_hi
    sta read_offset_hi
    SAFE_READ_BYTE
    sta raw_opcode
    inc condact_cursor_lo
    bne :+
    inc condact_cursor_hi
:
    lda raw_opcode
    cmp #$FF
    jeq next_process_entry
    and #$7F
    sta current_opcode
    lda raw_opcode
    and #$80
    sta current_indirect

    lda current_opcode
    and #3
    tax
    lda current_opcode
    lsr a
    lsr a
    tay
    lda condact_parameter_counts, y
    cpx #0
    beq @count_ready
@count_shift:
    lsr a
    lsr a
    dex
    bne @count_shift
@count_ready:
    and #3
    sta parameter_count
    lda #0
    sta parameter_one
    sta parameter_two
    lda parameter_count
    beq @parameters_ready
    jsr read_stream_byte
    bcs @data_error
    sta parameter_one
    lda parameter_count
    cmp #2
    bne @apply_indirect
    jsr read_stream_byte
    bcs @data_error
    sta parameter_two
@apply_indirect:
    lda current_indirect
    beq @parameters_ready
    ldx parameter_one
    lda flags, x
    sta parameter_one
@parameters_ready:
@dispatch_actions:
    lda current_opcode
    asl a
    tax
    lda condact_dispatch_targets, x
    sta @dispatch + 1
    lda condact_dispatch_targets + 1, x
    ; Handler addresses are below &4000. Bit 14 sets ISDONE, bit 15 drains
    ; text first. Conditions share this table rather than a second dispatcher.
    pha
.if DAAD_BPLUS128
    and #$3F
    ora #$80
.else
    and #$3F
.endif
    sta @dispatch + 2
    pla
    pha
    and #$40
    beq @status_ready
    lda #1
    sta process_succeeded
@status_ready:
    pla
    bpl @dispatch
    jsr finish_text_output
@dispatch:
    jmp $FFFF
@data_error:
    jmp data_error

next_process_entry:
@next_entry:
    lda entry_next_lo
    sta entry_cursor_lo
    lda entry_next_hi
    sta entry_cursor_hi
    jmp next_entry

condact_process:
    lda parameter_one
    sta called_process
    lda process_depth
    cmp #MAX_PROCESS_CALLS
    jcs process_overflow

    ; Save the caller's continuation in the documented eight-byte frame.
    lda process_depth
    asl a
    asl a
    asl a
    tax
    lda current_process
    sta process_stack, x
    lda condact_cursor_lo
    sta process_stack + 1, x
    lda condact_cursor_hi
    sta process_stack + 2, x
    jsr clear_process_frame_tail

    ; The separate two-byte cursor preserves the caller's next entry record.
    lda process_depth
    asl a
    tax
    lda entry_next_lo
    sta process_entry_next, x
    lda entry_next_hi
    sta process_entry_next + 1, x

    inc process_depth
    lda process_depth
    asl a
    asl a
    asl a
    tax
    lda called_process
    sta process_stack, x
    lda #0
    sta process_stack + 1, x
    sta process_stack + 2, x
    jsr clear_process_frame_tail
    lda called_process
    sta current_process
    lda #0
    sta process_succeeded
    jmp enter_current_process

condact_message:
    lda parameter_one
    sta message_index
    jsr print_ddb_message
    bcs message_data_error
    jmp execute_condacts

; PRINT reads one unsigned flag; DPRINT reads a little-endian flag pair.
; Both share decimal conversion without padding or an added newline.
; Reuse reader/condition scratch: no DDB reads occur during conversion.
; The manual leaves DPRINT 255 undefined; valid pairs start at 0..254.
condact_print:
    ldx parameter_one
    lda #0
    beq print_flag_decimal ; PRINT must not read an adjacent flag.

condact_dprint:
    ldx parameter_one
    lda flags + 1, x
print_flag_decimal:
    sta word_hi
    lda flags, x
    sta word_lo
    ldx #0
    stx condition_compare ; No nonzero digit has been printed yet.
@place:
    lda #'0'
    sta condition_value
@subtract:
    sec
    lda word_lo
    sbc decimal_powers_lo, x
    tay
    lda word_hi
    sbc decimal_powers_hi, x
    bcc @digit_ready
    sta word_hi
    sty word_lo
    inc condition_value
    jmp @subtract
@digit_ready:
    lda condition_value
    cmp #'0'
    bne @emit
    lda condition_compare
    bne @emit
    cpx #4 ; Even zero must emit its final units digit.
    bne @next_place
@emit:
    lda #1
    sta condition_compare
    lda condition_value
    jsr emit_ddb_character
@next_place:
    inx
    cpx #5
    bne @place
    jmp execute_condacts

message_data_error:
    jmp data_error

condact_mes:
    lda #1
    sta text_no_final_newline
    lda parameter_one
    sta message_index
    jsr print_ddb_message
finish_mes:
    php
    lda #0
    sta text_no_final_newline
    plp
    bcs message_data_error
    jmp execute_condacts

condact_system_message:
    lda #1
    sta text_no_final_newline
    lda parameter_one
    sta message_index
    jsr print_ddb_system_message
    jmp finish_mes

.if DAAD_V3_TEXT_ONLY
.include "master128_xmes.inc"
.endif

condact_done:
    jsr continue_doall
    bcc @continue
    lda #1
    sta process_succeeded
    jmp return_process_with_result
@continue:
    jmp execute_condacts

; Failed object actions perform NEWTEXT before DONE. Clear only the queued
; input marker: active DOALL belongs to DONE unless its count-limit path
; explicitly cancelled it.
object_action_failed:
    lda #0
    sta input_pending
    jmp condact_done

; Object actions share their message tails so each operation only selects the
; system-message index and the success/failure continuation.
object_action_print_success:
    sta message_index
    jsr print_object_system_message
    bcs object_message_data_error
    jmp execute_condacts

object_action_print_failure:
    sta message_index
    jsr print_object_system_message
    bcs object_message_data_error
    jmp object_action_failed

object_message_data_error:
    jmp data_error

condact_ok:
    lda ddb_version
    cmp #1
    beq :+
    lda #1
    sta text_no_final_newline
:
    lda #15
    sta message_index
    jsr print_ddb_system_message
    php
    lda #0
    sta text_no_final_newline
    plp
    bcs object_message_data_error
    jmp condact_done

condact_quit:
    lda #30
    ldx #12
    jsr read_system_confirmation
    bcs object_message_data_error
    lda condition_value
    jeq next_process_entry
    lda ddb_version
    cmp #1
    beq :+
    lda #1
    sta process_succeeded
:
    jmp execute_condacts

condact_end:
    lda #0
    sta doall_active
    sta input_pending
    sta input_literal_cursor
    sta process_depth
    lda #31
    ldx #13
    jsr read_system_confirmation
    bcs object_message_data_error
    lda condition_value
    jne abort_to_basic ; END exits only for the game's negative initial.
    lda ddb_version
    cmp #1
    beq restart_whole_game
    ; Original Spectrum V2/V3 re-enter Process 0, not cold initialization.
    ; Keep game flags, objects, windows, maps and the RAM snapshot intact.
    ldx entry_stack_pointer
    txs
    lda #0
    sta flags + 38
    ; BBC presentation policy: pictures share the physical text palette.
    ; Restore mappings, not logical window pens or any loaded/game state.
    jsr restore_default_palette
    jsr run_process_zero
    jmp abort_to_basic

condact_exit:
    lda parameter_one
    jeq abort_to_basic
restart_whole_game:
    ; Drop the old native root return address as well as virtual PROCESS
    ; frames. Repeated END/EXIT restarts must not grow the 6502 stack.
.if DAAD_V3_RASTER
.if DAAD_BPLUS128 = 0
    jsr raster_restore_split_irq
.endif
.endif
    ldx entry_stack_pointer
    txs
    jmp initialize_game

; A = response-initial system message (30/31), X = prompt (12/13).
; Return condition_value = first answer word matches that initial, C clear.
read_system_confirmation:
    sta message_index
    txa
    pha
    jsr get_system_message_cursor
    bcs @bad_pop
    jsr read_confirmation_initial
    bcs @bad_pop
    sta confirmation_letter
    pla
    sta message_index
@prompt:
    lda #0
    sta input_pending ; The confirmation replaces the remaining input line.
    sta input_literal_cursor
    lda #1
    sta text_no_final_newline
    jsr print_ddb_system_message
    bcs @bad
    lda #0
    sta text_no_final_newline
    jsr emit_ddb_newline
    PRINT_LITERAL prompt_text
    jsr read_command
    bcs @escape
    lda input_overflow
    bne @prompt
    ldx #0
@word:
    lda input_line, x
    ldy ddb_version
    cpy #1
    bne @compare ; V2/V3 compare the actual first character, including space.
    cmp #' '
    bne @compare
    inx
    bne @word
@compare:
    cmp confirmation_letter
    beq @matched
    lda #0
    beq @result
@matched:
    lda #1
@result:
    sta condition_value
    lda #0
    sta confirmation_letter
    clc
    rts
@bad_pop:
    pla
@bad:
    lda #0
    sta confirmation_letter
    sta text_no_final_newline
    sec
    rts
@escape:
    lda #0
    sta confirmation_letter
    jmp abort_to_basic

; Resolve the first decoded byte without printing the response message.
; Tokens use their usual banked high-bit-terminated representation.
read_confirmation_initial:
    jsr read_text_cursor_byte
    bcs @bad
    cmp #$F5
    beq @bad
    eor #$FF
    cmp #127
    bcc @normalize
    sec
    sbc #127
    sta wanted_token
    lda compressed_text_lo
    ora compressed_text_hi
    beq @bad
    jsr initialize_token_cursor
@token:
    jsr read_token_cursor_byte
    bcs @bad
    sta token_character
    inc token_cursor_lo
    bne :+
    inc token_cursor_hi
:
    lda token_index
    cmp wanted_token
    beq @initial
    lda token_character
    bpl @token
    inc token_index
    lda token_index
    cmp #129
    bcc @token
@bad:
    sec
    rts
@initial:
    lda token_character
    and #$7F
@normalize:
    ldx ddb_version
    cpx #1
    bne @ready ; V2/V3 compare SM30/31's byte without uppercasing.
    cmp #'a'
    bcc @ready
    cmp #'z'+1
    bcs @ready
    sec
    sbc #32
@ready:
    cmp #0
    beq @bad
    clc
    rts

condact_notdone:
    jsr continue_doall
    bcc @continue
    lda #0
    sta process_succeeded
    jmp return_process_with_result
@continue:
    jmp execute_condacts

condact_redo:
    jmp enter_current_process

condact_restart:
    lda #0
    sta doall_active
    sta input_pending
    sta input_literal_cursor
    sta current_process
    lda #1
    sta process_succeeded
    jmp initialize_root_process

; PARSE continues this entry on failure, but skips to the next entry when a
; logical sentence is found. Prompting belongs here, never in a host turn loop.
condact_parse:
    lda #0
    sta process_succeeded
    lda parameter_one
    bne @secondary
    sta input_literal_mode
    sta input_literal_cursor ; Each main LS owns only its own quoted reply.
    lda #$FF
    sta input_literal_verb
    lda input_pending
    bne @parse_queued
    lda #$FF
    sta input_clause_verb
    jsr print_input_prompt
    jcs data_error
    jsr emit_ddb_newline
    PRINT_LITERAL prompt_text
    jsr read_command
    jcs abort_to_basic
    lda flags + 49
    bmi @no_sentence ; A timed-out line is not parsed, even if it has words.
    lda #0
    sta input_cursor
@parse_queued:
    lda #0
    sta input_pending
    jsr clear_sentence
    jsr parse_command
    lda input_pending
    sta input_saved_pending
    bcs @no_sentence
@sentence_found:
    lda ddb_version
    cmp #3
    bne :+
    lda #1
    sta process_succeeded
:
    jmp next_process_entry
@secondary:
    lda input_literal_cursor
    beq @no_sentence ; No quoted phrase: preserve the previous LS, no prompt.
    ldx input_cursor
    stx input_main_cursor
    sta input_cursor
    lda input_saved_pending
    pha
    lda input_clause_verb
    pha
    lda input_literal_verb
    sta input_clause_verb
    lda #0
    sta input_pending
    lda #1
    sta input_literal_mode
    jsr clear_sentence
    jsr parse_command
    lda #0
    ldx input_pending
    beq @literal_consumed
    lda input_cursor
@literal_consumed:
    sta input_literal_cursor
    lda input_main_cursor
    sta input_cursor
    lda #0
    sta input_literal_mode
    lda input_clause_verb
    sta input_literal_verb
    pla
    sta input_clause_verb
    pla ; PLA preserves carry: retain parse_command's success/failure.
    sta input_pending
    bcs @no_sentence
    jmp @sentence_found
@no_sentence:
    jmp execute_condacts

clear_sentence:
    lda #$FF
    sta current_verb
    sta current_noun
    sta flags + 33
    sta flags + 34
    sta flags + 35
    sta flags + 36
    sta flags + 43
    sta flags + 44
    sta flags + 45
    lda ddb_version
    cmp #3
    bne @ready
    lda flags + 53
    and #$CF ; Clear V3 PREPFIRST and UNRECWRD for the new sentence.
    sta flags + 53
@ready:
    rts

; Flag 42 is an arbitrary system-message number; zero chooses SM2..SM5.
; Keep the separate BBC input marker/cursor after the message and newline.
print_input_prompt:
    lda flags + 42
    bne @selected
    jsr random_byte
    and #3
    clc
    adc #2
@selected:
    sta message_index
    lda #1
    sta text_no_final_newline
    jsr print_ddb_system_message
    php
    lda #0
    sta text_no_final_newline
    plp
    rts

; One private stream shared by prompts, RANDOM and CHANCE. Seed lazily once
; per full initialization, not on warm RESTART or RAMLOAD. Zero means unseeded.
random_byte:
    lda prompt_random_state
    bne @advance
    ; Read the MOS centisecond clock once, reusing the OSWORD scratch block.
    lda #1
    jsr call_primary_osword
    lda osword_control
    eor osword_control + 1
    eor osword_control + 2
    eor osword_control + 3
    eor osword_control + 4
    ora #1
@advance:
    asl a
    bcc :+
    eor #$1D ; Nonzero, maximal-period eight-bit LFSR.
:
    sta prompt_random_state
    rts

; The nonzero LFSR visits 1..255. Reject 201..255, then fold 1..200:
; every result 1..100 has exactly two preimages, unlike naive modulo 100.
random_percent:
    jsr random_byte
    cmp #201
    bcs random_percent
    cmp #101
    bcc :+
    sbc #100 ; CMP already set carry.
:
    rts

condact_random:
    jsr random_percent
    ldx parameter_one
    jmp store_flag_x

condact_chance:
    jsr random_percent
    cmp parameter_one
    jcc execute_condacts
    jeq execute_condacts
    jmp next_process_entry

; RESET restores banked start positions without SETCO or process initialization.
condact_reset:
    jsr restore_initial_objects
    jmp execute_condacts

; Compatibility bulk action: no per-object checks, SETCO changes or messages.
condact_dropall:
    ldx #0
@object:
    cpx object_count
    beq @finished
    lda objects, x
    cmp #253
    beq @drop
    cmp #254
    bne @next
@drop:
    lda current_location
    sta objects, x
@next:
    inx
    bne @object
@finished:
    lda #0
    sta flags + 1
    jmp execute_condacts

; One snapshot stores flags and actual object locations, not VM continuations,
; input text, graphics, or the banked database. It survives warm game restarts.
condact_ramsave:
    ldx #0
@flags:
    lda flags, x
    sta ram_saved_flags, x
    inx
    bne @flags
    ldx #0
@objects:
    cpx object_count
    beq @saved
    lda objects, x
    sta ram_saved_objects, x
    inx
    bne @objects
@saved:
    lda #1
    sta ram_snapshot_valid
    jmp execute_condacts

; Modal filenames are independent of PARSE (including its queued clauses).
; MOS edits a private line; validate the whole reply, never truncate it.
read_save_filename:
    jsr select_save_device
    bcs @return
    lda #60
    sta message_index
    jsr print_ddb_system_message
    bcs @return
    jsr finish_text_output
    jsr read_save_line
    bcc read_save_name_value
@return:
    rts

; Private modal input: do not consume or replace the parser's pending clauses.
read_save_line:
    ldx #4
@control:
    lda save_name_control, x
    sta osword_control, x
    dex
    bpl @control
    lda #0
    jsr call_primary_osword
    bcc @return
    lda #126 ; Acknowledge MOS Escape without leaving its condition latched.
    jsr OSBYTE
    sec
@return:
    rts

read_save_name_value:
    tya
    beq @default
    cmp #8
    bcs @bad
    ldx #0
@character:
    lda save_name_input, x
    cmp #'a'
    bcc :+
    cmp #'z'+1
    bcs :+
    and #$DF
:
    cmp #'0'
    bcc @bad
    cmp #'9'+1
    bcc @accepted
    cmp #'A'
    bcc @bad
    cmp #'Z'+1
    bcs @bad
@accepted:
    sta save_filename, x
    inx
    dey
    bne @character
    lda #13
    sta save_filename, x
    jmp prepare_save_metadata
@default:
    ldx #7
@copy:
    lda default_save_filename, x
    sta save_filename, x
    dex
    bpl @copy
    jmp prepare_save_metadata
@bad:
    lda #59
    sta message_index
    jsr print_ddb_system_message
    sec
    rts

; SAVE/LOAD opt: 0 asks using SM62 and SM54/55 initials; 1 tape; 2 disc.
; The opt byte is consumed by the ordinary dispatcher, including indirection.
select_save_device:
    lda #0
    sta save_tape_handle
    lda parameter_one
    cmp #3
    bcs @bad
    tax
    bne @select
    lda #54
    sta message_index
@initial:
    jsr get_system_message_cursor
    bcs @bad
    jsr read_confirmation_initial
    bcs @bad
    and #$DF
    ldx message_index
    sta save_device_letters-54, x
    inc message_index
    lda message_index
    cmp #56
    bne @initial
@ask:
    lda #62
    sta message_index
    jsr print_ddb_system_message
    bcs @bad
    jsr finish_text_output
    jsr read_save_line
    bcs @bad
    tya
    beq @ask
    lda save_name_input
    and #$DF
    ldx #1
    cmp save_device_letters
    beq @chosen
    inx
    cmp save_device_letters+1
    bne @ask
@chosen:
    txa
@select:
    sta save_device
    cmp #1
    bne @disc
    lda #140 ; MOS *TAPE, 1200 baud.
    ldx #0
    jsr OSBYTE
    clc
    rts
@disc:
    lda #143 ; Service &12 selects DFS (filing-system ID 4).
    ldx #$12
    ldy #4
    jsr OSBYTE
    cpx #1 ; X=0 when claimed; Master MOS preserves A across OSBYTE.
    rts
@bad:
    sec
    rts
; Expected catalogue bytes are shared by SAVE's header and LOAD's validation.
prepare_save_metadata:
    ldx #11
@template:
    lda save_metadata_template, x
    sta save_expected_metadata, x
    dex
    bpl @template
    lda ddb_version
    sta save_expected_metadata + 5
    lda location_count
    sta save_expected_metadata + 6
    lda process_count
    sta save_expected_metadata + 7
    lda object_count
    sta save_expected_metadata + 8
    clc
    rts

; DFS retains only 18 bits of each catalogue address. Encode the same version
; and count identity into two positive 16-bit addresses rather than "DAAD"
; as a 32-bit address (which DFS truncates). Payload bytes remain unchanged.
portable_save_metadata:
    lda location_count
    sta save_expected_metadata
    lda process_count
    sta save_expected_metadata+1
    lda ddb_version
    ora #$D0
    sta save_expected_metadata+4
    lda object_count
    sta save_expected_metadata+5
    lda #0
    sta save_expected_metadata+2
    sta save_expected_metadata+3
    sta save_expected_metadata+6
    sta save_expected_metadata+7
    rts

; Trap MOS filing-system BRKs only for this synchronous OSFILE call.
; Restore the caller's stack and BRKV on every path, retaining A on success.
save_osfile:
    sta save_action
    php
    pla
    sta save_status
    sei
    ldx $0202
    stx save_brkv
    ldx $0203
    stx save_brkv + 1
    ldx #<save_file_error
    stx $0202
    ldx #>save_file_error
    stx $0203
    lda save_status
    pha
    plp
    tsx
    stx save_stack
    ldx #<save_control
    ldy #>save_control
    lda save_device
    cmp #1
    beq @tape
    lda save_action
    jsr OSFILE
    jmp @success
@tape:
    jsr save_tape_transfer
@success:
    clc
    bcc restore_save_brkv
save_file_error:
    ldx save_stack
    txs
    lda #126 ; Filing-system Escape errors must not poison the next prompt.
    jsr OSBYTE
    lda save_status
    pha
    plp
    sec
restore_save_brkv:
    php
    pha
    ldy save_tape_handle
    beq @closed
    lda #0
    sta save_tape_handle ; Clear first: a close BRK must never retry forever.
    jsr $FFCE ; OSFIND close, still inside the protected call.
@closed:
    pla
    plp
    php
    sei
    ldx save_brkv
    stx $0202
    ldx save_brkv + 1
    stx $0203
    plp
    rts

; Cassette has no catalogue/verify operations. Use a sequential, bounded
; stream: the same 12 profile/length bytes followed by flags and actual objects.
; Never restore live state until the header, complete payload and EOF pass.
save_tape_transfer:
    lda #>flags
    sta tape_byte_source+2
    lda #>save_staging
    sta tape_byte_destination+2
    ldx #<save_filename
    ldy #>save_filename
    lda save_action
    bne :+
    lda #$80
    .byte $2C ; BIT absolute skips the following LDA immediate.
:
    lda #$40
    jsr $FFCE ; OSFIND
    sta save_tape_handle
    tay
    beq tape_transfer_error
    ldx #0
@header:
    lda save_action
    bne @read_header
    lda save_expected_metadata, x
    jsr $FFD4 ; OSBPUT
    jmp @next_header
@read_header:
    jsr $FFD7 ; OSBGET
    bcs tape_transfer_error
    cmp save_expected_metadata, x
    bne tape_transfer_error
@next_header:
    inx
    cpx #12
    bne @header
    ldx #0
@flags:
    jsr tape_state_byte
    inx
    bne @flags
    inc tape_byte_source+2
    inc tape_byte_destination+2
@objects:
    cpx object_count
    beq @complete
    jsr tape_state_byte
    inx
    bne @objects
@complete:
    lda save_action
    beq @saved
    jsr $FFD7 ; EOF must follow the exact bounded payload.
    bcc tape_transfer_error
@saved:
    lda #1
    rts
tape_state_byte:
    lda save_action
    bne tape_byte_read
tape_byte_source:
    lda flags, x
    jmp $FFD4
tape_byte_read:
    jsr $FFD7
    bcs tape_transfer_error
tape_byte_destination:
    sta save_staging, x
    rts
tape_transfer_error:
    jmp save_file_error ; Unwind nested transfer frames and close the channel.

; SAVE uses a validated leaf name in the current MOS filing-system directory.
; Its data is the contiguous 256-byte flag table plus actual object positions.
; OSFILE catalogue metadata identifies the format and target DDB profile.
condact_save:
    jsr read_save_filename
    jcs save_load_failed
    lda save_device
    cmp #1
    beq @metadata_ready
    jsr portable_save_metadata
@metadata_ready:
    ldx #7
@metadata:
    lda save_expected_metadata, x
    sta save_control + 2, x
    dex
    bpl @metadata
    lda #<flags
    sta save_control + 10
    lda #>flags
    sta save_control + 11
    lda #<objects
    clc
    adc object_count
    sta save_control + 14
    lda #>objects
    adc #0
    sta save_control + 15
    lda #0
    sta save_control + 12
    sta save_control + 13
    sta save_control + 16
    sta save_control + 17
    jsr save_osfile
    jcs save_load_io_error
    jmp execute_condacts

condact_load:
    jsr read_save_filename
    jcs save_load_failed
    lda save_device
    cmp #1
    bne @disc
    lda #$FF
    jsr save_osfile
    jcs save_load_io_error
    jmp @restore
@disc:
    lda #5 ; OSFILE catalogue information; no bytes loaded yet.
    jsr save_osfile
    jcs save_load_io_error
    cmp #1
    bne @invalid
@validate_metadata:
    ldx #11
@metadata:
    lda save_control + 2, x
    cmp save_expected_metadata, x
    bne @legacy_or_portable
    dex
    bpl @metadata
    jmp @verified_metadata
@legacy_or_portable:
    lda save_expected_metadata+2
    beq @invalid ; Already tried the portable form.
    jsr portable_save_metadata
    jmp @validate_metadata
@verified_metadata:

    ; The catalogue length was checked as 256 + object_count, so this load
    ; ends immediately after the actual object positions. DFS has no OSFILE
    ; &FE VERIFY: load to staging, and commit only after the real read succeeds.
    lda #<save_staging
    sta save_control + 2
    lda #>save_staging
    sta save_control + 3
    lda #0
    sta save_control + 4
    sta save_control + 5
    ; Zero selects our explicit destination, not the file's catalogue address.
    sta save_control + 6
    lda #$FF
    jsr save_osfile
    bcs save_load_io_error
    cmp #1
    bne @invalid

    ; Commit only after the whole file was read successfully. The graphics
    ; fill workspace is idle between CondActs and is not part of saved state.
@restore:
    ldx #0
@commit_flags:
    lda save_staging, x
    sta flags, x
    inx
    bne @commit_flags
@commit_objects:
    cpx object_count
    beq @committed
    lda save_staging + 256, x
    sta objects, x
    inx
    bne @commit_objects
@committed:

    jsr refresh_cached_sentence
    lda #0
    sta input_pending
    sta input_literal_cursor
    lda #1
    sta process_succeeded
    PRINT_LITERAL loaded_text
    jmp execute_condacts

@invalid:
    PRINT_LITERAL invalid_save_text
    jmp save_load_failed

save_load_io_error:
    lda #57
    sta message_index
    jsr print_ddb_system_message
save_load_failed:
    lda #0
    sta input_pending
    sta input_literal_cursor
    jmp next_process_entry

condact_ramload:
    lda ram_snapshot_valid
    bne @available
    ; Original Spectrum V2: NEWTEXT, then fail this entry without changing
    ; live ISDONE. Never read uninitialized snapshot storage.
    lda #0
    sta input_pending
    sta input_literal_cursor
    jmp next_process_entry
@available:
    lda #1
    sta process_succeeded
    ldx #0
@flags:
    lda ram_saved_flags, x
    sta flags, x
    cpx parameter_one ; Inclusive limit: 0 copies one byte, 255 all 256.
    beq @objects_start
    inx
    bne @flags
@objects_start:
    ldx #0
@objects:
    cpx object_count
    beq @sentence
    lda ram_saved_objects, x
    sta objects, x
    inx
    bne @objects
@sentence:
    ; Entry matching caches these two flags; other sentence fields and
    ; current_location are read directly from their live flag addresses.
    jsr refresh_cached_sentence
    jmp execute_condacts

refresh_cached_sentence:
    lda flags + 33
    sta current_verb
    lda flags + 34
    sta current_noun
    rts

; Discard the rest of the current user entry. A later PARSE 0 must prompt
; for fresh input instead of executing another type-5-delimited clause.
; Original Spectrum V2 leaves the current quoted stream available to PARSE 1.
condact_newtext:
    lda #0
    sta input_pending
    jmp execute_condacts

; Automatic actions resolve the logical noun to an object, preferring the
; relevant source location before carried/worn/here alternatives.
condact_auto:
    lda current_opcode
    sta auto_opcode
    lda ddb_version
    cmp #1
    bne @require_noun
    lda auto_opcode
    cmp #33
    bcc @require_noun
    cmp #100
    bne @start
@require_noun:
    lda flags + 34
    cmp #255
    jeq @no_resolved_object ; NULLWORD must not select an unnamed object.
@start:
    ; AUTOP/AUTOT's sole operand is the container location, not objno.
    lda parameter_one
    sta parameter_two
    lda #0
    sta auto_pass
@pass:
    lda #0
    sta auto_index
    lda auto_opcode
    cmp #105
    bne @ordinary_pass
    lda auto_pass
    beq @container
    cmp #4
    beq @global_pass
    sec
    sbc #1
    jmp @choose_pass
@ordinary_pass:
    lda auto_pass
    cmp #3
    bne @choose_pass
@global_pass:
    lda #255
    bne @location
@choose_pass:
    cmp #0
    beq @first
    cmp #1
    beq @second
    lda auto_opcode
    cmp #31
    beq @worn
    jmp @here
@first:
    lda auto_opcode
    cmp #31
    beq @here
    cmp #34
    beq @worn
    jmp @carried
@second:
    lda auto_opcode
    cmp #31
    beq @carried
    cmp #34
    beq @carried
@worn:
    lda #253
    bne @location
@carried:
    lda #254
    bne @location
@here:
    lda current_location
    jmp @location
@container:
    lda parameter_two
    cmp #255
    beq @here
@location:
    sta auto_location
@object:
    lda auto_index
    cmp object_count
    bcs @next_pass
    tax
    lda auto_location
    cmp #255
    beq @match_name
    lda objects, x
    cmp auto_location
    bne @next_object
@match_name:
    lda auto_index
    jsr read_object_names
    lda word_lo
    cmp flags + 34
    bne @next_object
    lda flags + 35
    cmp #255
    jeq @found
    cmp word_hi
    jeq @found
@next_object:
    inc auto_index
    jmp @object
@next_pass:
    inc auto_pass
    ldx #3
    lda auto_opcode
    cmp #105
    bne @other_passes
    lda ddb_version
    cmp #1
    bne @five_passes
    inx
    bne @pass_limit
@five_passes:
    inx
    inx
    bne @pass_limit
@other_passes:
    cmp #31
    beq @four_passes
    cmp #32
    beq @four_passes
    cmp #100
    beq @four_passes
    lda ddb_version
    cmp #1
    beq @pass_limit
    lda auto_opcode
    cmp #33
    beq @four_passes
    cmp #34
    beq @four_passes
    cmp #104
    bne @pass_limit
@four_passes:
    inx
@pass_limit:
    stx auto_location
    lda auto_pass
    cmp auto_location
    jcc @pass
    lda auto_opcode
    cmp #100
    beq @null_reference
    lda ddb_version
    cmp #1
    bne @no_resolved_object
    lda auto_opcode
    cmp #33
    bcs @ordinary_missing
    jmp @no_resolved_object
@no_resolved_object:
    lda auto_opcode
    cmp #100
    beq @null_reference
    lda #255
    jsr select_current_object
    lda flags + 34
    cmp #255
    beq @ordinary_missing
    lda #8 ; Known noun/adjective, but no matching object anywhere.
    sta message_index
    jmp @print_missing
@null_reference:
    lda #255
    jmp select_and_continue
@ordinary_missing:
    lda #28
    ldx auto_opcode
    cpx #31
    bne :+
    lda #26
:
    cpx #34
    bne :+
    lda ddb_version
    cmp #1
    beq :+
    lda #23
:
    cpx #105
    bne :+
    lda #52
:
    sta message_index
    lda auto_opcode
    cmp #105
    beq @missing_container_object
@print_missing:
    lda #128 ; Automatic fallback messages are deliberately literal.
    sta object_message_substitute
    jsr print_ddb_system_message
    lda #0
    sta object_message_substitute
    bcs @data_error
    jmp object_action_failed
@missing_container_object:
    lda parameter_two
    cmp #255
    bne :+
    lda current_location
:
    sta placed_object_position
    jsr print_container_system_message
    bcs @data_error
    jmp object_action_failed
@data_error:
    jmp data_error
@found:
    lda auto_index
    sta parameter_one
    lda auto_opcode
    cmp #100
    jeq condact_setco
    cmp #105
    beq @act_on_object
    lda auto_pass
    cmp #3
    bne @act_on_object
    lda auto_index
    jsr select_current_object
    ; A remote match becomes the reference but is not acted on by AUTO G/D/W/R/P.
    jmp @ordinary_missing
@act_on_object:
    lda auto_opcode
    cmp #31
    jeq condact_get
    cmp #32
    jeq condact_drop
    cmp #33
    jeq condact_wear
    cmp #34
    jeq condact_remove
    cmp #104
    jeq condact_putin
    jmp condact_takeout

condact_description:
    lda parameter_one            ; DESC takes a literal location number.
    sta location_index
    lda #1
    sta text_no_final_newline
    jsr print_ddb_location
    php
    lda #0
    sta text_no_final_newline
    plp
    jcs data_error
    jmp execute_condacts

condact_goto:
    lda parameter_one
    cmp #$FF
    beq @done
    cmp location_count
    jcs data_error
    sta current_location
@done:
    jmp execute_condacts

; ABILITY changes limits, not existing inventory or carried-object count.
; The shared decoder has already resolved first-operand indirection.
condact_ability:
    lda parameter_one
    sta flags + 37
    lda parameter_two
    sta flags + 52
    jmp execute_condacts

condact_set:
    ldx parameter_one
    lda parameter_two
    jmp store_flag_x

; V2+ SETAT edits the standard flag bank for every database version.
condact_setat:
    jsr prepare_attribute_flag_mask
    lda parameter_two
    and #3 ; Reference V3 selector: 0 clear, 1 set, 2/3 toggle.
    beq @clear
    cmp #1
    beq @set
    lda flags, x
    eor condition_value
    jmp @store
@clear:
    lda condition_value
    eor #$FF
    and flags, x
    jmp @store
@set:
    lda flags, x
    ora condition_value
@store:
    jmp general_flag_store

condact_set_flag:
    ldx parameter_one
    lda #$FF
    jmp general_flag_store

; SYNONYM replaces the active logical-sentence verb/noun. NULLWORD leaves
; that field untouched, and entry matching must immediately see either edit.
condact_synonym:
    ldx ddb_version
    cpx #3
    beq @verb
    lda #1
    sta process_succeeded
@verb:
    lda parameter_one
    cmp #$FF
    beq @noun
    sta flags + 33
    sta current_verb
@noun:
    lda parameter_two
    cmp #$FF
    beq @done
    sta flags + 34
    sta current_noun
@done:
    jmp execute_condacts

condact_clear:
    ldx parameter_one
    lda #0
    jmp general_flag_store

; The first flag is the source; the second is the destination. Read both
; before writing, including ADD f f / SUB f f. Follow the original binary's
; saturation at the byte bounds.
condact_add:
condact_sub:
    ldx parameter_one
    lda flags,x
    ldx parameter_two
    stx parameter_one
    sta parameter_two

condact_plus:
condact_minus:
    ldx parameter_one
    lda current_opcode
    lsr a ; PLUS/ADD are odd; MINUS/SUB are even.
    lda flags, x
    bcc @subtract
    clc
    adc parameter_two
    bcc arithmetic_store
    lda #$FF
    bcs arithmetic_store
@subtract:
    sec
    sbc parameter_two
    bcs arithmetic_store
    lda #0
arithmetic_store:
    jmp store_flag_x

condact_newline:
    lda #13
    bne emit_condact_character

condact_space:
    lda #' '
emit_condact_character:
    jsr emit_ddb_character
    jmp execute_condacts

condact_listobj:
    lda current_location
    sta list_location
    lda #1
    sta list_room
    jmp list_objects

condact_listat:
    lda parameter_one
    cmp #255
    bne :+
    lda current_location
:
    sta list_location
    lda #0
    sta list_room
list_objects:
    lda flags + 51
    sta list_saved_object
    lda flags + 53
    and #$7F
    sta flags + 53
    ; Count first so the last separator can use SM47 rather than SM46.
    ldx #0
    stx list_count
    stx list_index
@count:
    cpx object_count
    beq @counted
    lda objects, x
    cmp list_location
    bne :+
    inc list_count
:
    inx
    bne @count
@counted:
    lda list_count
    jeq @empty
    lda flags + 53
    and #$40
    sta text_no_final_newline
    lda list_room
    beq @next
    lda #1
    jsr list_system_message
@next:
    lda list_index
    tax
    lda objects, x
    cmp list_location
    bne @skip
@print:
    lda list_index
    sta flags + 51
    lda #1
    sta object_preserve_article
    lda text_no_final_newline
    beq :+
    lda #1
:
    sta list_description_mode
    jsr print_current_object_description
    jcs data_error
    lda #0
    sta object_preserve_article
    sta object_message_skip_period
    sta list_description_mode
    lda text_no_final_newline
    bne @continuous
    jsr emit_ddb_newline
@continuous:
    dec list_count
    beq @end
    lda text_no_final_newline
    beq @skip
    lda #46
    ldx list_count
    cpx #1
    bne :+
    lda #47
:
    jsr list_system_message
@skip:
    inc list_index
    jmp @next
@end:
    lda text_no_final_newline
    beq :+
    lda #48
    jsr list_system_message
:
    lda #0
    sta text_no_final_newline
    lda list_saved_object
    sta flags + 51
    lda flags + 53
    ora #$80
    sta flags + 53
    jmp execute_condacts
@empty:
    lda list_room
    jne execute_condacts
.if DAAD_V3_TEXT_ONLY
    ; The Spectrum V3 LISTAT emits SM53 verbatim, even in vertical mode.
    ; Keep the frozen V2+ binary and older database paths unchanged.
    lda ddb_version
    cmp #3
    bne :+
    lda #$40
    sta text_no_final_newline
:
.endif
    lda #53
    jsr list_system_message
.if DAAD_V3_TEXT_ONLY
    lda #0
    sta text_no_final_newline
.endif
    jmp execute_condacts

; Continuous headings/separators/endings are raw DDB text: SM48 owns the
; punctuation and any newline. Vertical and empty lists retain their newline.
list_system_message:
    sta message_index
    jsr print_ddb_system_message
    jcs data_error
    rts

condact_noop:
    jmp execute_condacts

.if DAAD_V3_TEXT_ONLY
; V3 INDIR patches the second argument of the following two-operand
; instruction in the live DDB. The parameter decoder has already resolved
; INDIR's own first-operand indirection, so parameter_one is the source flag.
condact_indir:
    lda ddb_version
    cmp #3
    jeq @v3
    jmp invalid_condact
@v3:
    ldx parameter_one
    lda flags, x
    sta indir_patch_value

    ; condact_cursor points at the next opcode; its second operand is +2.
    clc
    lda condact_cursor_lo
    adc #2
    sta read_offset_lo
    lda condact_cursor_hi
    adc #0
    sta read_offset_hi

    ; Refuse to patch beyond the DDB, even if another mapped asset follows.
    lda read_offset_hi
    cmp ddb_map + 2
    jcc @offset_valid
    jne data_error
    lda read_offset_lo
    cmp ddb_map + 1
    jcs data_error
@offset_valid:
    ; Force a cache fill so extent_bank/side_address identify the exact byte.
    lda #0
    sta read_cache_valid
    jsr read_file_byte
    jcs data_error

    ; OSWORD &42 operation &80 copies this byte into the mapped sideways RAM.
.if DAAD_BPLUS128
    jsr bplus_write_bank_byte
.else
    lda #$80
    sta osword_control
    lda #<indir_patch_value
    sta osword_control + 1
    lda #>indir_patch_value
    sta osword_control + 2
    lda #0
    sta osword_control + 3
    sta osword_control + 4
    sta osword_control + 6
    lda #1
    sta osword_control + 5
    lda extent_bank
    sta osword_control + 7
    lda side_address_lo
    sta osword_control + 8
    lda side_address_hi
    clc
    adc #$80
    sta osword_control + 9
    lda #$42
    ldx #<osword_control
    ldy #>osword_control
    jsr OSWORD
.endif

    ; Keep the just-filled cache coherent with the destructive DDB write.
    lda indir_patch_value
    sta ddb_read_cache
    lda #1
    sta read_cache_valid
    jmp execute_condacts
.endif

.include "master128_extensions.inc"

.if DAAD_V3_RASTER
condact_raster_gfx:
    lda parameter_two
    cmp #15
    bne @done
    lda parameter_one
.if DAAD_BPLUS128
    bne @done ; B+ has no User VIA; MODE 2 split graphics are unsupported.
    jmp @mode1
.else
    beq @mode1
    cmp #2
    bne @done
    lda raster_split_active
    bne @done
    jsr raster_clear_separator
    jsr raster_install_split_irq
    lda flags + 29
    ora #$40
    sta flags + 29
    lda #1
    sta raster_split_active
    bne @done
.endif
@mode1:
    lda flags + 29
    and #$BF
    sta flags + 29
.if DAAD_BPLUS128 = 0
    jsr raster_restore_split_irq
.endif
@done:
    jmp execute_condacts

condact_picture:
    jsr raster_find_picture
    bcc @found
    lda raster_error
    bne @bad_data
@missing:
    jmp next_process_entry
@bad_data:
    jmp data_error
@found:
    lda #1
    sta buffered_picture_valid
    jmp execute_condacts

condact_display:
    lda flags + 29
    and #$20
    bne @done
    lda buffered_picture_valid
    beq @done
    lda raster_entry_mode
    sec
    sbc #1
    cmp raster_split_active
    bne @done
    lda parameter_one
    beq @draw
    jsr raster_clear_window
    jcs data_error
    jmp @done
@draw:
    jsr raster_display_picture
    jcs data_error
@done:
    jmp execute_condacts
.elseif DAAD_V3_TEXT_ONLY
; No picture directory is present in this baseline.
condact_picture:
    jmp next_process_entry

condact_display:
    jmp execute_condacts
.else
condact_picture:
    lda parameter_one
    sta graphics_target_id
    lda graphics_size_lo
    ora graphics_size_hi
    jeq next_process_entry
    jsr find_graphics_picture
    jcs next_process_entry
    lda #1
    sta buffered_picture_valid
    lda buffered_picture_kind
    jne next_process_entry
    jmp execute_condacts

condact_display:
    lda flags + 29
    and #$20 ; V2 Pictures OFF suppresses clearing, drawing and the key wait.
    bne @done
    lda buffered_picture_valid
    beq @done
    jsr display_graphics_picture
    php ; VDU 4 must not replace the renderer's success/error carry.
    lda #4
    jsr OSWRCH
    plp
    jcs data_error
    lda buffered_picture_kind
    bne @done
    lda flags + 29
    and #$10
    beq @done
    lda #0 ; The post-picture wait is not ANYKEY and ignores TIME.
    jsr wait_for_optional_timeout
@done:
    jmp execute_condacts
.endif

condact_anykey:
    ; Unlike a fresh PARSE prompt, V2 ANYKEY keeps the current More count.
    lda #16
    sta message_index
    jsr print_ddb_system_message
    jcs data_error
    lda flags + 49
    and #$04
    jsr wait_for_optional_timeout
    jmp execute_condacts

; A is the caller's timeout-enable bit (ANYKEY bit 2, More bit 1).
; Neither key waits nor expiry change PARSE's result/recall flags.
wait_for_optional_timeout:
    beq @untimed
    lda flags + 48
    beq @untimed
    jsr start_key_timeout
    jmp wait_for_timed_key
@untimed:
    jsr poll_keyboard
    bcs @untimed
    rts

; Capture the start and convert Flag 48 seconds to 16-bit centiseconds.
; The ten-byte MOS scratch block is safe while a keyboard wait is active.
start_key_timeout:
    lda #1
    jsr call_primary_osword

    ; MOS returns centiseconds; Flag 48 is whole seconds. The largest
    ; configured interval (255 seconds) fits in the elapsed-time 16-bit
    ; subtraction used below.
    lda #0
    sta osword_control + 2
    sta osword_control + 3
    ldx flags + 48
    beq @timeout_duration_ready
@timeout_duration:
    clc
    lda osword_control + 2
    adc #100
    sta osword_control + 2
    lda osword_control + 3
    adc #0
    sta osword_control + 3
    dex
    bne @timeout_duration
@timeout_duration_ready:
    rts

; Return carry clear with a key in A, or carry set on expiry. Unsigned
; subtraction of the low 16 clock bits also handles the MOS clock wrapping.
wait_for_timed_key:
@poll:
    ; OSBYTE &81 with X=1 and Y=0 waits at most one centisecond for any key.
    jsr poll_keyboard
    bcc @key_received

    jsr clock_has_expired
    bcc @poll
@timeout_expired:
    rts
@key_received:
    ; poll_keyboard already returned carry clear.
    rts

; MOS &81 returns the character in X, with Y=0 for a key, Y=1 for ESCAPE,
; or Y=&FF for expiry. A is the OSBYTE function number, not the character.
poll_keyboard:
    lda #129
    ldx #1
    ldy #0
    jsr OSBYTE
    tya
    beq @key
    cmp #1
    beq @escape
    sec
    rts
@escape:
    lda #27
    clc
    rts
@key:
    txa
    clc
    rts

; TIME duration option stores whole seconds in Flag 48 and the documented
; timeout selector bits in Flag 49, preserving its input-control bits.
condact_time:
    lda parameter_one
    sta flags + 48
    lda parameter_two
    and #$07
    sta timeout_option_temp
    lda flags + 49
    and #$F8
    ora timeout_option_temp
    sta flags + 49
    jmp execute_condacts

; INPUT stores its selected stream in Flag 41 and its three display options
; in Flag 49 bits 3..5, without changing TIME's low control bits.
condact_input:
    lda parameter_one
    sta flags + 41
    lda parameter_two
    and #7
    asl a
    asl a
    asl a
    sta timeout_option_temp
    lda flags + 49
    and #$C7
    ora timeout_option_temp
    sta flags + 49
    jmp execute_condacts

; PAUSE uses the MOS centisecond clock for every timed form. On V3 only,
; PAUSE 0 instead blocks for a key and returns its code in Flags 60/61.
; The existing ten-byte OSWORD buffer holds the start time, duration and
; current time; subtracting the low 16 clock bits is safe for delays <=256 cs.
condact_pause:
    lda ddb_version
    cmp #3
    bne @timed
    lda parameter_one
    bne @timed
    jsr OSRDCH
    sta flags + 60
    lda #0
    sta flags + 61
    jmp execute_condacts

@timed:
    jsr pause_centiseconds
    jmp execute_condacts

pause_centiseconds:
    lda #1
    jsr call_primary_osword
    ldx #0
    lda parameter_one
    sta osword_control + 2
    bne @duration_ready
    inx ; PAUSE 0 is 256 cs in V1/V2; BEEP 0 never enters this helper.
@duration_ready:
    stx osword_control + 3
@poll_clock:
    jsr clock_has_expired
    bcc @poll_clock
    rts

; Shared unsigned low-word comparison, valid across clock wraparound.
clock_has_expired:
    lda #1
    ldx #<(osword_control + 5)
    ldy #>(osword_control + 5)
    jsr OSWORD
    sec
    lda osword_control + 5
    sbc osword_control
    sta osword_control + 5
    lda osword_control + 6
    sbc osword_control + 1
    sta osword_control + 6
    cmp osword_control + 3
    bne @compared
    lda osword_control + 5
    cmp osword_control + 2
@compared:
    rts

; DAAD duration is 1/50 second, pitch 120 = middle C (261.6 Hz).
; MOS pitch 53 is the same C; each DAAD half-semitone is two MOS steps.
; Sound uses channel 1, fixed amplitude -15 and a finite, rounded-up
; 1/20-second duration. The process waits its original 2*duration cs.
condact_beep:
    lda parameter_one
    beq @done ; Zero duration is silent, not PAUSE's special zero.
    ldx #7
@control:
    lda beep_control, x
    sta osword_control, x
    dex
    bpl @control
    lda parameter_two
    sec
    sbc #94
    bcc @low
    asl a
    bcs @high
    adc #1
    bne @pitch
@high:
    lda #255
    bne @pitch
@low:
    lda #0
@pitch:
    sta osword_control + 4
    ldx parameter_one
    ldy #0
    lda #4
@duration:
    clc
    adc #2
    cmp #5
    bcc @next
    sbc #5
    iny
@next:
    dex
    bne @duration
    sty osword_control + 6 ; ceil(2*duration/5), maximum 102; never indefinite.
    lda #7
    jsr call_primary_osword
    jsr pause_centiseconds
    jsr pause_centiseconds
@done:
    jmp execute_condacts

beep_control:
    .word $11, $FFF1, 0, 0 ; Flush only channel 1, amplitude -15, no envelope.
graphics_bound_order:
    .byte 0,4,2,6

call_primary_osword:
    ldx #<osword_control
    ldy #>osword_control
    jmp OSWORD

condact_clear_screen:
    jsr clear_text_window
    jmp execute_condacts

condact_text_ink:
    lda parameter_one
    and #3 ; CPC-style logical-pen wraparound, not Spectrum colour conversion.
    sta text_ink
    jsr apply_text_colours
    jmp execute_condacts

condact_text_paper:
    lda parameter_one
    and #3
    sta text_paper
    jsr apply_text_colours
    jmp execute_condacts

condact_skip:
    lda parameter_one
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    sta skip_delta_hi
    lda parameter_one
    asl a
    asl a
    sta skip_delta_lo
    lda parameter_one
    bpl @add_skip
    lda skip_delta_hi
    sec
    sbc #4
    sta skip_delta_hi
@add_skip:
    clc
    lda entry_next_lo
    adc skip_delta_lo
    sta entry_next_lo
    lda entry_next_hi
    adc skip_delta_hi
    sta entry_next_hi
    ; SKIP terminates this entry immediately. Optimised DRC streams omit
    ; the FF after a terminator, so continuing would execute another entry's
    ; bytes (for example the no-picture window-clear fallback after DISPLAY).
    jmp next_process_entry

; One DOALL may be active across the process stack. Its owner may call
; subprocesses, but their returns must not advance the owner's loop.
condact_doall:
    lda doall_active
    jne doall_error
    lda process_depth
    sta doall_owner_depth
    lda current_indirect
    sta doall_indirect
    lda #1
    sta doall_active
    lda #$FF
    sta doall_last_object
    sta flags + 50
    ; Original Spectrum V2/V3 resolve the location once into Flag 50.
    ; Keep the legacy V1 path unchanged.
    lda ddb_version
    cmp #1
    beq @save_cursors
    lda parameter_one
    cmp #$FF
    bne :+
    lda current_location
:
    sta flags + 50
@save_cursors:
    lda condact_cursor_lo
    sta doall_resume_lo
    lda condact_cursor_hi
    sta doall_resume_hi
    lda entry_next_lo
    sta doall_entry_next_lo
    lda entry_next_hi
    sta doall_entry_next_hi

    ; Only the legacy V1 path re-evaluates this saved raw argument.
    sec
    lda condact_cursor_lo
    sbc #1
    sta read_offset_lo
    lda condact_cursor_hi
    sbc #0
    sta read_offset_hi
    SAFE_READ_BYTE
    sta doall_argument
    lda ddb_version
    cmp #3
    bne @search
    lda flags + 53
    ora #1
    sta flags + 53
@search:
    jsr search_doall_object
    bcs @empty
    jmp execute_condacts
@empty:
    lda #0
    sta doall_active
    ; The reference runtime exits NOTDONE if the initial search is empty
    ; (the 1991 manual's DONE wording differs). There is no iteration yet.
    jmp condact_notdone

; Resume immediately after DOALL. Carry clear means another object is ready;
; carry set means this process has no active loop or the loop was exhausted.
continue_doall:
    lda doall_active
    beq @inactive
    lda process_depth
    cmp doall_owner_depth
    bne @inactive
    jsr search_doall_object
    bcs @exhausted
    lda doall_resume_lo
    sta condact_cursor_lo
    lda doall_resume_hi
    sta condact_cursor_hi
    lda doall_entry_next_lo
    sta entry_next_lo
    sta entry_cursor_lo
    lda doall_entry_next_hi
    sta entry_next_hi
    sta entry_cursor_hi
    clc
    rts
@exhausted:
    lda #0
    sta doall_active
@inactive:
    sec
    rts

; V2/V3 search Flag 50 with a private cursor and select the current object.
; V1 retains its legacy object-number Flag 50 and dynamic location.
; Object names match the entry's Noun/Adjective 2 to implement EXCEPT.
search_doall_object:
    lda ddb_version
    cmp #1
    beq @legacy_location
    lda flags + 50
    sta doall_location
    lda doall_last_object
    jmp @advance
@legacy_location:
    lda doall_argument
    ldx doall_indirect
    beq @direct
    tax
    lda flags, x
@direct:
    cmp #$FF
    bne @location_ready
    lda current_location
@location_ready:
    sta doall_location
    lda flags + 50
@advance:
    clc
    adc #1
    sta doall_scan_index
@scan:
    lda doall_scan_index
    cmp object_count
    bcs @not_found
    ldx doall_scan_index
    lda objects, x
    cmp doall_location
    bne @next

    lda object_names_lo
    ora object_names_hi
    jeq data_error
    lda doall_scan_index
    jsr read_object_names
    lda flags + 44
    cmp word_lo
    bne @accept
    lda flags + 45
    cmp word_hi
    beq @next
@accept:
    lda doall_scan_index
    sta doall_last_object
    ldx ddb_version
    cpx #1
    bne :+
    sta flags + 50
:
    lda word_lo
    sta flags + 34
    sta current_noun
    lda word_hi
    sta flags + 35
    lda ddb_version
    cmp #3
    bne :+
    lda flags + 53
    and #$FE
    sta flags + 53
:
    lda ddb_version
    cmp #1
    beq @found
    lda doall_last_object
    jsr select_current_object
    ; Original V2/V3 selection is already ISDONE before the body.
    lda #1
    sta process_succeeded
@found:
    clc
    rts
@next:
    inc doall_scan_index
    jmp @scan
@not_found:
    sec
    rts

; The decoder has already resolved the FIRST operand, including COPYBF's
; destination. All second operands remain literal indices.
condact_copybf:
    ldx parameter_two
    lda flags, x
    ldx parameter_one
    jmp store_flag_x

condact_copyff:
    ldx parameter_one
    lda flags, x
    jmp copy_to_parameter_two

condact_copyof:
    ldx parameter_one
    cpx object_count
    bcs object_reference_data_error
    lda objects, x
copy_to_parameter_two:
    ldx parameter_two
    jmp store_flag_x

condact_copyoo:
    ldx parameter_one
    cpx object_count
    bcs object_reference_data_error
    lda parameter_two
    cmp object_count
    bcs object_reference_data_error
    lda objects, x
    jmp copy_object_position

condact_copyfo:
    ldx parameter_two
    cpx object_count
    bcs object_reference_data_error
    ldx parameter_one
    lda flags, x
    cmp #255
    jeq object_location_error
copy_object_position:
    ; Capture the source BEFORE selection rewrites Flags 51/54-59. Unlike
    ; PLACE, copies accept positions beyond location_count, and COPYFO's 255
    ; is Game Error 2, not HERE. COPYOO copies even that source byte unchanged.
    sta placed_object_position
    lda parameter_two
    jsr select_current_object
    jmp place_object_position

condact_move:
    jsr find_connection
    bcc @moved
    jmp next_process_entry
@moved:
    jmp execute_condacts

object_reference_data_error:
    jmp data_error

condact_place:
    jsr select_parameter_object

    lda parameter_two
    cmp #255
    beq @here
    cmp #252
    bcs @position_ready
    cmp location_count
    bcs object_reference_data_error
    jmp @position_ready
@here:
    lda current_location
@position_ready:
    sta placed_object_position

; X is the validated target; selection has already captured its OLD position.
; Shared by PLACE and the two position-copy actions, without PLACE's HERE or
; room-number validation leaking into COPYOO/COPYFO.
place_object_position:
    lda objects, x
    cpx #255
    bne :+
    lda null_object_position
:
    cmp #254
    bne @new_position
    dec flags + 1
@new_position:
    lda placed_object_position
    cmp #254
    bne @store
    inc flags + 1
@store:
    lda placed_object_position
    cpx #255
    bne :+
    sta null_object_position
    jmp execute_condacts
:
    sta objects, x
    jmp execute_condacts

; PUTO preserves the snapshot, and unlike PLACE accepts undefined rooms.
; The original writes object 255's sentinel. Keep that byte separately so a
; null-reference move/count transition cannot overwrite native parser state.
condact_puto:
    ldx flags + 51
    cpx #255
    beq @valid
    cpx object_count
    bcs object_reference_data_error
@valid:
    lda parameter_one
    cmp #255
    bne :+
    lda current_location
:
    sta placed_object_position
    jmp place_object_position

read_object_names:
    asl a
    sta read_offset_lo
    lda #0
    rol a
    sta read_offset_hi
    clc
    lda read_offset_lo
    adc object_names_lo
    sta read_offset_lo
    lda read_offset_hi
    adc object_names_hi
    sta read_offset_hi
    jmp read_required_word

select_parameter_object:
    lda parameter_one
    cmp object_count
    bcs object_swap_data_error
    sta object_action_index
    jmp select_current_object

object_swap_data_error:
    jmp data_error

condact_create:
    jsr select_parameter_object
    lda objects, x
    cmp #254
    bne @store
    dec flags + 1
@store:
    lda current_location
    sta objects, x
    jmp execute_condacts

condact_destroy:
    jsr select_parameter_object
    lda objects, x
    cmp #254
    bne @destroy
    dec flags + 1
@destroy:
    lda #252
    sta objects, x
    jmp execute_condacts

condact_swap:
    lda parameter_one
    cmp object_count
    bcs object_swap_data_error
    lda parameter_two
    cmp object_count
    bcs object_swap_data_error
    lda parameter_one
    sta object_action_index
    tax
    lda objects, x
    sta placed_object_position
    ldx parameter_two
    lda objects, x
    ldx object_action_index
    sta objects, x
    ldx parameter_two
    lda placed_object_position
    sta objects, x
    ; Exchanging positions cannot change the number carried.
    lda parameter_two
    jsr select_current_object
    jmp execute_condacts

condact_get:
    jsr select_parameter_object
    lda objects, x
    cmp #253
    beq @already_have
    cmp #254
    beq @already_have
    cmp current_location
    bne @not_here

    lda ddb_version
    cmp #1
    beq @count_limit
    jsr object_action_check_weight
    bcs @too_heavy
@count_limit:
    lda flags + 1
    cmp flags + 37
    bcs @too_many
    lda ddb_version
    cmp #1
    bne @get
    jsr object_action_check_weight
    bcs @too_heavy

@get:
    ldx object_action_index
    lda #254
    sta objects, x
    inc flags + 1
    lda #36
    jmp object_action_print_success

@already_have:
    lda #25
    jmp @message
@not_here:
    lda #26
    jmp @message
@too_many:
    lda #0
    sta doall_active
    lda #27
    jmp @message
@too_heavy:
    lda #43
@message:
    jmp object_action_print_failure

condact_drop:
    jsr select_parameter_object
    lda objects, x
    cmp #253
    beq @worn
    cmp #254
    beq @carried
    cmp current_location
    beq @already_here
    lda #28
    jmp @message
@worn:
    lda #24
    jmp @message
@already_here:
    lda #49
    jmp @message
@carried:
    lda current_location
    sta objects, x
    dec flags + 1
    lda #39
    jmp object_action_print_success
@message:
    jmp object_action_print_failure

condact_wear:
    jsr select_parameter_object
    lda objects, x
    cmp #253
    beq @already_wearing
    cmp #254
    bne @not_have
    jsr object_action_check_wearable
    bcc @cannot_wear

    ldx object_action_index
    lda #253
    sta objects, x
    dec flags + 1
    lda #37
    jmp object_action_print_success

@already_wearing:
    lda #29
    jmp @message
@not_have:
    cmp current_location
    beq @known_here
    lda #28
    jmp @message
@known_here:
    lda #49
    jmp @message
@cannot_wear:
    lda #40
@message:
    jmp object_action_print_failure

condact_remove:
    jsr select_parameter_object
    lda objects, x
    cmp #253
    bne @not_wearing
    jsr object_action_check_wearable
    bcc @cannot_remove
    lda flags + 1
    cmp flags + 37
    bcs @hands_full

    ldx object_action_index
    lda #254
    sta objects, x
    inc flags + 1
    lda #38
    jmp object_action_print_success

@not_wearing:
    cmp #254
    beq @known_not_worn
    cmp current_location
    beq @known_not_worn
    lda #23
    jmp @message
@known_not_worn:
    lda #50
    jmp @message
@cannot_remove:
    lda #41
    jmp @message
@hands_full:
    ; Original Spectrum V2/V3 cancel DOALL on REMOVE's count-limit failure.
    lda ddb_version
    cmp #1
    beq @capacity_message
    lda #0
    sta doall_active
@capacity_message:
    lda #42
@message:
    jmp object_action_print_failure

condact_putin:
    jsr select_parameter_object
    jsr resolve_putin_destination

    ldx object_action_index
    lda objects, x
    cmp #253
    beq @worn
    cmp #254
    beq @carried
    cmp current_location
    beq @at_location
    lda #28
    jmp @message

@worn:
    lda #24
    jmp @message
@at_location:
    lda #49
    jmp @message
@carried:
    lda placed_object_position
    ldx object_action_index
    sta objects, x
    dec flags + 1
    lda #44
    sta message_index
    jsr print_container_system_message
    jcs data_error
    jmp execute_condacts
@message:
    jmp object_action_print_failure

condact_takeout:
    jsr select_parameter_object
    jsr resolve_container_position

    ldx object_action_index
    lda objects, x
    cmp #253
    beq @already_have
    cmp #254
    beq @already_have
    sta object_copy_index
    lda ddb_version
    cmp #1
    bne @container_first
    lda object_copy_index
    cmp current_location
    beq @not_in_container_here
    cmp placed_object_position
    bne @not_in_container
    beq @in_container
@container_first:
    lda object_copy_index
    cmp placed_object_position
    beq @in_container
    cmp current_location
    beq @not_in_container_here
    bne @not_in_container

@in_container:
    lda ddb_version
    cmp #1
    beq @count_limit
    lda parameter_two
    cmp #255
    beq @check_weight
    cmp object_count
    bcs @check_weight
    tax
    lda objects, x
    cmp #253
    beq @count_limit
    cmp #254
    beq @count_limit
@check_weight:
    jsr object_action_check_weight
    bcs @too_heavy
@count_limit:
    lda flags + 1
    cmp flags + 37
    bcs @too_many
    lda ddb_version
    cmp #1
    bne @take
    jsr object_action_check_weight
    bcs @too_heavy

@take:
    ldx object_action_index
    lda #254
    sta objects, x
    inc flags + 1
    lda #36
    jmp object_action_print_success

@already_have:
    lda #25
    jmp @message
@not_in_container_here:
    lda #45
    jmp @message
@not_in_container:
    lda #52
    jmp @message
@too_many:
    lda #0
    sta doall_active
    lda #27
    jmp @message
@too_heavy:
    lda #43
@message:
    sta message_index
    cmp #45
    beq @container_message
    cmp #52
    beq @container_message
    jmp object_action_print_failure
@container_message:
    jsr print_container_system_message
    bcs container_data_error
    jmp object_action_failed

; TAKEOUT retains V1/V2's native HERE resolution. Spectrum V3 uses the
; literal container-position byte, including 252-255 and non-object IDs.
container_data_error:
    jmp data_error

resolve_container_position:
    lda parameter_two
    ldx ddb_version
    cpx #3
    beq @resolved
    cmp #255
    beq @here
    cmp #252
    bcs container_data_error
    cmp location_count
    bcs container_data_error
@resolved:
    sta placed_object_position
    rts
@here:
    lda current_location
    sta placed_object_position
    rts

; PUTIN stores its container operand as the object's actual location byte.
; The four special positions 252-255 are stored verbatim; ordinary container
; IDs index the object table, which need not match room count.
resolve_putin_destination:
    lda parameter_two
    cmp #252
    bcs @valid
    cmp object_count
    bcc @valid
@bad:
    jmp data_error
@valid:
    sta placed_object_position
    rts

; WEIGHT flagno: sum only carried/worn roots; weigh_object handles contents.
; Neither reused scratch byte is touched by the recursive helper or reader.
; Do not use weight_scan_index here: recursion owns that container cursor.
condact_weight:
    lda parameter_one
    sta parameter_two
    lda #0
    sta carried_weight
    sta object_copy_index
    lda object_weight_table_lo
    ora object_weight_table_hi
    beq @done
@scan:
    ldx object_copy_index
    cpx object_count
    beq @done
    lda objects, x
    cmp #253
    beq @weigh
    cmp #254
    bne @next
@weigh:
    lda #9
    sta condition_compare
    txa
    jsr weigh_object
    clc
    adc carried_weight
    bcc :+
    lda #255
:
    sta carried_weight
    cmp #255
    beq @done
@next:
    inc object_copy_index
    jmp @scan
@done:
    lda carried_weight
    jmp store_weight_flag

; WEIGH objno flagno: recursive weight, independent of the referred object.
; Use existing scratch and a bounded hardware-stack walk, not a resident copy
; of the banked attribute table or a new per-object workspace.
condact_weigh:
    lda parameter_one
    cmp object_count
    jcs data_error
    lda object_weight_table_lo
    ora object_weight_table_hi
    beq @zero
    lda #9
    sta condition_compare
    lda parameter_one
    jsr weigh_object
    jmp store_weight_flag
@zero:
    lda #0
store_weight_flag:
    ldx parameter_two
store_flag_x:
    ; Original V2 permits writing a valid room to HERE. It is the VALUE,
    ; not merely destination 38, that can raise Game Error 1.
    cpx #38
    bne @valid
    cmp location_count
    jcs flag_location_error
@valid:
general_flag_store:
    sta flags, x
    ; Keep cached entry-matching words coherent for all users of this store.
    cpx #33
    bne @noun
    sta current_verb
@noun:
    cpx #34
    bne @continue
    sta current_noun
@continue:
    jmp execute_condacts

; A = valid object, A/condition_value = resulting saturated byte weight.
; Original English V2 admits nine container nodes; at the next level a
; non-container's base weight counts, but a container contributes zero.
; Zero-weight containers suppress their contents. Each recursive edge saves
; parent/index/subtotal (three bytes) plus JSR's two-byte return address.
weigh_object:
    sta condition_object_position
    jsr read_object_attribute
    tax
    and #$3F
    sta condition_value
    beq @return
    txa
    and #$40
    beq @return
    lda condition_compare
    beq @zero
    dec condition_compare
    lda #0
    sta weight_scan_index
@scan:
    ldx weight_scan_index
    cpx object_count
    beq @container_done
    lda objects, x
    cmp condition_object_position
    bne @next
    lda condition_object_position
    pha
    lda condition_value
    pha
    txa
    pha
    jsr weigh_object
    tay
    pla
    sta weight_scan_index
    pla
    sta condition_value
    tya
    clc
    adc condition_value
    bcc :+
    lda #255
:
    sta condition_value
    pla
    sta condition_object_position
    lda condition_value
    cmp #255
    beq @container_done
@next:
    inc weight_scan_index
    jmp @scan
@container_done:
    inc condition_compare
@return:
    lda condition_value
    rts
@zero:
    lda #0
    sta condition_value
    rts

condact_setco:
    lda parameter_one
select_and_continue:
    jsr select_current_object
    jmp execute_condacts

; Snapshot the referred object, independently of DOALL's Flag 50/names.
; Actions call before checks/movement; SWAP calls after exchanging positions.
; SETCO 255 represents no object. Other invalid references are data errors.
; Returns X = object number. Static metadata remains banked, not duplicated.
select_current_object:
    cmp #255
    beq @valid
    cmp object_count
    jcs data_error
@valid:
    sta flags + 51
    tax
    lda #0
    ldy #5
@clear:
    sta flags + 54, y
    dey
    bpl @clear
    cpx #255
    bne :+
    rts
:
    lda objects, x
    sta flags + 54
    lda object_weight_table_lo
    ora object_weight_table_hi
    beq @extra
    lda flags + 51
    jsr read_object_attribute
    pha
    and #$80
    sta flags + 57
    pla
    and #$40
    asl a
    sta flags + 56
    lda #9
    sta condition_compare
    lda flags + 51
    jsr weigh_object
    sta flags + 55
@extra:
    lda object_extra_table_lo
    ora object_extra_table_hi
    beq @done
    lda flags + 51
    asl a
    sta read_offset_lo
    lda #0
    rol a
    sta read_offset_hi
    clc
    lda read_offset_lo
    adc object_extra_table_lo
    sta read_offset_lo
    lda read_offset_hi
    adc object_extra_table_hi
    sta read_offset_hi
    SAFE_READ_WORD
    ; DDB stores high attribute byte first; Flags 58/59 are low/high.
    lda word_lo
    sta flags + 59
    lda word_hi
    sta flags + 58
@done:
    ldx flags + 51
    rts

; Return carry set when the selected object's attribute byte marks it wearable.
object_action_check_wearable:
    lda object_weight_table_lo
    ora object_weight_table_hi
    beq @not_wearable
    lda object_action_index
    jsr read_object_attribute
    and #$80
    beq @not_wearable
    sec
    rts
@not_wearable:
    clc
    rts

; A = object index; V2/V3 use WEIGH's recursive weight. V1 stays flat.
object_action_get_weight:
    tax
    lda ddb_version
    cmp #1
    beq @flat
    lda #9
    sta condition_compare
    txa
    jmp weigh_object
@flat:
    txa
    jsr read_object_attribute
    and #$3F
    rts

; Shared one-byte attribute lookup; retain all existing bounds/read checks.
read_object_attribute:
    clc
    adc object_weight_table_lo
    sta read_offset_lo
    lda object_weight_table_hi
    adc #0
    sta read_offset_hi
    jmp read_required_byte

; Compare carried roots' total weight plus this object with Flag 52.
; V2/V3 recursively count carried/worn container contents; V1 stays flat.
object_action_check_weight:
    lda object_weight_table_lo
    ora object_weight_table_hi
    beq @allowed
    lda #0
    sta carried_weight
    sta object_copy_index
@sum_carried:
    lda object_copy_index
    cmp object_count
    beq @add_candidate
    tax
    lda objects, x
    cmp #253
    beq @sum_weight
    cmp #254
    bne @next_object

@sum_weight:
    lda object_copy_index
    jsr object_action_get_weight
    clc
    adc carried_weight
    bcs @too_heavy
    sta carried_weight
@next_object:
    inc object_copy_index
    jmp @sum_carried

@add_candidate:
    lda object_action_index
    jsr object_action_get_weight
    clc
    adc carried_weight
    bcs @too_heavy
    cmp flags + 52
    bcc @allowed
    beq @allowed
@too_heavy:
    sec
    rts
@allowed:
    clc
    rts

; SM44/45/52 + container description + SM51 form one response. Temporarily
; change only the description index; retain the action object's SETCO snapshot.
print_container_system_message:
    lda #1
    sta text_no_final_newline
    jsr print_object_system_message
    bcs @bad
    lda placed_object_position
    cmp #252
    bcs @suffix
    ldx ddb_version
    cpx #3
    bne :+
    cmp object_count
    bcs @suffix ; Original V3 omits descriptions for non-object locations.
:
    lda flags + 51
    pha
    lda placed_object_position
    sta flags + 51
.if DAAD_LANGUAGE_PROFILE = DAAD_LANGUAGE_SPANISH
    inc object_preserve_article ; Lists restore this to zero before a CondAct.
.endif
    lda ddb_version
    cmp #3
    bne :+
    lda #5 ; V3 container names use the short, period-free insertion form.
    sta object_insertion_mode
:
    jsr print_current_object_description
    php
.if DAAD_LANGUAGE_PROFILE = DAAD_LANGUAGE_SPANISH
    dec object_preserve_article
.endif
    pla
    tax
    pla
    sta flags + 51
    txa
    pha
    plp
    bcs @bad
@suffix:
    lda #0
    sta text_no_final_newline
    lda #51
    sta message_index
    lda ddb_version
    cmp #3
    beq print_object_system_message
    jmp print_ddb_system_message
@bad:
    lda #0
    sta text_no_final_newline
    sec
    rts

print_object_system_message:
    lda #0
    sta object_message_skip_period
    lda #1
    sta object_message_substitute
    jsr print_ddb_system_message
    php
    lda #0
    sta object_message_substitute
    sta object_message_skip_period
    plp
    rts

print_current_object_description:
    ldx #6
@save:
    lda text_cursor_lo,x
    sta saved_text_cursor_lo,x
    dex
    bpl @save

    lda flags + 51
    cmp object_count
    bcs @invalid_object
    lda object_text_table_lo
    ora object_text_table_hi
    beq @bad

    lda flags + 51
    ldx object_text_table_lo
    ldy object_text_table_hi
    jsr indexed_file_pointer
    bcs @bad
    jsr set_text_cursor
    lda #0
    sta object_article_state
    lda object_preserve_article
    beq :+
    lda #6
    sta object_article_state
:
    lda #0
    sta object_description_has_period
    sta object_message_skip_period
    lda object_insertion_mode
    beq :+
    lda #5
    bne :++
:
    lda #1
:
    sta object_description_mode
    jsr print_ddb_text_body
    php
    lda object_description_has_period
    sta object_message_skip_period
    lda #0
    sta object_description_mode
    sta object_insertion_mode
    jsr restore_object_text_context
    plp
    rts

@invalid_object:
    lda object_insertion_mode
    beq @bad
    clc ; Generic text silently omits a nonexistent referenced object.
    bcc @cleanup
@bad:
    sec
@cleanup:
    php
    lda #0
    sta object_description_mode
    sta object_insertion_mode
    jsr restore_object_text_context
    plp
    rts

restore_object_text_context:
    ldx #6
@restore:
    lda saved_text_cursor_lo,x
    sta text_cursor_lo,x
    dex
    bpl @restore
    rts

find_connection:
    ldx parameter_one
    lda flags, x
    sta connection_origin
    cmp location_count
    bcs @not_found
    ldx connections_table_lo
    ldy connections_table_hi
    jsr indexed_file_pointer
    bcs @not_found
    lda pointer_offset_lo
    sta connection_cursor_lo
    lda pointer_offset_hi
    sta connection_cursor_hi
    lda #0
    sta connection_scan_count
@next_connection:
    lda connection_cursor_lo
    sta read_offset_lo
    lda connection_cursor_hi
    sta read_offset_hi
    jsr read_file_byte
    bcs @not_found
    cmp #$FF
    beq @not_found
    sta connection_direction
    inc connection_cursor_lo
    bne :+
    inc connection_cursor_hi
:
    lda connection_cursor_lo
    sta read_offset_lo
    lda connection_cursor_hi
    sta read_offset_hi
    jsr read_file_byte
    bcs @not_found
    sta connection_destination
    inc connection_cursor_lo
    bne :+
    inc connection_cursor_hi
:
    lda connection_direction
    ldx #33
    cmp flags, x
    beq @found
    inc connection_scan_count
    bne @next_connection
    jmp @not_found
@found:
    ldx parameter_one
    lda connection_destination
    sta flags, x
    clc
    rts
@not_found:
    sec
    rts

invalid_condact:
    jmp unsupported_condact
condition_at:
    lda current_location
    cmp parameter_one
    beq condition_true_early
    bne condition_false_early
condition_notat:
    lda current_location
    cmp parameter_one
    bne condition_true_early
    beq condition_false_early
condition_atgt:
    lda current_location
    cmp parameter_one
    bcc condition_false_early
    bne condition_true_early
    beq condition_false_early
condition_atlt:
    lda current_location
    cmp parameter_one
    bcc condition_true_early
    jmp condition_false
condition_true_early:
    jmp condition_true
condition_false_early:
    jmp condition_false
condition_present:
    jsr get_condition_object
    bcs condition_false_objects
    ; Native PRESENT is limited to HERE, carried and worn. In particular,
    ; position 255 is not present, despite original English V2's sentinel quirk.
    cmp current_location
    beq condition_true_objects
    cmp #254
    beq condition_true_objects
    cmp #253
    beq condition_true_objects
    jmp condition_false
condition_absent:
    jsr get_condition_object
    bcs condition_false_objects
    ; Keep ABSENT the inverse of native PRESENT for every valid object position.
    cmp current_location
    beq condition_false_objects
    cmp #254
    beq condition_false_objects
    cmp #253
    beq condition_false_objects
    jmp condition_true
condition_worn:
    jsr get_condition_object
    bcs condition_false_objects
    cmp #253
    beq condition_true_objects
    jmp condition_false
condition_notworn:
    jsr get_condition_object
    bcs condition_false_objects
    cmp #253
    bne condition_true_objects
    jmp condition_false
condition_carried:
    jsr get_condition_object
    bcs condition_false_objects
    cmp #254
    beq condition_true_objects
    jmp condition_false
condition_true_objects:
    jmp condition_true
condition_false_objects:
    jmp condition_false
condition_notcarried:
    jsr get_condition_object
    bcs condition_false_objects
    cmp #254
    bne condition_true_objects
    jmp condition_false
condition_zero:
    ldx parameter_one
    lda flags, x
    beq condition_true_objects
    bne condition_false_objects
condition_notzero:
    ldx parameter_one
    lda flags, x
    bne condition_true_objects
    beq condition_false_objects
condition_equal:
    ldx parameter_one
    lda flags, x
    cmp parameter_two
    beq condition_true_objects
    bne condition_false_objects
condition_greater:
    ldx parameter_one
    lda flags, x
    cmp parameter_two
    bcc condition_false_objects
    bne condition_true_objects
    beq condition_false_objects
condition_less:
    ldx parameter_one
    lda flags, x
    cmp parameter_two
    bcc condition_true_objects
    jmp condition_false
condition_isat:
    jsr get_condition_object
    jcs condition_false
    sta condition_object_position
    lda parameter_two
    cmp #$FF
    bne :+
    lda current_location
:
    cmp condition_object_position
    bne @different_position
    lda #55 ; Equality satisfies ISAT; inequality satisfies ISNOTAT.
    bne @position_result
@different_position:
    lda #88
@position_result:
    cmp current_opcode
    jeq condition_true
    jmp condition_false
condition_hasat:
    lda #0
    beq condition_hasattr
condition_hasnat:
    lda #1
condition_hasattr:
    sta condition_compare
    jsr prepare_attribute_flag_mask
    lda flags, x
    and condition_value
    beq @hasattr_unset
    lda condition_compare
    jeq condition_true
    jmp condition_false
@hasattr_unset:
    lda condition_compare
    jeq condition_false
    jmp condition_true

; Return the flag index in X and bit mask in condition_value. V3
; HASAT/HASNAT/SETAT select the alternate bank when Flag 53 bit 1 is set.
prepare_attribute_flag_mask:
    ldx ddb_version
    cpx #3
    bne @attribute_standard_base
    lda flags + 53
    and #2
    beq @attribute_standard_base
    lda #91
    bne @attribute_store_base
@attribute_standard_base:
    lda #59
@attribute_store_base:
    tax
    lda parameter_one
    lsr a
    lsr a
    lsr a
    sta condition_value
    txa
    sec
    sbc condition_value
    tax
    lda parameter_one
    and #7
    eor #7 ; Reuse the graphics table, whose bits run in descending order.
    tay
    lda graphics_pixel_bit_masks, y
    sta condition_value
    rts
condition_same:
    jsr compare_parameter_flags
    beq condition_true
    jmp condition_false
condition_noteq:
    ldx parameter_one
    lda flags, x
    cmp parameter_two
    bne condition_true
    jmp condition_false
condition_notsame:
    jsr compare_parameter_flags
    bne condition_true
    jmp condition_false
condition_inkey:
    ; OSBYTE &81 with a one-centisecond timeout checks for a queued key
    ; without waiting for user input. The BBC key code is the low byte.
    jsr poll_keyboard
    bcs condition_false
    sta flags + 60
    lda #0
    sta flags + 61
    jmp condition_true
condition_greater_flags:
    jsr compare_parameter_flags
    bcc condition_true
    jmp condition_false
condition_less_flags:
    jsr compare_parameter_flags
    bcc condition_false
    bne condition_true
    beq condition_false
condition_isdone:
    lda process_succeeded
    bne condition_true
    beq condition_false
condition_adjective:
    lda flags + 35
    jmp condition_sentence_word
condition_adverb:
    lda flags + 36
    jmp condition_sentence_word
condition_preposition:
    lda flags + 43
    jmp condition_sentence_word
condition_noun2:
    lda flags + 44
    jmp condition_sentence_word
condition_adjective2:
    lda flags + 45
condition_sentence_word:
    cmp parameter_one
    beq condition_true
    bne condition_false
condition_isndone:
    lda process_succeeded
    beq condition_true
    bne condition_false
condition_true:
    jmp execute_condacts
condition_false:
    jmp next_process_entry

; Leave CMP's flags live for SAME/NOTSAME/BIGGER/SMALLER.
compare_parameter_flags:
    ldx parameter_one
    lda flags,x
    sta condition_compare
    ldx parameter_two
    lda flags,x
    cmp condition_compare
    rts

get_condition_object:
    lda parameter_one
    cmp #$FF
    beq @invalid
    cmp object_count
    bcs @invalid
    tax
    lda objects, x
    clc
    rts
@invalid:
    sec
    rts

return_current_process:
return_process_with_result:
    ; Keep the live result through fall-through and every nested unwind.
    ; Restoring a caller must restore cursors, never an earlier done flag.
    lda process_depth
    beq @root_return
    dec process_depth

    lda process_depth
    asl a
    asl a
    asl a
    tax
    lda process_stack, x
    sta current_process
    lda process_stack + 1, x
    sta condact_cursor_lo
    lda process_stack + 2, x
    sta condact_cursor_hi

    lda process_depth
    asl a
    tax
    lda process_entry_next, x
    sta entry_cursor_lo
    sta entry_next_lo
    lda process_entry_next + 1, x
    sta entry_cursor_hi
    sta entry_next_hi

    jsr get_process_bounds
    jcs data_error
    jmp execute_condacts

@root_return:
    rts

get_process_bounds:
    lda current_process
    cmp process_count
    bcs @bad

    ; Resolve the current process pointer from the DDB's pointer table.
    ldx process_table_lo
    ldy process_table_hi
    jsr indexed_file_pointer
    bcs @bad
    lda pointer_offset_lo
    sta process_start_lo
    lda pointer_offset_hi
    sta process_start_hi

    ; The next process table bounds this table. The last ends at the pointer list.
    lda current_process
    clc
    adc #1
    cmp process_count
    bcs @last_process
    ldx process_table_lo
    ldy process_table_hi
    jsr indexed_file_pointer
    bcs @bad
    lda pointer_offset_lo
    sta process_end_lo
    lda pointer_offset_hi
    sta process_end_hi
    jmp @check

@last_process:
    lda process_table_lo
    sta process_end_lo
    lda process_table_hi
    sta process_end_hi

@check:
    lda process_end_hi
    cmp process_start_hi
    bcc @bad
    bne @ok
    lda process_end_lo
    cmp process_start_lo
    bcc @bad
@ok:
    clc
    rts
@bad:
    sec
    rts

print_ddb_message:
    lda message_index
    cmp message_count
    bcs text_index_bad
    ldx message_table_lo
    ldy message_table_hi
    jmp print_indexed_text

print_ddb_system_message:
    jsr get_system_message_cursor
    bcs text_index_bad
    jmp print_ddb_text_body

get_system_message_cursor:
    lda message_index
    cmp system_message_count
    bcs text_index_bad
    ldx system_table_lo
    ldy system_table_hi
    jmp indexed_text_cursor

print_ddb_location:
    lda location_index
    cmp location_count
    bcs text_index_bad
    ldx location_table_lo
    ldy location_table_hi
print_indexed_text:
    jsr indexed_text_cursor
    bcs text_index_bad
    jmp print_ddb_text_body

; A = index, X/Y = table's file offset. Keep full 16-bit doubled indices.
indexed_text_cursor:
    jsr indexed_file_pointer
    bcc set_text_cursor
    rts
indexed_file_pointer:
    asl a
    sta table_index_lo
    lda #0
    rol a
    sta table_index_hi
    clc
    txa
    adc table_index_lo
    sta read_offset_lo
    tya
    adc table_index_hi
    sta read_offset_hi
    jsr read_file_word
    bcs text_index_bad
    jmp pointer_to_file_offset
text_index_bad:
    sec
    rts

set_text_cursor:
    lda pointer_offset_lo
    sta text_cursor_lo
    lda pointer_offset_hi
    sta text_cursor_hi
    rts

print_ddb_text_body:
@text:
    jsr read_text_cursor_byte
    bcs @bad
    inc text_cursor_lo
    bne :+
    inc text_cursor_hi
:
    cmp #$F5
    beq @end
    eor #$FF
    sta text_character
    cmp #128
    bcc @plain_character
    lda compressed_text_lo
    ora compressed_text_hi
    beq @plain_character
@token:
    lda text_character
    sec
    sbc #127
    jsr print_compressed_token
    bcc @text
    rts
@plain_character:
    lda text_character
    jsr print_token_character
    bcc @text
    rts

@end:
    lda object_description_mode
    beq @message_end
    cmp #1
    bne @object_end
    jsr flush_object_article
@object_end:
    clc
    rts
@message_end:
    lda text_no_final_newline
    bne :+
    lda ddb_version
    cmp #3
    bne @newline
    lda object_message_substitute
    bne :+ ; V3 action responses contain only the database's own newlines.
@newline:
    jsr emit_ddb_newline
:
    clc
    rts
@bad:
    sec
    rts

; Resolve one text token from the compressed table in sideways RAM. The table
; stays banked: each reference scans from its start, bounded by 129 tokens.
; A is the DAAD token index (0..128).
print_compressed_token:
    sta wanted_token
    jsr initialize_token_cursor
@next_token:
    jsr read_token_cursor_byte
    bcs @bad
    inc token_cursor_lo
    bne :+
    inc token_cursor_hi
:
    sta token_character
    lda token_index
    cmp wanted_token
    bne @skip_character
    lda token_character
    and #$7F
    jsr print_token_character
@skip_character:
    lda token_character
    and #$80
    beq @next_token
    lda token_index
    cmp wanted_token
    beq @found
    inc token_index
    lda token_index
    cmp #129
    bcc @next_token
@bad:
    sec
    rts
@found:
    clc
    rts

initialize_token_cursor:
    lda compressed_text_lo
    sta token_cursor_lo
    lda compressed_text_hi
    sta token_cursor_hi
    lda #0
    sta token_index
    rts

read_text_cursor_byte:
.if DAAD_V3_TEXT_ONLY
    lda xmes_text_active
    beq :+
    bit paging_active ; A nested More prompt always reads its system message.
    bmi :+
    lda object_description_mode
    jeq read_xmes_character
:
.endif
    lda text_cursor_lo
    sta read_offset_lo
    lda text_cursor_hi
    sta read_offset_hi
    jmp read_file_byte

read_token_cursor_byte:
    lda token_cursor_lo
    sta read_offset_lo
    lda token_cursor_hi
    sta read_offset_hi
    jmp read_file_byte

print_token_character:
    sta object_current_character
    ldx object_description_mode
    beq @message_token_character
    jsr print_object_description_character
    clc
    rts
@message_token_character:
    lda object_message_skip_period
    beq @token_placeholder
    lda #0
    sta object_message_skip_period
    lda object_current_character
    cmp #'.'
    beq @skip_token_period
@token_placeholder:
    lda object_message_substitute
    bmi @token_plain_character
    lda object_current_character
    cmp #'_'
    beq @insert
.if DAAD_LANGUAGE_PROFILE = DAAD_LANGUAGE_SPANISH
    cmp #'@'
    bne @token_plain_character
    lda #9
    bne @generic_insert
.else
    bne @token_plain_character
.endif
@insert:
    lda object_message_substitute
    bne @wrapper_insert
    lda #5
@generic_insert:
    sta object_insertion_mode
@wrapper_insert:
    jmp print_current_object_description
@skip_token_period:
    clc
    rts
@token_plain_character:
    lda object_current_character
    jmp emit_ddb_character

print_object_description_character:
    ldx object_description_mode
    cpx #1
    jne print_inserted_character
    ; Listing retains articles. Only continuous descriptions skip leading
    ; spaces, lowercase their first character and end at the first period,
    ; as in the original V2 object-list routine. Tokens share this path.
    ldx list_description_mode
    beq @normal
    cpx #3
    beq @list_skip
    cmp #'.'
    bne :+
    lda #3
    sta list_description_mode
@list_skip:
    rts
:
    cpx #1
    bne @normal
    cmp #' '
    beq @list_skip
    ora #$20
    inc list_description_mode
@normal:
    sta object_current_character
    cmp #'.'
    bne :+
    lda #1
    sta object_description_has_period
:
    lda object_article_state
    tax
    beq @first_character
    cmp #6
    beq @emit_current
    lda object_current_character
    cmp #' '
    bne @article_letter
    cpx #1
    beq @strip_article
    cpx #2
    beq @strip_article
    cpx #5
    beq @strip_article
@article_letter:
    and #$DF
    cmp object_article_expected, x
    bne @not_article
    lda object_current_character
    cpx #4
    beq @third_letter
    sta object_article_second
    jmp @advance_article
@third_letter:
    sta object_article_third
@advance_article:
    inc object_article_state
    rts
@not_article:
    jsr flush_object_article
    lda #6
    sta object_article_state
@emit_current:
    lda object_current_character
    jmp emit_object_text_character
@strip_article:
    lda #6
    sta object_article_state
    rts

@first_character:
    lda object_current_character
    cmp #'A'
    beq @hold_a
    cmp #'a'
    beq @hold_a
    cmp #'T'
    beq @hold_t
    cmp #'t'
    beq @hold_t
    lda #6
    sta object_article_state
    jmp @emit_current
@hold_a:
    sta object_article_first
    lda #1
    sta object_article_state
    rts
@hold_t:
    sta object_article_first
    lda #3
    sta object_article_state
    rts

; Shared text substitution formats expanded glyphs, not encoded token bytes.
; State 5 skips initial spaces, 2 skips the English first word, 3 emits the
; short description and 4 ignores its tail after the first full stop.
print_inserted_character:
    cpx #4
    beq @done
    cmp #'.'
    bne :+
    ldx #4
    stx object_description_mode
    rts
:
    cpx #3
    beq @emit
    cmp #' '
    bne @letter
    cpx #5
    beq @done
.if DAAD_LANGUAGE_PROFILE = DAAD_LANGUAGE_SPANISH
    cpx #7
    bne @body
    lda #'e'
    jsr insertion_initial
    lda #'l'
    jsr emit_ddb_character
    lda #' '
    bne @body
.else
    cpx #2
    bne @done
    lda #6
    sta object_description_mode
    rts
.endif
@body:
    ldx #3
    stx object_description_mode
@emit:
    jmp emit_ddb_character
@letter:
.if DAAD_LANGUAGE_PROFILE = DAAD_LANGUAGE_SPANISH
    cpx #6
    beq @advance
    cpx #7
    bne @initial
    pha
    lda #'l'
    jsr insertion_initial
    pla
    bne @body
@initial:
    pha
    and #$DF
    cmp #'U'
    bne :+
    pla
    bne @advance
:
    pla
    jmp @body
.else
    cpx #6
    beq @body
    cpx #2
    beq @done
    lda #2
    sta object_description_mode
    rts
.endif
@advance:
    inc object_description_mode
@done:
    rts
.if DAAD_LANGUAGE_PROFILE = DAAD_LANGUAGE_SPANISH
insertion_initial:
    ldx object_insertion_mode
    cpx #9
    bne :+
    and #$DF
:
    jmp emit_ddb_character
.endif

; States 2/5 accept only a space, handled above. Keep the original spelling
; in the pending prefix; $FF cannot match a character masked with $DF.
object_article_expected:
    .byte 0, 'N', $FF, 'H', 'E', $FF

flush_object_article:
    lda object_article_state
    beq @done
    cmp #6
    bcs @done
    cmp #3
    bcc :+
    sbc #2
:
    tay
    ldx #0
@letter:
    lda object_article_first,x
    jsr emit_object_text_character
    inx
    dey
    bne @letter
@done:
    rts

emit_object_text_character = emit_ddb_character

read_stream_byte:
    lda condact_cursor_lo
    sta read_offset_lo
    lda condact_cursor_hi
    sta read_offset_hi
    jsr read_file_byte
    bcs @bad
    inc condact_cursor_lo
    bne :+
    inc condact_cursor_hi
:
    clc
    rts
@bad:
    sec
    rts

read_file_word:
    jsr read_file_byte
    bcs @bad
    sta word_lo
    jsr advance_read_offset
    jsr read_file_byte
    bcs @bad
    sta word_hi
    clc
    rts
@bad:
    sec
    rts

.if DAAD_V3_TEXT_ONLY = 0 .or DAAD_V3_RASTER
; Graphics offsets are relative to the optional .BDG file. The runtime map
; presents the DDB and graphics extents as one logical file address space.
graphics_read_byte:
    txa
    pha
    tya
    pha
    lda graphics_stream_bound_enabled
    beq @bound_ok
    lda graphics_offset_hi
    cmp graphics_stream_end_hi
    bcc @bound_ok
    bne @bad
    lda graphics_offset_lo
    cmp graphics_stream_end_lo
    bcs @bad
@bound_ok:
    clc
    lda graphics_offset_lo
    adc ddb_map + 1
    sta read_offset_lo
    lda graphics_offset_hi
    adc ddb_map + 2
    sta read_offset_hi
    lda #1
    sta graphics_read_active
    jsr read_file_byte
    bcs @read_bad
    sta graphics_byte_result
    lda #0
    sta graphics_read_active
    inc graphics_offset_lo
    bne :+
    inc graphics_offset_hi
:
    pla
    tay
    pla
    tax
    lda graphics_byte_result
    clc
    rts
@bad:
    pla
    tay
    pla
    tax
    sec
    rts
@read_bad:
    lda #0
    sta graphics_read_active
    jmp @bad

.endif

.if DAAD_V3_RASTER
.if DAAD_BPLUS128 = 0
; B3R1 uses the same bounded graphics map as the native renderer, but keeps
; its directory and row decoder independent of the V2+ BDG parser.
raster_install_split_irq:
    sei
    lda #0
    sta raster_split_active
    sta raster_split_timer_pending
    lda IER
    and #$7F
    sta raster_split_saved_ier
    lda USER_IER
    and #$7F
    sta raster_split_saved_user_ier
    lda USER_ACR
    sta raster_split_saved_acr
    lda USER_T1LL
    sta raster_split_saved_latch
    lda USER_T1LH
    sta raster_split_saved_latch + 1
    lda $0204
    sta raster_split_old_irq
    lda $0205
    sta raster_split_old_irq + 1
    lda #<raster_split_irq
    sta $0204
    lda #>raster_split_irq
    sta $0205
    lda $0220
    sta raster_split_old_event
    lda $0221
    sta raster_split_old_event + 1
    lda #<raster_split_event
    sta $0220
    lda #>raster_split_event
    sta $0221
    lda raster_split_saved_ier
    ora #$82 ; Preserve existing enables and observe vertical sync.
    sta IER
    lda #14 ; X returns the previous enable state, not an event count.
    ldx #4
    jsr OSBYTE
    stx raster_split_saved_event_enabled
    lda #1
    sta raster_split_installed
    cli
    rts

raster_restore_split_irq:
    lda raster_split_installed
    beq @done
    sei
    lda #13
    ldx raster_split_saved_event_enabled
    beq :+
    lda #14
:
    ldx #4
    jsr OSBYTE
    lda raster_split_old_event
    sta $0220
    lda raster_split_old_event + 1
    sta $0221
    lda #$02 ; Do not stop or reprogram the MOS System VIA T1 clock.
    sta IER
    lda #$40
    sta USER_IER
    lda USER_T1CL
    lda raster_split_saved_acr
    sta USER_ACR
    lda raster_split_saved_latch
    sta USER_T1CL
    lda raster_split_saved_latch + 1
    sta USER_T1CH
    lda #$7F
    sta USER_IER
    lda raster_split_saved_user_ier
    ora #$80
    sta USER_IER
    lda #0
    sta raster_split_timer_pending
    sta raster_split_active
    jsr raster_select_mode1
    jsr raster_restore_mode1_palette
    lda #$7F ; Restore the exact previous System VIA interrupt enables.
    sta IER
    lda raster_split_saved_ier
    ora #$80
    sta IER
    lda raster_split_old_irq
    sta $0204
    lda raster_split_old_irq + 1
    sta $0205
    lda #0
    sta raster_split_installed
    cli
@done:
    rts

; GFX installs this only while the split is requested. Pictures occupy rows
; 0..95; the following character row is a timing separator, not picture data.
raster_split_irq:
    stx raster_split_saved_x
    sty raster_split_saved_y
    lda USER_IFR
    and #$40
    jeq @chain
    lda raster_split_timer_pending
    jeq @chain
    cmp #2
    beq @guard
    dec raster_split_timer_pending ; Boundary state 1 -> idle.
    lda USER_T1CL ; Acknowledge this split's User VIA T1 event.
    lda USER_ACR
    and #$BF ; Stop free-running boundary IRQs until the next VSYNC.
    sta USER_ACR
    ; Park the borrowed counter beyond the next frame. BeebEm 4.23's
    ; underflow-edge state survives a high-counter write: rearming at an
    ; old short-period wrap can skip the guard IRQ and delay text by 32 rows.
    ; A long one-shot avoids those inter-frame wraps; the MOS clock is separate.
    lda #$FF
    sta USER_T1CL
    sta USER_T1CH
    jsr raster_restore_mode1_palette
    jsr raster_select_mode1
    jsr raster_restore_mos_clock_irq
    lda raster_split_saved_user_ier
    and #$40
    bne :+
    lda #$40
    sta USER_IER
:
@forward_enabled:
    lda IFR
    and IER
    and #$7F
    jne @chain
    lda USER_IFR
    and #$3F
    jne @chain
    jmp @handled

@guard:
    lda USER_T1CL
    ; Defer a pending MOS clock IRQ only across the final ~2 ms. Its timer
    ; keeps counting: this interval is shorter than one 10 ms tick, so no
    ; tick is lost. Otherwise MOS's keyboard/sound IRQ can delay the split
    ; far enough to recolour the first text raster.
    lda #$40
    sta IER
    dec raster_split_timer_pending ; Guard state 2 -> boundary state 1.
    bne @forward_enabled

@handled:
    lda $FC
    ldx raster_split_saved_x
    ldy raster_split_saved_y
    rti
@chain:
    lda $FC
    ldx raster_split_saved_x
    ldy raster_split_saved_y
    jmp (raster_split_old_irq)

; MOS may discover/acknowledge CA1 after IRQ1V has already checked it.
; Its event 4 notification still runs in that case. Preserve the event ABI,
; chain all unrelated events, and do not expose a newly enabled event 4 to
; an old handler whose owner had deliberately left that event disabled.
raster_split_event:
    php
    cmp #4
    bne @chain
    pha
    txa
    pha
    tya
    pha
    lda raster_split_active
    beq @restore
    lda raster_split_timer_pending
    bne @restore
    jsr raster_split_start_frame
@restore:
    lda raster_split_saved_event_enabled
    bne @restore_chain
    pla
    tay
    pla
    tax
    pla
    plp
    rts
@restore_chain:
    pla
    tay
    pla
    tax
    pla
@chain:
    plp
    jmp (raster_split_old_event)

raster_split_start_frame:
    jsr raster_restore_mos_clock_irq
    lda raster_split_saved_acr
    ora #$40 ; Reload the short guard interval at the first underflow.
    sta USER_ACR
    jsr raster_select_mode2
    ldx #0
@upper_palette:
    lda raster_split_palette,x
    and #7
    eor #7 ; ULA palette writes encode physical colour XOR 7.
    sta raster_split_palette_value
    txa
    asl a
    asl a
    asl a
    asl a
    and #$F0
    ora raster_split_palette_value
    sta ULA_PALETTE
    inx
    cpx #16
    bne @upper_palette
    lda USER_T1CL
    lda #<(RASTER_SPLIT_DELAY - RASTER_SPLIT_GUARD)
    sta USER_T1CL
    lda #>(RASTER_SPLIT_DELAY - RASTER_SPLIT_GUARD)
    sta USER_T1CH
    ; Change the reload latch, not the running counter. The second IRQ is
    ; anchored to VSYNC even if MOS delays servicing the first (guard) IRQ.
    lda #<RASTER_SPLIT_GUARD
    sta USER_T1LL
    lda #>RASTER_SPLIT_GUARD
    sta USER_T1LH
    lda #$C0
    sta USER_IER
    lda #2
    sta raster_split_timer_pending
    rts

raster_restore_mos_clock_irq:
    lda raster_split_saved_ier
    and #$40
    ora #$80
    sta IER
    rts

raster_select_mode1:
    lda #$18
    bne raster_select_mode
raster_select_mode2:
    lda #$14
raster_select_mode:
    ; MOS rewrites FE20 when blinking the cursor/flashing colours. Keep its
    ; control copy in sync or such a write can change mode halfway down a frame.
    ; Change only the mode/teletext bits, retaining the MOS cursor/flash phase.
    eor $0248
    and #$1E
    eor $0248
    sta $0248
    sta ULA_CONTROL
    rts

raster_restore_mode1_palette:
    ; MODE 1's two pixel bits drive ULA address bits 3 and 1. Bits 2 and 0
    ; are aliases, NOT the high two bits: all 16 entries must be restored
    ; after a MODE 2 palette. Pair each pen's four aliases without a loop.
    ; 128 CPU cycles + RTS, before 1 MHz bus stretching.
.repeat 4, pen
    lda graphics_palette + pen
    and #7
    eor #7
    ora #(((pen & 2) << 6) | ((pen & 1) << 5))
    sta ULA_PALETTE
    ora #$10
    sta ULA_PALETTE
    eor #$50
    sta ULA_PALETTE
    ora #$10
    sta ULA_PALETTE
.endrepeat
    rts

; User VIA T1 is anchored at System VIA VSYNC without consuming the MOS clock.
; Preserve all 96 picture rasters. The following eight blank rasters absorb
; palette changes and interrupt latency; MODE 1 text starts at pixel 104.
; Both language builds are instruction-cycle and rendered-frame checked.
; This is an emulator-only setting, not a physical Master calibration.
; See docs/master128-v3-split-emulator-check.md.
RASTER_SPLIT_DELAY = 7664
RASTER_SPLIT_GUARD = 2048
.endif

validate_raster_pack:
.if DAAD_BPLUS128
    lda #0
    sta raster_unsupported_mode
.endif
    lda graphics_size_lo
    ora graphics_size_hi
    jeq @ok ; A missing pack is valid for a text-only game.
    lda #1
    sta graphics_stream_bound_enabled
    lda graphics_size_lo
    sta graphics_stream_end_lo
    lda graphics_size_hi
    sta graphics_stream_end_hi
    lda #0
    sta graphics_offset_lo
    sta graphics_offset_hi
    ldx #0
@magic:
    jsr graphics_read_byte
    jcs @bad
    cmp raster_magic,x
    jne @bad
    inx
    cpx #4
    bne @magic
    jsr graphics_read_byte
    cmp #1
    beq :+
    cmp #2
    jne @bad
:
    sta raster_format_version
    jsr graphics_read_byte
    jne @bad
    jsr graphics_read_byte
    sta raster_picture_count_lo
    jsr graphics_read_byte
    sta raster_picture_count_hi
    jsr graphics_read_byte
    cmp #16
    jne @bad
    jsr graphics_read_byte
    jne @bad
    jsr graphics_read_byte
    cmp graphics_size_lo
    jne @bad
    jsr graphics_read_byte
    cmp graphics_size_hi
    jne @bad
    ldx #4
@reserved:
    jsr graphics_read_byte
    jcs @bad
    jne @bad
    inx
    cpx #8
    bne @reserved

    ; A 16-byte directory entry count is bounded before multiplying.
    lda raster_picture_count_hi
    cmp #16
    jcs @bad
    lda raster_picture_count_lo
    sta raster_entries_left_lo
    lda raster_picture_count_hi
    sta raster_entries_left_hi
    asl raster_entries_left_lo
    rol raster_entries_left_hi
    asl raster_entries_left_lo
    rol raster_entries_left_hi
    asl raster_entries_left_lo
    rol raster_entries_left_hi
    asl raster_entries_left_lo
    rol raster_entries_left_hi
    clc
    lda raster_entries_left_lo
    adc #16
    sta raster_directory_end_lo
    lda raster_entries_left_hi
    adc #0
    sta raster_directory_end_hi
    jcs @bad
    lda raster_directory_end_hi
    cmp graphics_size_hi
    bcc @directory_extent_ok
    jne @bad
    lda raster_directory_end_lo
    cmp graphics_size_lo
    bcc @directory_extent_ok
    beq @directory_extent_ok
    jcs @bad
@directory_extent_ok:
    lda #16
    sta graphics_offset_lo
    lda #0
    sta graphics_offset_hi
    lda #$FF
    sta raster_previous_id
    lda raster_picture_count_lo
    sta raster_entries_left_lo
    lda raster_picture_count_hi
    sta raster_entries_left_hi
    lda #0
    sta raster_entries_validated_lo
    sta raster_entries_validated_hi
@entry:
    lda raster_entries_left_lo
    ora raster_entries_left_hi
    jeq @ok
    jsr graphics_read_byte
    jcs @bad
    cmp #255
    jeq @bad
    ldx raster_previous_id
    cpx #$FF
    beq @first_id
    cmp raster_previous_id
    jcc @bad
    jeq @bad
@first_id:
    sta raster_previous_id
    jsr graphics_read_byte
    jcs @bad
    cmp #1
    beq @mode1
.if DAAD_BPLUS128
    cmp #2
    jne @bad
    lda #1
    sta raster_unsupported_mode
    jmp @bad
.else
    cmp #2
    jne @bad
    sta raster_entry_mode
    jmp @dimensions
.endif
@mode1:
    sta raster_entry_mode
@dimensions:
    jsr graphics_read_byte
    sta raster_dimension_lo
    sta raster_picture_width_lo
    jsr graphics_read_byte
    jcs @bad
    sta raster_dimension_hi
    sta raster_picture_width_hi
    cmp #2
    jcs @bad
    lda raster_dimension_lo
    ora raster_dimension_hi
    jeq @bad
    ldx raster_entry_mode
    cpx #1
    bne @mode2_width
    lda raster_dimension_hi
    beq @mode1_width_low
    lda raster_dimension_lo
    cmp #65
    jcs @bad
@mode1_width_low:
    lda raster_dimension_lo
    and #3
    jne @bad
    jmp @height
@mode2_width:
    lda raster_dimension_hi
    jne @bad
    lda raster_dimension_lo
    cmp #161
    jcs @bad
    lda raster_dimension_lo
    and #1
    jne @bad
@height:
    jsr graphics_read_byte
    sta raster_dimension_lo
    sta raster_picture_height_lo
    jsr graphics_read_byte
    jcs @bad
    sta raster_picture_height_hi
    ldx raster_entry_mode
    cpx #1
    bne @mode2_height
    cmp #1
    bcc @height_low
    jne @bad
    lda raster_dimension_lo
    jne @bad
    jmp @skip_entry_tail
@height_low:
    lda raster_dimension_lo
    jeq @bad
    jmp @skip_entry_tail
@mode2_height:
    cmp #0
    jne @bad
    lda raster_dimension_lo
    jeq @bad
    cmp #97
    jcs @bad
@skip_entry_tail:
    ; Read and bound both payload ranges before accepting the directory record.
    jsr graphics_read_byte
    sta raster_palette_offset_lo
    jsr graphics_read_byte
    sta raster_palette_offset_hi
    jsr graphics_read_byte
    sta raster_rows_offset_lo
    jsr graphics_read_byte
    sta raster_rows_offset_hi
    jsr graphics_read_byte
    sta raster_rows_length_lo
    jsr graphics_read_byte
    sta raster_rows_length_hi
    lda raster_entry_mode
    cmp #1
    beq @palette_four
    lda #16
    bne @palette_size_ready
@palette_four:
    lda #4
@palette_size_ready:
    sta raster_palette_length
    clc
    adc raster_palette_offset_lo
    sta raster_palette_end_lo
    lda raster_palette_offset_hi
    adc #0
    sta raster_palette_end_hi
    jcs @bad
    lda raster_palette_offset_hi
    cmp raster_directory_end_hi
    jcc @bad
    bne @palette_after_directory
    lda raster_palette_offset_lo
    cmp raster_directory_end_lo
    jcc @bad
@palette_after_directory:
    lda raster_palette_end_hi
    cmp graphics_size_hi
    bcc @palette_inside_file
    jne @bad
    lda raster_palette_end_lo
    cmp graphics_size_lo
    bcc @palette_inside_file
    beq @palette_inside_file
    jcs @bad
@palette_inside_file:
    lda raster_rows_length_lo
    ora raster_rows_length_hi
    jeq @bad
    clc
    lda raster_rows_offset_lo
    adc raster_rows_length_lo
    sta raster_data_end_lo
    lda raster_rows_offset_hi
    adc raster_rows_length_hi
    sta raster_data_end_hi
    jcs @bad
    lda raster_rows_offset_hi
    cmp raster_directory_end_hi
    jcc @bad
    bne @rows_after_directory
    lda raster_rows_offset_lo
    cmp raster_directory_end_lo
    jcc @bad
@rows_after_directory:
    lda raster_data_end_hi
    cmp graphics_size_hi
    bcc @rows_inside_file
    jne @bad
    lda raster_data_end_lo
    cmp graphics_size_lo
    bcc @rows_inside_file
    beq @rows_inside_file
    jcs @bad
@rows_inside_file:
    ; The palette and row stream for one picture may not overlap.
    lda raster_palette_end_hi
    cmp raster_rows_offset_hi
    bcc @palette_disjoint
    bne @check_reverse_overlap
    lda raster_palette_end_lo
    cmp raster_rows_offset_lo
    bcc @palette_disjoint
    beq @palette_disjoint
@check_reverse_overlap:
    lda raster_data_end_hi
    cmp raster_palette_offset_hi
    bcc @palette_disjoint
    jne @bad
    lda raster_data_end_lo
    cmp raster_palette_offset_lo
    jcs @bad
@palette_disjoint:
    ; Compare this picture's payloads with every earlier directory record.
    lda raster_entries_validated_lo
    ora raster_entries_validated_hi
    jeq @cross_ranges_done
    lda graphics_offset_lo
    sta raster_compare_cursor_lo
    lda graphics_offset_hi
    sta raster_compare_cursor_hi
    lda #16
    sta graphics_offset_lo
    lda #0
    sta graphics_offset_hi
    lda raster_entries_validated_lo
    sta raster_compare_left_lo
    lda raster_entries_validated_hi
    sta raster_compare_left_hi
@compare_prior:
    lda raster_compare_left_lo
    ora raster_compare_left_hi
    jeq @restore_compare_cursor
    jsr graphics_read_byte ; Prior picture ID.
    jsr graphics_read_byte ; Prior mode.
    sta raster_previous_mode
    ldx #4
@skip_prior_dimensions:
    jsr raster_advance_read
    dex
    bne @skip_prior_dimensions
    jsr graphics_read_byte
    sta raster_previous_palette_lo
    jsr graphics_read_byte
    sta raster_previous_palette_hi
    jsr graphics_read_byte
    sta raster_previous_rows_lo
    jsr graphics_read_byte
    sta raster_previous_rows_hi
    jsr graphics_read_byte
    sta raster_previous_length_lo
    jsr graphics_read_byte
    sta raster_previous_length_hi
    lda raster_previous_mode
    cmp #1
    beq @prior_palette_four
    lda #16
    bne @prior_palette_size_ready
@prior_palette_four:
    lda #4
@prior_palette_size_ready:
    clc
    adc raster_previous_palette_lo
    sta raster_previous_palette_end_lo
    lda raster_previous_palette_hi
    adc #0
    sta raster_previous_palette_end_hi
    clc
    lda raster_previous_rows_lo
    adc raster_previous_length_lo
    sta raster_previous_rows_end_lo
    lda raster_previous_rows_hi
    adc raster_previous_length_hi
    sta raster_previous_rows_end_hi

    ; Current palette versus previous palette.
    lda raster_palette_offset_lo
    sta raster_range_a_start_lo
    lda raster_palette_offset_hi
    sta raster_range_a_start_hi
    lda raster_palette_end_lo
    sta raster_range_a_end_lo
    lda raster_palette_end_hi
    sta raster_range_a_end_hi
    lda raster_previous_palette_lo
    sta raster_range_b_start_lo
    lda raster_previous_palette_hi
    sta raster_range_b_start_hi
    lda raster_previous_palette_end_lo
    sta raster_range_b_end_lo
    lda raster_previous_palette_end_hi
    sta raster_range_b_end_hi
    jsr raster_ranges_overlap
    bcc @palette_pair_ok
    ; Only exact same-mode palette aliases may overlap. Equal mode implies
    ; equal length; matching starts therefore also guarantee matching ends.
    lda raster_entry_mode
    cmp raster_previous_mode
    jne @bad
    lda raster_palette_offset_lo
    cmp raster_previous_palette_lo
    jne @bad
    lda raster_palette_offset_hi
    cmp raster_previous_palette_hi
    jne @bad
@palette_pair_ok:
    ; Current palette versus previous row stream.
    lda raster_previous_rows_lo
    sta raster_range_b_start_lo
    lda raster_previous_rows_hi
    sta raster_range_b_start_hi
    lda raster_previous_rows_end_lo
    sta raster_range_b_end_lo
    lda raster_previous_rows_end_hi
    sta raster_range_b_end_hi
    jsr raster_ranges_overlap
    jcs @bad
    ; Current row stream versus both previous payloads.
    lda raster_rows_offset_lo
    sta raster_range_a_start_lo
    lda raster_rows_offset_hi
    sta raster_range_a_start_hi
    lda raster_data_end_lo
    sta raster_range_a_end_lo
    lda raster_data_end_hi
    sta raster_range_a_end_hi
    lda raster_previous_palette_lo
    sta raster_range_b_start_lo
    lda raster_previous_palette_hi
    sta raster_range_b_start_hi
    lda raster_previous_palette_end_lo
    sta raster_range_b_end_lo
    lda raster_previous_palette_end_hi
    sta raster_range_b_end_hi
    jsr raster_ranges_overlap
    jcs @bad
    lda raster_previous_rows_lo
    sta raster_range_b_start_lo
    lda raster_previous_rows_hi
    sta raster_range_b_start_hi
    lda raster_previous_rows_end_lo
    sta raster_range_b_end_lo
    lda raster_previous_rows_end_hi
    sta raster_range_b_end_hi
    jsr raster_ranges_overlap
    jcs @bad
    ldx #4
@skip_prior_reserved:
    jsr raster_advance_read
    dex
    bne @skip_prior_reserved
    sec
    lda raster_compare_left_lo
    sbc #1
    sta raster_compare_left_lo
    lda raster_compare_left_hi
    sbc #0
    sta raster_compare_left_hi
    jmp @compare_prior
@restore_compare_cursor:
    lda raster_compare_cursor_lo
    sta graphics_offset_lo
    lda raster_compare_cursor_hi
    sta graphics_offset_hi
@cross_ranges_done:
    ; Store the cursor after the entry so palette checks can use the reader.
    lda graphics_offset_lo
    sta raster_reserved_offset_lo
    lda graphics_offset_hi
    sta raster_reserved_offset_hi
    lda raster_palette_offset_lo
    sta graphics_offset_lo
    lda raster_palette_offset_hi
    sta graphics_offset_hi
    ldx raster_palette_length
@palette_check:
    jsr graphics_read_byte
    jcs @bad
    cmp #8
    jcs @bad
    dex
    bne @palette_check
    lda raster_reserved_offset_lo
    sta graphics_offset_lo
    lda raster_reserved_offset_hi
    sta graphics_offset_hi
    jsr graphics_read_byte
    jcs @bad
    sta raster_codec
    beq :+
    cmp #1
    jne @bad
    lda raster_format_version
    cmp #2
    jne @bad
:
    ldx #3
@entry_reserved:
    jsr graphics_read_byte
    jcs @bad
    jne @bad
    dex
    bne @entry_reserved
    ; Validate every compressed scanline during startup, before Process 0.
    lda graphics_offset_lo
    sta raster_next_entry_lo
    lda graphics_offset_hi
    sta raster_next_entry_hi
    lda raster_rows_offset_lo
    sta graphics_offset_lo
    lda raster_rows_offset_hi
    sta graphics_offset_hi
    clc
    lda raster_rows_offset_lo
    adc raster_rows_length_lo
    sta raster_data_end_lo
    lda raster_rows_offset_hi
    adc raster_rows_length_hi
    sta raster_data_end_hi
    jsr raster_picture_row_width
    lda raster_picture_height_lo
    sta raster_rows_left_lo
    lda raster_picture_height_hi
    sta raster_rows_left_hi
    jsr raster_begin_stream
@validate_rows:
    lda raster_rows_left_lo
    ora raster_rows_left_hi
    beq @rows_validated
    jsr raster_decode_row
    bcs @bad
    sec
    lda raster_rows_left_lo
    sbc #1
    sta raster_rows_left_lo
    lda raster_rows_left_hi
    sbc #0
    sta raster_rows_left_hi
    jmp @validate_rows
@rows_validated:
    lda raster_lz_flags
    bne @bad
    lda graphics_offset_lo
    cmp raster_data_end_lo
    bne @bad
    lda graphics_offset_hi
    cmp raster_data_end_hi
    bne @bad
    lda raster_next_entry_lo
    sta graphics_offset_lo
    lda raster_next_entry_hi
    sta graphics_offset_hi
    lda graphics_size_lo
    sta graphics_stream_end_lo
    lda graphics_size_hi
    sta graphics_stream_end_hi
    sec
    lda raster_entries_left_lo
    sbc #1
    sta raster_entries_left_lo
    lda raster_entries_left_hi
    sbc #0
    sta raster_entries_left_hi
    inc raster_entries_validated_lo
    bne :+
    inc raster_entries_validated_hi
:
    jmp @entry
@ok:
    lda graphics_size_lo
    sta graphics_stream_end_lo
    lda graphics_size_hi
    sta graphics_stream_end_hi
    lda #1
    sta graphics_stream_bound_enabled
    lda #0
    sta buffered_picture_valid
    clc
    rts
@bad:
    sec
    rts

raster_ranges_overlap:
    lda raster_range_a_start_hi
    cmp raster_range_b_end_hi
    bcc @a_before_b_end
    bne @no
    lda raster_range_a_start_lo
    cmp raster_range_b_end_lo
    bcs @no
@a_before_b_end:
    lda raster_range_b_start_hi
    cmp raster_range_a_end_hi
    bcc @yes
    bne @no
    lda raster_range_b_start_lo
    cmp raster_range_a_end_lo
    bcc @yes
@no:
    clc
    rts
@yes:
    sec
    rts

raster_advance_read:
    inc graphics_offset_lo
    bne @ok
    inc graphics_offset_hi
@ok:
    rts

raster_find_picture:
    lda #0
    sta raster_error
    lda graphics_size_lo
    ora graphics_size_hi
    jeq @missing
    lda parameter_one
    sta raster_target_id
    lda #16
    sta graphics_offset_lo
    lda #0
    sta graphics_offset_hi
    lda raster_picture_count_lo
    sta raster_entries_left_lo
    lda raster_picture_count_hi
    sta raster_entries_left_hi
@scan:
    lda raster_entries_left_lo
    ora raster_entries_left_hi
    jeq @missing
    jsr graphics_read_byte
    jcs @error
    cmp raster_target_id
    beq @found
    jcs @missing
    lda #15
    clc
    adc graphics_offset_lo
    sta graphics_offset_lo
    bcc :+
    inc graphics_offset_hi
:
    sec
    lda raster_entries_left_lo
    sbc #1
    sta raster_entries_left_lo
    lda raster_entries_left_hi
    sbc #0
    sta raster_entries_left_hi
    jmp @scan
@found:
    jsr graphics_read_byte
    bcs @error
    sec
    sbc #1
    cmp raster_split_active
    bne @missing
    clc
    adc #1
    sta raster_entry_mode
    jsr graphics_read_byte
    sta raster_picture_width_lo
    jsr graphics_read_byte
    bcs @error
    sta raster_picture_width_hi
    jsr graphics_read_byte
    sta raster_picture_height_lo
    jsr graphics_read_byte
    bcs @error
    sta raster_picture_height_hi
    jsr graphics_read_byte
    sta raster_palette_offset_lo
    jsr graphics_read_byte
    sta raster_palette_offset_hi
    jsr graphics_read_byte
    sta raster_rows_offset_lo
    jsr graphics_read_byte
    sta raster_rows_offset_hi
    jsr graphics_read_byte
    sta raster_rows_length_lo
    jsr graphics_read_byte
    bcs @error
    sta raster_rows_length_hi
    jsr graphics_read_byte
    bcs @error
    cmp #2
    bcs @error
    sta raster_codec
    clc
    rts
@error:
    lda #1
    sta raster_error
    sec
    rts
@missing:
    sec
    rts

raster_display_picture:
    ; MODE 2 owns its upper palette, never the four lower-region text colours.
    lda raster_palette_offset_lo
    sta graphics_offset_lo
    lda raster_palette_offset_hi
    sta graphics_offset_hi
    lda graphics_size_lo
    sta graphics_stream_end_lo
    lda graphics_size_hi
    sta graphics_stream_end_hi
    lda #1
    sta graphics_stream_bound_enabled
    lda #4
    ldx raster_entry_mode
    cpx #1
    beq :+
    lda #16
:
    sta raster_palette_length
    ldx #0
@palette:
    jsr graphics_read_byte
    jcs @bad
    cmp #8
    jcs @bad
    ldy raster_entry_mode
    cpy #1
    bne @upper_palette
    sta graphics_palette,x
    jmp @next_colour
@upper_palette:
    sta raster_split_palette,x
@next_colour:
    inx
    cpx raster_palette_length
    bne @palette
    lda raster_entry_mode
    cmp #2
    beq @palette_ready
    jsr install_graphics_palette
@palette_ready:

    ; Metadata stays immutable: repeated DISPLAY must decode the same width.
    jsr raster_prepare_viewport
    jsr raster_picture_row_width
    lda raster_full_row_bytes
    cmp raster_row_bytes
    bcc :+
    lda raster_row_bytes
:
    sta raster_row_bytes
    lda raster_picture_height_hi
    cmp raster_clip_rows_hi
    bcc @use_picture_height
    bne @keep_clip_height
    lda raster_picture_height_lo
    cmp raster_clip_rows_lo
    bcs @keep_clip_height
@use_picture_height:
    lda raster_picture_height_lo
    sta raster_clip_rows_lo
    lda raster_picture_height_hi
    sta raster_clip_rows_hi
@keep_clip_height:
    lda raster_rows_offset_lo
    sta graphics_offset_lo
    lda raster_rows_offset_hi
    sta graphics_offset_hi
    clc
    lda graphics_offset_lo
    adc raster_rows_length_lo
    sta raster_data_end_lo
    lda graphics_offset_hi
    adc raster_rows_length_hi
    sta raster_data_end_hi
    jcs @bad
    lda raster_data_end_hi
    cmp graphics_size_hi
    bcc @data_extent_ok
    bne @bad
    lda raster_data_end_lo
    cmp graphics_size_lo
    bcc @data_extent_ok
    beq @data_extent_ok
    bcs @bad
@data_extent_ok:
    lda raster_picture_height_lo
    sta raster_rows_left_lo
    lda raster_picture_height_hi
    sta raster_rows_left_hi
    lda #0
    sta raster_row_index_lo
    sta raster_row_index_hi
    jsr raster_begin_stream
@row:
    lda raster_rows_left_lo
    ora raster_rows_left_hi
    beq @complete
    jsr raster_decode_row
    bcs @bad
    lda raster_row_index_hi
    cmp raster_clip_rows_hi
    bcc @draw_row
    bne @next_row
    lda raster_row_index_lo
    cmp raster_clip_rows_lo
    bcs @next_row
@draw_row:
    jsr raster_write_row
@next_row:
    inc raster_row_index_lo
    bne :+
    inc raster_row_index_hi
:
    sec
    lda raster_rows_left_lo
    sbc #1
    sta raster_rows_left_lo
    lda raster_rows_left_hi
    sbc #0
    sta raster_rows_left_hi
    jmp @row
@complete:
    lda raster_lz_flags
    bne @bad
    lda graphics_offset_lo
    cmp raster_data_end_lo
    bne @bad
    lda graphics_offset_hi
    cmp raster_data_end_hi
    bne @bad
    clc
    rts
@bad:
    sec
    rts

raster_decode_row:
    lda #0
    sta raster_output_index
    lda raster_codec
    beq :+
    jmp raster_lz_row
:
    ; Bound each compressed row independently and expand into <=80 bytes.
    lda raster_data_end_lo
    sta graphics_stream_end_lo
    lda raster_data_end_hi
    sta graphics_stream_end_hi
    ; Startup validation and DISPLAY enable bounds for the complete call.
    jsr graphics_read_byte
    bcs @bad
    sta raster_encoded_length_lo
    jsr graphics_read_byte
    bcs @bad
    sta raster_encoded_length_hi
    clc
    lda graphics_offset_lo
    adc raster_encoded_length_lo
    sta raster_encoded_end_lo
    lda graphics_offset_hi
    adc raster_encoded_length_hi
    sta raster_encoded_end_hi
    bcs @bad
    lda raster_encoded_end_hi
    cmp raster_data_end_hi
    bcc @extent_ok
    bne @bad
    lda raster_encoded_end_lo
    cmp raster_data_end_lo
    bcc @extent_ok
    beq @extent_ok
@bad:
    sec
    rts
@extent_ok:
    lda raster_encoded_end_lo
    sta graphics_stream_end_lo
    lda raster_encoded_end_hi
    sta graphics_stream_end_hi
@token:
    lda graphics_offset_hi
    cmp raster_encoded_end_hi
    bcc @read_token
    bne @bad
    lda graphics_offset_lo
    cmp raster_encoded_end_lo
    beq @row_end
    bcs @bad
@read_token:
    jsr graphics_read_byte
    bcs @bad
    sta raster_token
    and #$7F
    clc
    adc #1
    sta raster_run_length
    lda raster_output_index
    clc
    adc raster_run_length
    cmp raster_full_row_bytes
    bcc @run_ok
    beq @run_ok
    bcs @bad
@run_ok:
    lda raster_token
    bmi @repeat
    ldy raster_run_length
@literal:
    jsr graphics_read_byte
    bcs @bad
    ldx raster_output_index
    sta raster_row_buffer,x
    inc raster_output_index
    dey
    bne @literal
    jmp @token
@repeat:
    jsr graphics_read_byte
    bcs @bad
    sta raster_run_value
    ldy raster_run_length
@repeat_byte:
    ldx raster_output_index
    lda raster_run_value
    sta raster_row_buffer,x
    inc raster_output_index
    dey
    bne @repeat_byte
    jmp @token
@row_end:
    lda raster_output_index
    cmp raster_full_row_bytes
    bne :+
    clc
    rts
:
    sec
    rts
.include "master128_lzss.inc"
.include "master128_raster_output.inc"

.endif

.if DAAD_V3_TEXT_ONLY = 0
; Startup already checked the immutable bundle identity while loading its font.
; PICTURE and vector calls share the bounded directory walk.
find_graphics_picture:
    jsr find_graphics_entry
    bcs @bad
    jsr graphics_read_byte
    bcs @bad
    cmp #2
    bcs @bad
    sta buffered_picture_kind
    ; Retain the entry font (0xFF inherits the bundle default).
    jsr graphics_read_byte
    bcs @bad
    jsr graphics_read_byte
    bcs @bad
    sta graphics_font_id
    ldx #0
@palette:
    jsr graphics_read_byte
    bcs @bad
    sta graphics_palette, x
    inx
    cpx #14 ; Palette, pens, rectangle, stream offset and length, in file order.
    bne @palette
    clc
    rts
@bad:
    sec
    rts

find_graphics_font:
    ; Resolve the entry's font ID to its bundle bitmap without copying the
    ; 2 KiB glyph table into resident RAM.
    lda graphics_stream_bound_enabled
    sta graphics_stream_bound_saved
    lda #0
    sta graphics_stream_bound_enabled
    lda #22
    sta graphics_offset_lo
    lda #0
    sta graphics_offset_hi
    jsr graphics_read_byte
    jcs @bad
    sta graphics_header_font_id
    lda graphics_font_id
    cmp #$FF
    bne @font_ready
    lda graphics_header_font_id
    sta graphics_font_id
@font_ready:
    lda #16
    sta graphics_offset_lo
    lda #0
    sta graphics_offset_hi
    jsr graphics_read_byte
    jcs @bad
    sta graphics_font_count
    lda #20
    sta graphics_offset_lo
    jsr graphics_read_byte
    jcs @bad
    sta graphics_font_directory_lo
    jsr graphics_read_byte
    bcs @bad
    sta graphics_font_directory_hi
@font_entry:
    lda graphics_font_count
    beq @bad
    lda graphics_font_directory_lo
    sta graphics_offset_lo
    lda graphics_font_directory_hi
    sta graphics_offset_hi
    jsr graphics_read_byte
    bcs @bad
    cmp graphics_font_id
    beq @font_found
    clc
    lda graphics_font_directory_lo
    adc #12
    sta graphics_font_directory_lo
    bcc :+
    inc graphics_font_directory_hi
:
    dec graphics_font_count
    jmp @font_entry
@font_found:
    ; Accept old six-pixel metadata but always display all eight row bits.
    jsr graphics_read_byte
    bcs @bad
    cmp #6
    beq :+
    cmp #8
    bne @bad
:
    ldx #0
@skip_descriptor:
    jsr graphics_read_byte
    bcs @bad
    cmp font_geometry,x
    bne @bad
    inx
    cpx #6
    bne @skip_descriptor
    jsr graphics_read_byte
    bcs @bad
    sta graphics_font_offset_lo
    jsr graphics_read_byte
    bcs @bad
    sta graphics_font_offset_hi
    jsr graphics_read_byte
    bcs @bad
    cmp #0
    bne @bad
    jsr graphics_read_byte
    bcs @bad
    cmp #8
    bne @bad
    lda graphics_stream_bound_saved
    sta graphics_stream_bound_enabled
    clc
    rts
@bad:
    lda graphics_stream_bound_saved
    sta graphics_stream_bound_enabled
    sec
    rts

find_graphics_entry:
    lda #0
    sta graphics_stream_bound_enabled
    lda #8
    sta graphics_offset_lo
    lda #0
    sta graphics_offset_hi
    jsr graphics_read_byte
    bcs @bad
    sta graphics_entry_count_lo
    jsr graphics_read_byte
    bcs @bad
    sta graphics_entry_count_hi
    jsr graphics_read_byte
    cmp #24
    bne @bad
    jsr graphics_read_byte
    bne @bad
    lda #24
    sta graphics_directory_lo
    lda #0
    sta graphics_directory_hi
@entry:
    lda graphics_entry_count_lo
    ora graphics_entry_count_hi
    beq @bad
    lda graphics_directory_lo
    sta graphics_offset_lo
    lda graphics_directory_hi
    sta graphics_offset_hi
    jsr graphics_read_byte
    bcs @bad
    cmp graphics_target_id
    beq @matched
    clc
    lda graphics_directory_lo
    adc #20
    sta graphics_directory_lo
    bcc :+
    inc graphics_directory_hi
:
    lda graphics_entry_count_lo
    bne :+
    dec graphics_entry_count_hi
:
    dec graphics_entry_count_lo
    jmp @entry
@matched:
    clc
    rts
@bad:
    sec
    rts

find_graphics_subroutine:
    jsr find_graphics_entry
    bcs @bad
    jsr graphics_read_byte
    bcs @bad
    cmp #1
    bne @bad
    jsr graphics_read_byte
    bcs @bad
    jsr graphics_read_byte
    bcs @bad
    sta graphics_target_font_id
    ldx #10
@skip_record:
    jsr graphics_read_byte
    bcs @bad
    dex
    bne @skip_record
    jsr graphics_read_byte
    bcs @bad
    sta graphics_target_stream_lo
    jsr graphics_read_byte
    bcs @bad
    sta graphics_target_stream_hi
    jsr graphics_read_byte
    bcs @bad
    sta graphics_target_length_lo
    jsr graphics_read_byte
    bcs @bad
    sta graphics_target_length_hi
    lda #1
    sta graphics_stream_bound_enabled
    clc
    rts
@bad:
    sec
    rts

read_graphics_deltas:
    jsr graphics_read_byte
    bcs @bad
    sta graphics_delta_x
    jsr graphics_read_byte
    bcs @bad
    sta graphics_delta_y
    jmp transform_graphics_deltas
@bad:
    sec
    rts

transform_graphics_deltas:
    lda graphics_scale_code
    beq @mirror
    lda graphics_delta_x
    ldx graphics_delta_x_hi
    jsr scale_graphics_delta
    sta graphics_delta_x
    stx graphics_delta_x_hi
    lda graphics_delta_y
    ldx graphics_delta_y_hi
    jsr scale_graphics_delta
    sta graphics_delta_y
    stx graphics_delta_y_hi
@mirror:
    lda graphics_mirror_flags
    and #1
    beq @mirror_y
    lda graphics_delta_x
    eor #$FF
    clc
    adc #1
    sta graphics_delta_x
    lda graphics_delta_x_hi
    eor #$FF
    adc #0
    sta graphics_delta_x_hi
@mirror_y:
    lda graphics_mirror_flags
    and #2
    beq @done
    lda graphics_delta_y
    eor #$FF
    clc
    adc #1
    sta graphics_delta_y
    lda graphics_delta_y_hi
    eor #$FF
    adc #0
    sta graphics_delta_y_hi
@done:
    clc
    rts

scale_graphics_delta:
    sta graphics_scale_input
    sta graphics_scale_product_lo
    txa
    sta graphics_scale_sign
    sta graphics_scale_product_hi
    lda graphics_scale_code
    sec
    sbc #1
    sta graphics_scale_repeats
@multiply:
    lda graphics_scale_repeats
    beq @divide
    clc
    lda graphics_scale_product_lo
    adc graphics_scale_input
    sta graphics_scale_product_lo
    lda graphics_scale_product_hi
    adc graphics_scale_sign
    sta graphics_scale_product_hi
    dec graphics_scale_repeats
    jmp @multiply
@divide:
    ldx #3
@shift:
    lda graphics_scale_product_hi
    asl a
    ror graphics_scale_product_hi
    ror graphics_scale_product_lo
    dex
    bne @shift
    lda graphics_scale_product_lo
    ldx graphics_scale_product_hi
    rts

graphics_read_command_byte:
    lda graphics_offset_hi
    cmp graphics_stream_end_hi
    bcc @read
    bne @bad
    lda graphics_offset_lo
    cmp graphics_stream_end_lo
    bcs @bad
@read:
    jmp graphics_read_byte
@bad:
    sec
    rts

.include "master128_fill.inc"

graphics_fill_candidate_visible:
    lda graphics_fill_candidate_x_hi
    cmp graphics_clip_left_hi
    bcc @outside
    bne @check_right
    lda graphics_fill_candidate_x_lo
    cmp graphics_clip_left_lo
    bcc @outside
@check_right:
    lda graphics_fill_candidate_x_hi
    cmp graphics_clip_right_hi
    bcc @check_y
    bne @outside
    lda graphics_fill_candidate_x_lo
    cmp graphics_clip_right_lo
    bcs @outside
@check_y:
    lda graphics_fill_candidate_y
    cmp graphics_clip_bottom_lo
    bcc @outside
    lda graphics_clip_top_hi
    bne @inside
    lda graphics_fill_candidate_y
    cmp graphics_clip_top_lo
    bcs @outside
@inside:
    sec
    rts
@outside:
    clc
    rts

graphics_pixel_to_plot:
    lda #0
    sta graphics_plot_x_hi
    lda graphics_pixel_x_lo
    asl a
    rol graphics_plot_x_hi
    asl a
    rol graphics_plot_x_hi
    sta osword_control
    lda graphics_pixel_x_hi
    asl a
    asl a
    clc
    adc graphics_plot_x_hi
    sta osword_control + 1
    lda graphics_y
    asl a
    asl a
    sta osword_control + 2
    lda graphics_y
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    sta osword_control + 3
    rts

emit_graphics_pixel_coordinates:
    jsr graphics_pixel_to_plot
    ldx #0
@byte:
    lda osword_control, x
    jsr OSWRCH
    inx
    cpx #4
    bne @byte
    rts

prepare_graphics_shade:
    lda graphics_fill_shaded
    bne load_graphics_glyph
    clc
    rts
load_graphics_glyph:
    lda #0
    sta graphics_stream_bound_enabled
    lda graphics_offset_lo
    sta graphics_resume_offset_lo
    lda graphics_offset_hi
    sta graphics_resume_offset_hi
    lda graphics_glyph
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    sta graphics_glyph_offset_hi
    lda graphics_glyph
    and #$1F
    asl a
    asl a
    asl a
    clc
    adc graphics_font_offset_lo
    sta graphics_offset_lo
    lda graphics_glyph_offset_hi
    adc graphics_font_offset_hi
    sta graphics_offset_hi
    ldx #0
@row:
    jsr graphics_read_byte
    bcs @restore_bad
    sta graphics_glyph_rows, x
    inx
    cpx #8
    bne @row
    clc
    bcc @restore
@restore_bad:
    sec
@restore:
    lda graphics_resume_offset_lo
    sta graphics_offset_lo
    lda graphics_resume_offset_hi
    sta graphics_offset_hi
    lda #1
    sta graphics_stream_bound_enabled
    ; Loads/stores preserve the success/error carry through shared cleanup.
    rts

.endif

restore_default_palette:
    ; Do not overwrite graphics_palette: it belongs to the buffered PICTURE.
    ; A later DISPLAY must still install that picture's game-selected palette.
    ldy #1
    bne install_palette
install_graphics_palette:
    ldy #0
install_palette:
    ldx #0
@palette:
    lda #19
    jsr OSWRCH
    txa
    jsr OSWRCH
    lda graphics_palette, x
    cpy #0
    beq :+
    lda default_palette, x
:
    jsr OSWRCH
    lda #0
    jsr OSWRCH
    jsr OSWRCH
    jsr OSWRCH
    inx
    cpx #4
    bne @palette
    rts

.if DAAD_V3_TEXT_ONLY = 0
display_graphics_picture:
    ldx #31
@save_workspace:
    lda $70,x
    pha
    dex
    bpl @save_workspace
    jsr render_graphics_picture
    php
    pla
    tay
    ldx #0
@restore_workspace:
    pla
    sta $70,x
    inx
    cpx #32
    bne @restore_workspace
    tya
    pha
    plp
    rts

render_graphics_picture:
    lda buffered_picture_kind
    bne @subroutine
    lda flags + 29
    and #$40
    bne :+
    jsr install_graphics_palette
:
    ; A location installs its window and clears it even for DISPLAY nonzero.
    ; Text pens survive; the clear uses this location's initial paper.
    ldx text_window_index
    ldy #0
@window:
    lda graphics_line,y
    sta window_top,x
    txa
    clc
    adc #8
    tax
    iny
    cpy #4
    bne @window
    ldx text_window_index
    lda #0
    sta window_cursor_x,x
    sta window_cursor_y,x
    jsr apply_window
    lda text_paper
    pha
    lda graphics_paper
    sta text_paper
    jsr apply_text_colours
    jsr clear_text_window
    pla
    sta text_paper
    jsr apply_text_colours
    jmp @clip
@subroutine:
    ; A buffered drawstring subroutine uses the live stream's window/pens
    ; and the previous vector endpoint; DISPLAY's operand is ignored.
    ldx text_window_index
    ldy #0
@stream_window:
    lda window_top,x
    sta graphics_line,y
    txa
    clc
    adc #8
    tax
    iny
    cpy #4
    bne @stream_window
    lda text_ink
    sta graphics_ink
    lda text_paper
    sta graphics_paper
@clip:
    jsr calculate_graphics_clip
    lda buffered_picture_kind
    bne @render
    lda parameter_one
    jne @done
@render:
    ; VDU 5 hides the hardware text cursor without redefining its shape.
    ; Window clearing is already complete; restore VDU 4 in condact_display.
    lda #5
    jsr OSWRCH
    jsr find_graphics_font
    jcs @bad
    lda graphics_stream_lo
    sta graphics_offset_lo
    lda graphics_stream_hi
    sta graphics_offset_hi
    lda #1
    sta graphics_stream_bound_enabled
    clc
    lda graphics_stream_lo
    adc graphics_stream_length_lo
    sta graphics_stream_end_lo
    lda graphics_stream_hi
    adc graphics_stream_length_hi
    sta graphics_stream_end_hi
    lda graphics_ink
    sta graphics_current_ink
    lda graphics_paper
    sta graphics_current_paper
    lda buffered_picture_kind
    bne @cursor_ready
    lda #0
    sta graphics_x
    sta graphics_x_hi
    sta graphics_y
@cursor_ready:
    lda #0
    sta graphics_call_depth
    sta graphics_scale_code
    sta graphics_mirror_flags
    sta graphics_command_count_lo
    sta graphics_command_count_hi
@command:
    jsr graphics_read_byte
    jcs @bad
    jsr decode_graphics_opcode
    jcs @bad
    cmp #0
    jeq @end_stream
    inc graphics_command_count_lo
    bne :+
    inc graphics_command_count_hi
    bne :+
    jmp @bad
:
    cmp #1
    beq @move_abs
    cmp #2
    beq @plot_abs
    cmp #3
    beq @move_rel
    cmp #4
    beq @line_rel
    cmp #5
    beq @fill_rel
    cmp #6
    beq @shade_rel
    cmp #7
    jeq @block_to
    cmp #8
    jeq @set_ink
    cmp #9
    jeq @set_paper
    cmp #10
    jeq @text
    cmp #11
    jeq @call_subroutine
    ; Unknown drawing opcodes fail explicitly instead of being misread.
    jmp @bad
@move_abs:
    jsr read_graphics_point
    bcs @move_abs_bad
    jmp @command
@move_abs_bad:
    sec
    rts
@plot_abs:
    jsr read_graphics_point
    bcs @plot_abs_bad
    jsr plot_graphics_point
    jmp @command
@plot_abs_bad:
    sec
    rts
@move_rel:
    jsr read_graphics_deltas
    bcs @move_rel_bad
    jsr advance_graphics_cursor
    bcs @move_rel_bad
    jmp @command
@move_rel_bad:
    sec
    rts
@line_rel:
    jsr read_graphics_deltas
    bcs @line_rel_bad
    lda graphics_x
    sta graphics_line_start_x
    lda graphics_x_hi
    sta graphics_line_start_x_hi
    lda graphics_y
    sta graphics_line_start_y
    jsr advance_graphics_cursor
    bcs @line_rel_bad
    jsr draw_graphics_line
    jmp @command
@line_rel_bad:
    sec
    rts
@fill_rel:
    lda #0
    sta graphics_fill_shaded
    beq @fill_common
@shade_rel:
    lda #1
    sta graphics_fill_shaded
@fill_common:
    jsr read_graphics_deltas
    bcs @shade_rel_bad
    lda #$FF
    ldx graphics_fill_shaded
    beq @fill_glyph_ready
    jsr graphics_read_byte
    bcs @shade_rel_bad
@fill_glyph_ready:
    sta graphics_glyph
    jsr run_graphics_fill
    bcs @shade_rel_bad
    jmp @command
@shade_rel_bad:
    sec
    rts
@block_to:
    lda graphics_command_x_hi
    sta graphics_block_end_x_hi
    jsr graphics_read_byte
    bcs @block_to_bad
    sta graphics_block_end_x
    lda graphics_block_end_x_hi
    beq :+
    lda graphics_block_end_x
    cmp #64
    bcs @block_to_bad
:
    jsr graphics_read_byte
    bcs @block_to_bad
    sta graphics_block_end_y
    jsr fill_graphics_block
    jmp @command
@block_to_bad:
    sec
    rts
@set_ink:
    jsr graphics_read_byte
    bcs @set_ink_bad
    cmp #4
    bcs @set_ink_bad
    sta graphics_current_ink
    jmp @command
@set_ink_bad:
    sec
    rts
@set_paper:
    jsr graphics_read_byte
    bcs @set_paper_bad
    cmp #4
    bcs @set_paper_bad
    sta graphics_current_paper
    jmp @command
@set_paper_bad:
    sec
    rts
@text:
    lda graphics_command_x_hi
    sta graphics_text_x_hi
    jsr graphics_read_byte
    bcs @text_bad
    sta graphics_glyph
    jsr graphics_read_byte
    bcs @text_bad
    sta graphics_text_x
    lda graphics_text_x_hi
    beq :+
    lda graphics_text_x
    cmp #64
    bcs @text_bad
:
    jsr graphics_read_byte
    bcs @text_bad
    sta graphics_text_y
    lda graphics_y
    pha
    jsr draw_graphics_text
    pla
    sta graphics_y
    bcs @text_bad
    jmp @command
@text_bad:
    sec
    rts
@call_subroutine:
    jsr graphics_read_byte
    bcs @call_header_bad
    sta graphics_target_id
    jsr graphics_read_byte
    bcs @call_header_bad
    cmp #8
    bcs @call_header_bad
    sta graphics_child_scale
    jsr graphics_read_byte
    bcs @call_header_bad
    sta graphics_child_mirror
    and #$FC
    bne @call_header_bad
    lda graphics_call_depth
    cmp #10
    bcs @call_header_bad
    jmp @call_subroutine_ready
@call_header_bad:
    sec
    rts
@call_subroutine_ready:
    jsr graphics_call_frame_index
    ldy #8
@save_call:
    lda graphics_live_frame,y
    sta graphics_call_frames,x
    dex
    dey
    bpl @save_call
    jsr find_graphics_subroutine
    bcs @call_subroutine_bad
    lda graphics_target_font_id
    cmp #$FF
    bne @target_font_ready
    lda graphics_header_font_id
    jmp @store_target_font
@target_font_ready:
    lda graphics_target_font_id
@store_target_font:
    sta graphics_font_id
    jsr find_graphics_font
    bcs @call_subroutine_bad
    ldx graphics_call_depth
    lda graphics_target_stream_lo
    sta graphics_offset_lo
    lda graphics_target_stream_hi
    sta graphics_offset_hi
    clc
    lda graphics_target_stream_lo
    adc graphics_target_length_lo
    sta graphics_stream_end_lo
    lda graphics_target_stream_hi
    adc graphics_target_length_hi
    sta graphics_stream_end_hi
    lda graphics_child_scale
    sta graphics_scale_code
    lda graphics_child_mirror
    sta graphics_mirror_flags
    inc graphics_call_depth
    jmp @command
@call_subroutine_bad:
    sec
    rts
@end_stream:
    lda graphics_offset_lo
    cmp graphics_stream_end_lo
    bne @bad
    lda graphics_offset_hi
    cmp graphics_stream_end_hi
    bne @bad
    lda graphics_call_depth
    beq @done
    dec graphics_call_depth
    jsr graphics_call_frame_index
    ldy #8
@restore_call:
    lda graphics_call_frames,x
    sta graphics_live_frame,y
    dex
    dey
    bpl @restore_call
    jmp @command
@done:
    lda buffered_picture_kind
    bne :+
    lda flags + 29
    and #$40
    beq :+
    jsr install_graphics_palette
:
    clc
    rts
@bad:
    sec
    rts

graphics_call_frame_index:
    lda graphics_call_depth
    asl a
    asl a
    asl a
    adc graphics_call_depth ; Depth <= 9: ASL and both sums leave C clear.
    adc #8
    tax
    rts

calculate_graphics_clip:
    ; The window is a half-open rectangle in the top-origin 40×32 grid.
    lda graphics_column
    asl a
    asl a
    asl a
    sta graphics_clip_left_lo
    lda #0
    rol a
    sta graphics_clip_left_hi
    clc
    lda graphics_column
    adc graphics_width
    asl a
    asl a
    asl a
    sta graphics_clip_right_lo
    lda #0
    rol a
    sta graphics_clip_right_hi
    lda #32
    sec
    sbc graphics_line
    sbc graphics_height
    asl a
    asl a
    asl a
    sta graphics_clip_bottom_lo
    lda #0
    rol a
    sta graphics_clip_bottom_hi
    lda #32
    sec
    sbc graphics_line
    asl a
    asl a
    asl a
    sta graphics_clip_top_lo
    lda #0
    rol a
    sta graphics_clip_top_hi
    ; Let the MOS clip native line primitives to this picture's pixel window.
    ; VDU 24 takes inclusive PLOT-unit bounds, so subtract one from the
    ; half-open right and top edges after multiplying by four.
    lda #24
    jsr OSWRCH
    ldx #0
@bound:
    lda graphics_bound_order,x
    tay
    lda graphics_clip_left_lo,y
    sta graphics_bound_lo
    lda graphics_clip_left_hi,y
    sta graphics_bound_hi
    txa
    lsr a ; Left/bottom inclusive, right/top exclusive.
    sta graphics_bound_exclusive
    jsr emit_graphics_bound
    inx
    cpx #4
    bne @bound
    rts

emit_graphics_bound:
    ; Convert a pixel coordinate to PLOT units (×4), optionally exclusive.
    lda graphics_bound_hi
    sta graphics_plot_y_hi
    lda graphics_bound_lo
    asl a
    rol graphics_plot_y_hi
    asl a
    rol graphics_plot_y_hi
    sta graphics_plot_y_lo
    lda graphics_bound_exclusive
    beq @emit
    sec
    lda graphics_plot_y_lo
    sbc #1
    sta graphics_plot_y_lo
    lda graphics_plot_y_hi
    sbc #0
    sta graphics_plot_y_hi
@emit:
    lda graphics_plot_y_lo
    jsr OSWRCH
    lda graphics_plot_y_hi
    jmp OSWRCH

draw_graphics_line:
    ; Set GCOL from the source flags, then use the BBC's native all-octant
    ; line rasterizer. The VDU 24 window above clips it without a framebuffer.
    jsr set_graphics_draw_colour
    bcs @bad
    lda #25
    jsr OSWRCH
    lda #4
    jsr OSWRCH
    lda graphics_line_start_x
    ldx graphics_line_start_x_hi
    jsr emit_normalized_graphics_x
    lda graphics_line_start_y
    jsr emit_normalized_graphics_y
    lda #25
    jsr OSWRCH
    lda #5
    jsr OSWRCH
    lda graphics_x
    ldx graphics_x_hi
    jsr emit_normalized_graphics_x
    lda graphics_y
    jsr emit_normalized_graphics_y
    clc
    rts
@bad:
    sec
    rts

; Shared line/point GCOL selection, including invalid XOR+paper rejection.
set_graphics_draw_colour:
    lda graphics_draw_flags
    and #2
    beq @overwrite
    lda graphics_draw_flags
    and #1
    bne @bad
    lda #18
    jsr OSWRCH
    lda #3
    jsr OSWRCH
    lda #1
    jsr OSWRCH
    clc
    rts
@overwrite:
    lda graphics_draw_flags
    and #1
    beq @use_ink
    lda graphics_current_paper
    jmp @colour
@use_ink:
    lda graphics_current_ink
@colour:
    pha
    lda #18
    jsr OSWRCH
    lda #0
    jsr OSWRCH
    pla
    jsr OSWRCH
    clc
    rts
@bad:
    sec
    rts

fill_graphics_block:
    ; Pixel-native corners, with no cell or byte rounding.
    lda graphics_x
    sta graphics_block_left_lo
    lda graphics_x_hi
    sta graphics_block_left_hi
    lda graphics_block_end_x
    sta graphics_block_right_lo
    lda graphics_block_end_x_hi
    sta graphics_block_right_hi
    lda graphics_y
    sta graphics_block_bottom
    lda graphics_block_end_y
    sta graphics_block_top
    lda graphics_block_left_hi
    cmp graphics_block_right_hi
    bcc @order_y
    bne @swap_x
    lda graphics_block_left_lo
    cmp graphics_block_right_lo
    bcc @order_y
    beq @order_y
@swap_x:
    lda graphics_block_left_lo
    pha
    lda graphics_block_right_lo
    sta graphics_block_left_lo
    pla
    sta graphics_block_right_lo
    lda graphics_block_left_hi
    pha
    lda graphics_block_right_hi
    sta graphics_block_left_hi
    pla
    sta graphics_block_right_hi
@order_y:
    lda graphics_block_bottom
    cmp graphics_block_top
    bcc @draw
    beq @draw
    lda graphics_block_bottom
    ldx graphics_block_top
    stx graphics_block_bottom
    sta graphics_block_top
@draw:
draw_graphics_block:
    lda graphics_y
    pha
    lda #18
    jsr OSWRCH
    lda #0
    jsr OSWRCH
    lda graphics_current_ink
    jsr OSWRCH
@row:
    lda graphics_block_bottom
    sta graphics_y
    lda #25
    jsr OSWRCH
    lda #4
    jsr OSWRCH
    lda graphics_block_left_lo
    sta graphics_pixel_x_lo
    lda graphics_block_left_hi
    sta graphics_pixel_x_hi
    jsr emit_graphics_pixel_coordinates
    lda #25
    jsr OSWRCH
    lda #5
    jsr OSWRCH
    lda graphics_block_right_lo
    sta graphics_pixel_x_lo
    lda graphics_block_right_hi
    sta graphics_pixel_x_hi
    jsr emit_graphics_pixel_coordinates
    lda graphics_block_bottom
    cmp graphics_block_top
    beq @done
    inc graphics_block_bottom
    jmp @row
@done:
    pla
    sta graphics_y
    clc
    rts

draw_graphics_text:
    ; Share the eight-byte glyph fetch with SHADE; no duplicate bank walker.
    jsr load_graphics_glyph
    bcs @bad
    lda #0
    sta graphics_text_row
@row:
    ldx graphics_text_row
    lda graphics_glyph_rows,x
    sta graphics_font_row
    lda #0
    sta graphics_text_column
@column:
    lda graphics_font_row
    and #$80
    beq @paper_pixel
    lda #0
    beq @flags_ready
@paper_pixel:
    lda #1
@flags_ready:
    sta graphics_draw_flags
    lda graphics_text_x
    clc
    adc graphics_text_column
    sta graphics_pixel_x_lo
    lda graphics_text_x_hi
    adc #0
    sta graphics_pixel_x_hi
    lda graphics_text_y
    sec
    sbc graphics_text_row
    bcc @next_pixel
    sta graphics_y
    jsr plot_graphics_pixel
@next_pixel:
    asl graphics_font_row
    inc graphics_text_column
    lda graphics_text_column
    cmp #8
    bne @column
    inc graphics_text_row
    lda graphics_text_row
    cmp #8
    bne @row
    clc
    rts
@bad:
    sec
    rts

; V2 uses bits 7/6 for ninth X/Y bits and 4/5 for INVERSE/OVER.
; For relative deltas the ninth bits are signs: high byte 0 or $FF.
decode_graphics_opcode:
    sta graphics_opcode
    and #$0F
    cmp #12
    bcs @bad
    tax
    lda graphics_opcode
    and graphics_reserved_bits,x
    bne @bad
    lda graphics_opcode
    lsr a
    lsr a
    lsr a
    lsr a
    and #3
    sta graphics_draw_flags
    lda graphics_opcode
    asl a
    lda #0
    sbc #0
    eor #$FF
    sta graphics_delta_x_hi
    lda graphics_opcode
    asl a
    asl a
    lda #0
    sbc #0
    eor #$FF
    sta graphics_delta_y_hi
    lda graphics_opcode
    asl a
    lda #0
    rol a
    sta graphics_command_x_hi
    lda graphics_opcode
    and #$0F
    clc
    rts
@bad:
    sec
    rts

read_graphics_point:
    lda graphics_command_x_hi
    sta graphics_x_hi
    jsr graphics_read_byte
    bcs @bad
    sta graphics_x
    jsr graphics_read_byte
    bcs @bad
    sta graphics_y
    jmp validate_graphics_cursor
@bad:
    sec
    rts

advance_graphics_cursor:
    clc
    lda graphics_x
    adc graphics_delta_x
    sta graphics_x
    lda graphics_x_hi
    adc graphics_delta_x_hi
    sta graphics_x_hi
    clc
    lda graphics_y
    adc graphics_delta_y
    sta graphics_y
    lda #0
    adc graphics_delta_y_hi
    bne graphics_cursor_bad
validate_graphics_cursor:
    lda graphics_x_hi
    beq @ok
    cmp #1
    bne graphics_cursor_bad
    lda graphics_x
    cmp #64
    bcs graphics_cursor_bad
@ok:
    clc
    rts
graphics_cursor_bad:
    sec
    rts

emit_normalized_graphics_y:
    ldx #0
emit_normalized_graphics_x:
    ; A/X hold a native pixel X low/high pair.
    stx graphics_pixel_x_hi
    sta graphics_pixel_x_lo
    txa
    sta graphics_plot_x_hi
    lda graphics_pixel_x_lo
    asl a
    rol graphics_plot_x_hi
    asl a
    rol graphics_plot_x_hi
    jsr OSWRCH
    lda graphics_plot_x_hi
    jmp OSWRCH

plot_graphics_point:
    lda graphics_x
    sta graphics_pixel_x_lo
    lda graphics_x_hi
    sta graphics_pixel_x_hi
    jmp plot_graphics_pixel

plot_graphics_pixel:
    ; Reject points outside the selected window before issuing a BBC PLOT.
    lda graphics_pixel_x_hi
    cmp graphics_clip_left_hi
    bcc @clipped
    bne @check_right
    lda graphics_pixel_x_lo
    cmp graphics_clip_left_lo
    bcc @clipped
@check_right:
    lda graphics_pixel_x_hi
    cmp graphics_clip_right_hi
    bcc @check_y
    bne @clipped
    lda graphics_pixel_x_lo
    cmp graphics_clip_right_lo
    bcs @clipped
@check_y:
    lda graphics_clip_bottom_hi
    beq @bottom_low
    jmp @clipped
@bottom_low:
    lda graphics_y
    cmp graphics_clip_bottom_lo
    bcc @clipped
@check_top:
    lda graphics_clip_top_hi
    bne @inside_y
    lda graphics_y
    cmp graphics_clip_top_lo
    bcs @clipped
@inside_y:
    jsr set_graphics_draw_colour
    bcs @clipped
@plot:
    lda #25
    jsr OSWRCH
    lda #69                         ; Absolute point, foreground (not MOVE 0).
    jsr OSWRCH
    jsr emit_graphics_pixel_coordinates
@clipped:
    rts

.endif

; Read one byte from the mapped DDB extents, filling a bounded forward cache
; with MOS OSWORD &42 on a miss. A fill never crosses an extent or bank edge.
; Share the fatal-error checks rather than expanding them at every read site.
read_required_byte:
    jsr read_file_byte
    bcc @ok
    jmp data_error
@ok:
    rts
read_next_required_byte:
    jsr advance_read_offset
    jmp read_required_byte
advance_read_offset:
    inc read_offset_lo
    bne :+
    inc read_offset_hi
:
    rts
read_required_word:
    jsr read_file_word
    bcc @ok
    jmp data_error
@ok:
    rts

.if DAAD_BPLUS128
.segment "LOWCODE"
; Code in the selected resident sideways-RAM bank cannot page an asset bank
; directly. These short routines run below the screen window, change ROMSEL,
; copy the bounded data, then restore the active interpreter/extension bank.
bplus_read_bank_block:
    php
    sei
    lda side_address_lo
    sta bplus_read_load + 1
    lda side_address_hi
    clc
    adc #$80
    sta bplus_read_load + 2
    lda extent_bank
    sta $FE30
    ldx #0
bplus_read_copy:
bplus_read_load:
    lda $FFFF,x
    sta ddb_read_cache,x
    inx
    cpx read_cache_length
    bne bplus_read_copy
    lda BPLUS_ACTIVE_BANK
    sta $FE30
    plp
    rts

.if DAAD_V3_TEXT_ONLY
bplus_write_bank_byte:
    php
    sei
    lda side_address_lo
    sta bplus_write_store + 1
    lda side_address_hi
    clc
    adc #$80
    sta bplus_write_store + 2
    lda extent_bank
    sta $FE30
    lda indir_patch_value
bplus_write_store:
    sta $FFFF
    lda BPLUS_ACTIVE_BANK
    sta $FE30
    plp
    rts
.endif

; Invoke a DDB-resident native extension while its page is selected. The
; extension can call the stable &0E03/&0E06 entry points; those temporarily
; restore the resident page while servicing the read, then return to it.
bplus_call_extension:
    sta bplus_saved_a
    stx bplus_saved_x
    sty bplus_saved_y
    php
    sei
    lda extension_bank
    sta BPLUS_ACTIVE_BANK
    sta $F4
    sta $FE30
    lda bplus_saved_a
    ldx bplus_saved_x
    ldy bplus_saved_y
bplus_extension_target:
    jsr $FFFF
    cld
    lda BPLUS_RESIDENT_BANK
    sta BPLUS_ACTIVE_BANK
    sta $F4
    sta $FE30
    plp
    rts

bplus_extension_peek:
    lda #<extension_peek
    sta bplus_extension_target + 1
    lda #>extension_peek
    sta bplus_extension_target + 2
    jmp bplus_extension_gateway
bplus_extension_next:
    lda #<extension_next
    sta bplus_extension_target + 1
    lda #>extension_next
    sta bplus_extension_target + 2
bplus_extension_gateway:
    lda BPLUS_ACTIVE_BANK
    sta bplus_saved_bank
    lda BPLUS_RESIDENT_BANK
    sta BPLUS_ACTIVE_BANK
    sta $F4
    sta $FE30
    jsr bplus_extension_target
    php
    sta bplus_saved_a
    stx bplus_saved_x
    sty bplus_saved_y
    lda bplus_saved_bank
    sta BPLUS_ACTIVE_BANK
    sta $F4
    sta $FE30
    ldx bplus_saved_x
    ldy bplus_saved_y
    lda bplus_saved_a
    plp
    rts
.endif

.if DAAD_BPLUS128
.segment "LOWCODE"
.endif
read_file_byte:
.if DAAD_V3_TEXT_ONLY
    lda xmes_map_read
    beq @normal_file
    lda xmes_end_lo
    sta graphics_total_lo
    lda xmes_end_hi
    sta graphics_total_hi
    jmp @checked_limit
@normal_file:
.endif
.if DAAD_V3_TEXT_ONLY .and (DAAD_V3_RASTER = 0)
    lda ddb_map + 1
    sta graphics_total_lo
    lda ddb_map + 2
    sta graphics_total_hi
.else
    ; DDB reads stay within their file; graphics reads use the appended range.
    lda graphics_read_active
    bne @graphics_limit
    lda ddb_map + 1
    sta graphics_total_lo
    lda ddb_map + 2
    sta graphics_total_hi
    jmp @limit_ready
@graphics_limit:
    lda ddb_map + 1
    clc
    adc graphics_size_lo
    sta graphics_total_lo
    lda ddb_map + 2
    adc graphics_size_hi
    sta graphics_total_hi
@limit_ready:
.endif
.if DAAD_V3_TEXT_ONLY
@checked_limit:
.endif
    lda read_offset_hi
    cmp graphics_total_hi
    bcc @cache_check
    jne @bad
    lda read_offset_lo
    cmp graphics_total_lo
    jcs @bad

@cache_check:
    lda read_cache_valid
    beq @find_extent
    lda read_offset_hi
    cmp read_cache_start_hi
    bcc @find_extent
    bne @cache_delta
    lda read_offset_lo
    cmp read_cache_start_lo
    bcc @find_extent
@cache_delta:
    sec
    lda read_offset_lo
    sbc read_cache_start_lo
    sta read_cache_index
    lda read_offset_hi
    sbc read_cache_start_hi
    bne @find_extent
    lda read_cache_index
    cmp read_cache_length
    bcs @find_extent
    tax
    lda ddb_read_cache, x
    clc
    rts

@find_extent:
    lda #0
    sta map_extent_index
@extent:
    lda map_extent_index
    cmp map_count
    jeq @bad

    ; Row offset is 3 + extent_index * 7.
    lda map_extent_index
    asl a
    asl a
    asl a
    sec
    sbc map_extent_index
    clc
    adc #3
    tax

    lda ddb_map, x
    sta extent_start_lo
    inx
    lda ddb_map, x
    sta extent_start_hi
    inx
    lda ddb_map, x
    sta extent_bank
    inx
    lda ddb_map, x
    sta extent_bank_offset_lo
    inx
    lda ddb_map, x
    sta extent_bank_offset_hi
    inx
    lda ddb_map, x
    sta extent_length_lo
    inx
    lda ddb_map, x
    sta extent_length_hi

    ; Skip extents which begin after the requested file offset.
    lda read_offset_hi
    cmp extent_start_hi
    jcc @next_extent
    bne @offset_delta
    lda read_offset_lo
    cmp extent_start_lo
    jcc @next_extent

@offset_delta:
    sec
    lda read_offset_lo
    sbc extent_start_lo
    sta extent_delta_lo
    lda read_offset_hi
    sbc extent_start_hi
    sta extent_delta_hi

    lda extent_delta_hi
    cmp extent_length_hi
    bcc @inside_extent
    jne @next_extent
    lda extent_delta_lo
    cmp extent_length_lo
    jcs @next_extent

@inside_extent:
    lda extent_bank
.if DAAD_BPLUS128
    cmp #16
    jcs @bad
.else
    cmp #4
    jcc @bad
    cmp #8
    jcs @bad
.endif

    clc
    lda extent_bank_offset_lo
    adc extent_delta_lo
    sta side_address_lo
    lda extent_bank_offset_hi
    adc extent_delta_hi
    sta side_address_hi
    cmp #$40
    jcs @bad

    lda #0
    sta osword_control
    sta osword_control + 3
    sta osword_control + 4
    sta osword_control + 6
    lda extent_bank
    sta osword_control + 7
    lda side_address_lo
    sta osword_control + 8
    lda side_address_hi
    clc
    adc #$80
    sta osword_control + 9

    ; Limit the read by the bytes left in this extent.
    sec
    lda extent_length_lo
    sbc extent_delta_lo
    sta cache_remaining_lo
    lda extent_length_hi
    sbc extent_delta_hi
    sta cache_remaining_hi
    lda #READ_CACHE_SIZE
    sta read_cache_length
    lda cache_remaining_hi
    bne @bank_limit
    lda cache_remaining_lo
    cmp #READ_CACHE_SIZE
    bcs @bank_limit
    sta read_cache_length

@bank_limit:
    ; A 32-byte fill may approach the end of the sideways-RAM window.
    lda side_address_hi
    cmp #$3F
    bne @cache_ready
    lda side_address_lo
    cmp #($100 - READ_CACHE_SIZE)
    bcc @cache_ready
    lda #0
    sec
    sbc side_address_lo
    cmp read_cache_length
    bcs @bank_boundary_ready
    sta read_cache_length
@bank_boundary_ready:
    ; Keep the cache metadata synchronized with the fill start.
@cache_ready:
    lda read_offset_lo
    sta read_cache_start_lo
    lda read_offset_hi
    sta read_cache_start_hi
    lda #0
    sta read_cache_valid
    lda #<ddb_read_cache
    sta osword_control + 1
    lda #>ddb_read_cache
    sta osword_control + 2
    lda read_cache_length
    sta osword_control + 5
    lda #0
    sta osword_control + 6

.if DAAD_BPLUS128
    jsr bplus_read_bank_block
.else
    lda #$42
    ldx #<osword_control
    ldy #>osword_control
    jsr OSWORD
.endif
    lda #1
    sta read_cache_valid
    lda ddb_read_cache
    clc
    rts

@next_extent:
    inc map_extent_index
    jmp @extent

@bad:
    sec
    rts
.if DAAD_BPLUS128
.segment "CODE"
.endif

print_c_string_xy:
    stx print_text_load + 1
    sty print_text_load + 2
print_c_string:
    jsr finish_text_output
    lda #0
    sta print_text_index
print_c_string_next:
    ldy print_text_index
print_text_load:
    lda $FFFF, y
    beq print_c_string_done
    cmp #13
    beq @newline
    jsr OSWRCH
    jmp @advance
@newline:
    jsr OSNEWL
@advance:
    inc print_text_index
    bne print_c_string_next
print_c_string_done:
    rts

map_error:
    ldx #<map_error_text
    ldy #>map_error_text
    jmp print_error_abort

ddb_error:
    ldx #<unsupported_ddb_text
    ldy #>unsupported_ddb_text
    jmp print_error_abort

flag_location_error:
    lda #'1'
    bne game_error

object_location_error:
    lda #'2'
    bne game_error

data_error:
.if DAAD_BPLUS128 .and DAAD_V3_RASTER
    lda raster_unsupported_mode
    beq :+
    ldx #<bplus_mode2_error
    ldy #>bplus_mode2_error
    jmp print_error_abort
:
.endif
    ldx #<data_error_text
    ldy #>data_error_text
    jmp print_error_abort

unsupported_condact:
    PRINT_LITERAL unsupported_condact_text
    lda #' '
    jsr OSWRCH
    lda current_opcode
    lsr a
    lsr a
    lsr a
    lsr a
    jsr print_hex_digit
    lda current_opcode
    and #15
    jsr print_hex_digit
    jmp abort_to_basic

print_hex_digit:
    cmp #10
    bcc :+
    adc #6
:
    adc #'0'
    jmp OSWRCH

doall_error:
    lda #'4'
    bne game_error

process_overflow:
    lda #'3'
game_error:
    pha
    PRINT_LITERAL game_error_text
    pla
    jsr OSWRCH
    jmp abort_to_basic
print_error_abort:
    jsr print_c_string_xy
    jmp abort_to_basic

abort_to_basic:
.if DAAD_V3_RASTER
.if DAAD_BPLUS128 = 0
    jsr raster_restore_split_irq
.endif
.endif
    jsr finish_text_output
    jsr OSNEWL
    jsr restore_game_text_font
    ldx entry_stack_pointer
    txs
    lda entry_processor_status
    pha
    plp
    rts

prompt_text:
    .byte "> ",0
map_error_text:
    .byte "BAD DDB MAP",0
unsupported_ddb_text:
    .byte "UNSUPPORTED DDB",0
data_error_text:
    .byte "BAD DDB DATA",0
.if DAAD_BPLUS128 .and DAAD_V3_RASTER
bplus_mode2_error:
    .byte "B+ SUPPORTS MODE 1 PICTURES ONLY",0
.endif
game_error_text:
    .byte "GAME ERROR ",0
unsupported_condact_text:
    .byte "UNSUPPORTED CONDACT",0
.if DAAD_LANGUAGE_PROFILE = DAAD_LANGUAGE_SPANISH
loaded_text:
    .byte "PARTIDA CARGADA",13,0
invalid_save_text:
    .byte "NO HAY PARTIDA VALIDA",13,0
.else
loaded_text:
    .byte "GAME LOADED",13,0
invalid_save_text:
    .byte "NO VALID SAVE",13,0
.endif
default_save_filename:
    .byte "DAADSAV",13
save_name_control:
    .word save_name_input
    .byte 127,32,126
save_metadata_template:
    .byte "DAAD",1,0,0,0,0,1,0,0

; A = set ISDONE, F = flush pending text. Untagged handlers preserve status
; or implement their own status policy (QUIT, SYNONYM, PROCESS, PARSE, etc.).
DONE_TAG = $4000
FLUSH_TAG = $8000
.macro HANDLERS h0,h1,h2,h3
.if DAAD_BPLUS128
    ; Store bank-relative offsets so the top two bits remain available for
    ; DAAD's ISDONE and text-flush tags.
    .word h0 - $8000,h1 - $8000,h2 - $8000,h3 - $8000
.else
    .assert (h0 & $3FFF) >= _start, lderror, "invalid CondAct address/tag"
    .assert (h1 & $3FFF) >= _start, lderror, "invalid CondAct address/tag"
    .assert (h2 & $3FFF) >= _start, lderror, "invalid CondAct address/tag"
    .assert (h3 & $3FFF) >= _start, lderror, "invalid CondAct address/tag"
    .word h0,h1,h2,h3
.endif
.endmacro
; Everything through the last condition is addressed using 14 bits.
.if DAAD_BPLUS128
.assert get_condition_object >= $8000 .and get_condition_object < $C000, lderror, "B+ CondAct handlers exceed bank window"
.else
.assert get_condition_object < $4000, lderror, "CondAct handlers exceed tag space"
.endif
condact_dispatch_targets:
    HANDLERS condition_at,condition_notat,condition_atgt,condition_atlt
    HANDLERS condition_present,condition_absent,condition_worn,condition_notworn
    HANDLERS condition_carried,condition_notcarried,condact_chance,condition_zero
    HANDLERS condition_notzero,condition_equal,condition_greater,condition_less
    HANDLERS condition_adjective,condition_adverb,condact_external+DONE_TAG,condact_description+DONE_TAG
    HANDLERS condact_quit+FLUSH_TAG,condact_end+DONE_TAG+FLUSH_TAG,condact_done+DONE_TAG,condact_ok+DONE_TAG
    HANDLERS condact_anykey+DONE_TAG+FLUSH_TAG,condact_save+DONE_TAG+FLUSH_TAG,condact_load+FLUSH_TAG,condact_dprint+DONE_TAG
    HANDLERS condact_display+DONE_TAG+FLUSH_TAG,condact_clear_screen+DONE_TAG+FLUSH_TAG,condact_dropall+DONE_TAG,condact_auto+DONE_TAG
    HANDLERS condact_auto+DONE_TAG,condact_auto+DONE_TAG,condact_auto+DONE_TAG,condact_pause+DONE_TAG+FLUSH_TAG
    HANDLERS condact_synonym,condact_goto+DONE_TAG,condact_message+DONE_TAG,condact_remove+DONE_TAG
    HANDLERS condact_get+DONE_TAG,condact_drop+DONE_TAG,condact_wear+DONE_TAG,condact_destroy+DONE_TAG
    HANDLERS condact_create+DONE_TAG,condact_swap+DONE_TAG,condact_place+DONE_TAG,condact_set_flag+DONE_TAG
    HANDLERS condact_clear+DONE_TAG,condact_plus+DONE_TAG,condact_minus+DONE_TAG,condact_set+DONE_TAG
    HANDLERS condact_newline+DONE_TAG,condact_print+DONE_TAG,condact_system_message+DONE_TAG,condition_isat
    HANDLERS condact_setco+DONE_TAG,condact_space+DONE_TAG,condition_hasat,condition_hasnat
    HANDLERS condact_listobj+DONE_TAG,condact_external+DONE_TAG,condact_ramsave+DONE_TAG,condact_ramload
    HANDLERS condact_beep+DONE_TAG+FLUSH_TAG,condact_text_paper+DONE_TAG+FLUSH_TAG,condact_text_ink+DONE_TAG+FLUSH_TAG,invalid_condact+DONE_TAG
    HANDLERS condition_preposition,condition_noun2,condition_adjective2,condact_add+DONE_TAG
    HANDLERS condact_sub+DONE_TAG,condact_parse+DONE_TAG+FLUSH_TAG,condact_listat+DONE_TAG,condact_process
    HANDLERS condition_same,condact_mes+DONE_TAG,condact_window+DONE_TAG+FLUSH_TAG,condition_noteq
    HANDLERS condition_notsame,condact_mode+DONE_TAG,condact_winat+DONE_TAG+FLUSH_TAG,condact_time+DONE_TAG
.if DAAD_V3_RASTER
    HANDLERS condact_picture,condact_doall,condact_noop+DONE_TAG,condact_raster_gfx+DONE_TAG+FLUSH_TAG
.else
    HANDLERS condact_picture,condact_doall,condact_noop+DONE_TAG,condact_noop+DONE_TAG
.endif
    HANDLERS condition_isat,condact_weigh+DONE_TAG,condact_putin+DONE_TAG,condact_takeout+DONE_TAG
    HANDLERS condact_newtext+DONE_TAG,condact_ability+DONE_TAG,condact_weight+DONE_TAG,condact_random+DONE_TAG
    HANDLERS condact_input+DONE_TAG,condact_saveat+DONE_TAG+FLUSH_TAG,condact_backat+DONE_TAG+FLUSH_TAG,condact_printat+DONE_TAG+FLUSH_TAG
    HANDLERS condact_auto+DONE_TAG,condact_call+DONE_TAG,condact_puto+DONE_TAG,condact_notdone+DONE_TAG
    HANDLERS condact_auto+DONE_TAG,condact_auto+DONE_TAG,condact_move+DONE_TAG,condact_winsize+DONE_TAG+FLUSH_TAG
    HANDLERS condact_redo,condact_centre+DONE_TAG+FLUSH_TAG,condact_exit+DONE_TAG+FLUSH_TAG,condition_inkey
    HANDLERS condition_greater_flags,condition_less_flags,condition_isdone,condition_isndone
    HANDLERS condact_skip,condact_restart+DONE_TAG+FLUSH_TAG,condact_tab+DONE_TAG+FLUSH_TAG,condact_copyof+DONE_TAG
.if DAAD_V3_TEXT_ONLY
    HANDLERS condact_xmes+DONE_TAG,condact_copyoo+DONE_TAG,condact_indir,condact_copyfo+DONE_TAG
.else
    HANDLERS invalid_condact+DONE_TAG,condact_copyoo+DONE_TAG,invalid_condact+DONE_TAG,condact_copyfo+DONE_TAG
.endif
    HANDLERS condact_setat+DONE_TAG,condact_copyff+DONE_TAG,condact_copybf+DONE_TAG,condact_reset+DONE_TAG

.segment "TABLES"
condact_parameter_counts:
    .byte $55,$55,$55,$A9,$65,$00,$54,$01
    .byte $40,$56,$55,$69,$A9,$94,$51,$48
    .byte $56,$95,$56,$96,$A6,$A5,$AA,$58
    .byte $82,$18,$95,$10,$0A,$91,$9A,$2A
.if DAAD_V3_TEXT_ONLY = 0
bdg_magic:
    .byte "BBCG",2,0,1,0
graphics_reserved_bits:
    .byte $F0,$70,$40,$30,0,0,0,$70,$F0,$F0,$70,$F0
font_geometry:
    .byte 8,0,1,1,0,1 ; height, flags, bpp, row bytes, glyph count 256.
.endif
.if DAAD_V3_RASTER
.if DAAD_BPLUS128 = 0
    .export raster_split_irq, raster_split_active, raster_split_timer_pending
    .export raster_split_palette, graphics_palette
    .export raster_install_split_irq, raster_restore_split_irq
    .export raster_split_saved_ier, raster_split_saved_acr, raster_split_old_irq
    .export raster_split_event, raster_split_old_event, raster_split_saved_event_enabled
.else
    .export raster_split_active
.endif
raster_magic:
    .byte "B3R1"
.endif

decimal_powers_lo:
    .byte <10000,<1000,<100,<10,<1
decimal_powers_hi:
    .byte >10000,>1000,>100,>10,>1
default_palette:
    .byte 0,7,3,4 ; Black, White, Yellow, Blue (BBC physical colours).
graphics_pixel_bit_masks:
    .byte $80,$40,$20,$10,$08,$04,$02,$01

.segment "FLAGS"
flags:
    .res 256
current_location = flags + 38

.segment "OBJECTS"
objects:
    .res 255

.segment "PARSER"
parser_state_start:
.if DAAD_V3_RASTER
raster_split_active:       .res 1
.if DAAD_BPLUS128 = 0
raster_split_timer_pending:.res 1
raster_split_installed:    .res 1
raster_split_saved_ier:    .res 1
raster_split_saved_user_ier: .res 1
raster_split_saved_latch:  .res 2
raster_split_saved_acr:    .res 1
raster_split_old_irq:      .res 2
raster_split_old_event:    .res 2
raster_split_saved_event_enabled: .res 1
raster_split_saved_x:      .res 1
raster_split_saved_y:      .res 1
raster_split_palette_value:.res 1
.endif
raster_split_palette:      .res 16 ; Parsed MODE 2 palette; B+ rejects those records.
.if DAAD_BPLUS128
raster_unsupported_mode:   .res 1
.endif
.endif
extension_vectors:        .res 4
map_count:                 .res 1
map_copy_length:           .res 1
ddb_map:                   .res 61 + 2 * DAAD_V3_TEXT_ONLY
.if DAAD_V3_TEXT_ONLY
xmes_size_lo:              .res 1
xmes_size_hi:              .res 1
xmes_start_lo:             .res 1
xmes_start_hi:             .res 1
xmes_end_lo:               .res 1
xmes_end_hi:               .res 1
xmes_text_active:          .res 1
xmes_map_read:             .res 1
xmes_budget_lo:            .res 1
xmes_budget_hi:            .res 1
.endif
read_offset_lo:            .res 1
read_offset_hi:            .res 1
read_cache_start_lo:       .res 1
read_cache_start_hi:       .res 1
read_cache_length:         .res 1
read_cache_valid:          .res 1
read_cache_index:          .res 1
cache_remaining_lo:        .res 1
cache_remaining_hi:        .res 1
pointer_offset_lo:         .res 1
pointer_offset_hi:         .res 1
expected_end_lo:           .res 1
expected_end_hi:           .res 1
process_count:             .res 1
ddb_version:               .res 1
object_preserve_article:   .res 1
list_location:             .res 1
list_room:                 .res 1
list_index:                .res 1
list_count:                .res 1
list_saved_object:         .res 1
list_description_mode:     .res 1
object_names_lo:           .res 1
object_names_hi:           .res 1
auto_opcode:               .res 1
auto_pass:                 .res 1
auto_index:                .res 1
auto_location:             .res 1
location_count:            .res 1
object_count:              .res 1
object_copy_index:         .res 1
message_count:             .res 1
system_message_count:      .res 1
process_table_lo:          .res 1
process_table_hi:          .res 1
message_table_lo:          .res 1
message_table_hi:          .res 1
system_table_lo:           .res 1
system_table_hi:           .res 1
location_table_lo:         .res 1
location_table_hi:         .res 1
connections_table_lo:      .res 1
connections_table_hi:      .res 1
object_text_table_lo:      .res 1
object_text_table_hi:      .res 1
object_initial_lo:         .res 1
object_initial_hi:         .res 1
object_weight_table_lo:    .res 1
object_weight_table_hi:    .res 1
object_extra_table_lo:     .res 1
object_extra_table_hi:     .res 1
object_action_index:       .res 1
carried_weight:            .res 1
weight_scan_index:         .res 1
compressed_text_lo:        .res 1
compressed_text_hi:        .res 1
vocabulary_lo:             .res 1
vocabulary_hi:             .res 1
vocabulary_cursor_lo:      .res 1
vocabulary_cursor_hi:      .res 1
vocabulary_char_index:     .res 1
candidate_word:            .res 1
current_verb:              .res 1
current_noun:              .res 1
input_word:                .res 5
.if DAAD_LANGUAGE_PROFILE = DAAD_LANGUAGE_SPANISH
input_token_start:         .res 1
spanish_hablar_id:         .res 1
.endif
input_line:                .res 128 ; 127 characters plus terminator.
input_length:              .res 1
input_cursor:              .res 1
input_word_length:         .res 1
input_overflow:            .res 1
input_char:                .res 1
input_pending:             .res 1
input_saved_pending:       .res 1 ; Main queue snapshot restored by PARSE 1.
input_clause_verb:         .res 1
input_literal_verb:        .res 1
input_literal_cursor:      .res 1 ; Zero means no remaining quoted sentence.
input_literal_end:         .res 1 ; Closing quote offset (exclusive).
input_literal_mode:        .res 1
input_main_cursor:         .res 1
input_wait_timed:          .res 1
prompt_random_state:       .res 1
current_process:           .res 1
called_process:            .res 1
process_depth:             .res 1
process_succeeded:         .res 1 ; Live ISDONE status, shared across calls.
doall_active:              .res 1
doall_owner_depth:         .res 1
doall_resume_lo:           .res 1
doall_resume_hi:           .res 1
doall_entry_next_lo:       .res 1
doall_entry_next_hi:       .res 1
doall_indirect:            .res 1
doall_argument:            .res 1
doall_location:            .res 1
doall_scan_index:          .res 1
doall_last_object:         .res 1
paging_context:
text_no_final_newline:      .res 1
text_word_length:           .res 1
text_wrap_state:            .res 1
text_word:                  .res 40
word_lo:                    .res 1
word_hi:                    .res 1
message_index:              .res 1
text_character_set:         .res 1
object_message_substitute:  .res 1
object_message_skip_period: .res 1
object_description_mode:    .res 1
object_insertion_mode:      .res 1
object_description_has_period: .res 1
object_article_state:       .res 1
object_article_first:       .res 1
object_article_second:      .res 1
object_article_third:       .res 1
object_current_character:   .res 1
saved_text_cursor_lo:       .res 1
saved_text_cursor_hi:       .res 1
saved_token_cursor_lo:      .res 1
saved_token_cursor_hi:      .res 1
saved_token_index:          .res 1
saved_wanted_token:         .res 1
saved_token_character:      .res 1
text_cursor_lo:             .res 1
text_cursor_hi:             .res 1
token_cursor_lo:            .res 1
token_cursor_hi:            .res 1
token_index:                .res 1
wanted_token:               .res 1
token_character:            .res 1
paging_context_end:
.assert paging_context_end-paging_context < 128, error, "paging frame must remain bounded"
.assert token_character-text_cursor_lo = 6, error, "text cursor save layout changed"
.assert saved_token_character-saved_text_cursor_lo = 6, error, "text restore layout changed"
paging_active:              .res 1
paging_remaining:           .res 1
confirmation_letter:       .res 1
current_opcode:            .res 1
raw_opcode:                .res 1
current_indirect:          .res 1
parameter_count:           .res 1
parameter_one:             .res 1
parameter_two:             .res 1
.if DAAD_V3_TEXT_ONLY
indir_patch_value:         .res 1
.endif
condition_value:           .res 1
condition_compare:         .res 1
condition_object_position: .res 1
location_index:            .res 1
skip_delta_lo:             .res 1
skip_delta_hi:             .res 1
connection_cursor_lo:      .res 1
connection_cursor_hi:      .res 1
connection_scan_count:     .res 1
connection_direction:     .res 1
connection_destination:   .res 1
connection_origin:        .res 1
placed_object_position:    .res 1
null_object_position:      .res 1
process_start_lo:          .res 1
process_start_hi:          .res 1
process_end_lo:            .res 1
process_end_hi:            .res 1
entry_cursor_lo:           .res 1
entry_cursor_hi:           .res 1
entry_next_lo:             .res 1
entry_next_hi:             .res 1
entry_remaining_lo:        .res 1
entry_remaining_hi:        .res 1
entry_verb:                .res 1
entry_noun:                .res 1
condact_cursor_lo:         .res 1
condact_cursor_hi:         .res 1
text_character:            .res 1
table_index_lo:            .res 1
table_index_hi:            .res 1
map_extent_index:          .res 1
extent_start_lo:           .res 1
extent_start_hi:           .res 1
extent_bank:               .res 1
extent_bank_offset_lo:     .res 1
extent_bank_offset_hi:     .res 1
extent_length_lo:          .res 1
extent_length_hi:          .res 1
extent_delta_lo:           .res 1
extent_delta_hi:           .res 1
side_address_lo:           .res 1
side_address_hi:           .res 1
print_text_index:          .res 1
.if DAAD_V3_RASTER
raster_entries_validated_lo:.res 1
raster_entries_validated_hi:.res 1
raster_compare_left_lo:    .res 1
raster_compare_left_hi:    .res 1
raster_compare_cursor_lo:  .res 1
raster_compare_cursor_hi:  .res 1
raster_previous_mode:      .res 1
raster_previous_palette_lo:.res 1
raster_previous_palette_hi:.res 1
raster_previous_palette_end_lo:.res 1
raster_previous_palette_end_hi:.res 1
raster_previous_rows_lo:   .res 1
raster_previous_rows_hi:   .res 1
raster_previous_length_lo: .res 1
raster_previous_length_hi: .res 1
raster_previous_rows_end_lo:.res 1
raster_previous_rows_end_hi:.res 1
raster_range_a_start_lo:   .res 1
raster_range_a_start_hi:   .res 1
raster_range_a_end_lo:     .res 1
raster_range_a_end_hi:     .res 1
raster_range_b_start_lo:   .res 1
raster_range_b_start_hi:   .res 1
raster_range_b_end_lo:     .res 1
raster_range_b_end_hi:     .res 1
.endif
.if DAAD_V3_TEXT_ONLY = 0 .or DAAD_V3_RASTER
graphics_size_lo:          .res 1
graphics_size_hi:          .res 1
.endif
graphics_total_lo:         .res 1
graphics_total_hi:         .res 1
.if DAAD_V3_TEXT_ONLY = 0 .or DAAD_V3_RASTER
.if DAAD_V3_RASTER
graphics_offset_lo:        .res 1
graphics_offset_hi:        .res 1
.endif
graphics_byte_result:      .res 1
graphics_read_active:      .res 1
.if DAAD_V3_RASTER
graphics_stream_end_lo:    .res 1
graphics_stream_end_hi:    .res 1
.endif
graphics_stream_bound_enabled:.res 1
buffered_picture_valid:    .res 1
.endif
.if DAAD_V3_TEXT_ONLY = 0
graphics_entry_count_lo:   .res 1
graphics_entry_count_hi:   .res 1
graphics_directory_lo:     .res 1
graphics_directory_hi:     .res 1
graphics_target_length_lo: .res 1
graphics_target_length_hi: .res 1
graphics_target_font_id:   .res 1
graphics_stream_bound_saved:.res 1
graphics_header_font_id:   .res 1
buffered_picture_kind:     .res 1
.endif
graphics_palette:          .res 4
.if DAAD_V3_TEXT_ONLY = 0
graphics_ink:              .res 1
graphics_paper:            .res 1
.endif
.if DAAD_V3_TEXT_ONLY = 0
graphics_line:             .res 1
graphics_column:           .res 1
graphics_height:           .res 1
graphics_width:            .res 1
graphics_stream_lo:        .res 1
graphics_stream_hi:        .res 1
graphics_stream_length_lo: .res 1
graphics_stream_length_hi: .res 1
.assert graphics_stream_length_hi-graphics_palette = 13, error, "BDG directory layout changed"
.endif
.segment "RUNTIME_ARGS"
.if DAAD_V3_RASTER
raster_picture_count_lo:   .res 1
raster_picture_count_hi:   .res 1
raster_entries_left_lo:    .res 1
raster_entries_left_hi:    .res 1
raster_directory_end_lo:   .res 1
raster_directory_end_hi:   .res 1
raster_previous_id:        .res 1
raster_entry_mode:         .res 1
raster_dimension_lo:       .res 1
raster_dimension_hi:       .res 1
raster_error:              .res 1
raster_target_id:          .res 1
raster_picture_width_lo:   .res 1
raster_picture_width_hi:   .res 1
raster_picture_height_lo:  .res 1
raster_picture_height_hi:  .res 1
raster_palette_offset_lo:  .res 1
raster_palette_offset_hi:  .res 1
raster_palette_length:     .res 1
raster_palette_end_lo:     .res 1
raster_palette_end_hi:     .res 1
raster_reserved_offset_lo: .res 1
raster_reserved_offset_hi: .res 1
raster_next_entry_lo:      .res 1
raster_next_entry_hi:      .res 1
raster_rows_offset_lo:     .res 1
raster_rows_offset_hi:     .res 1
raster_rows_length_lo:     .res 1
raster_rows_length_hi:     .res 1
raster_data_end_lo:        .res 1
raster_data_end_hi:        .res 1
raster_encoded_end_lo:     .res 1
raster_encoded_end_hi:     .res 1
raster_encoded_length_lo:  .res 1
raster_encoded_length_hi:  .res 1
raster_output_index:       .res 1
raster_run_length:         .res 1
raster_run_value:          .res 1
raster_token:              .res 1
raster_row_bytes:          .res 1
raster_full_row_bytes:     .res 1
raster_clip_bytes:         .res 1
raster_clip_rows_lo:       .res 1
raster_clip_rows_hi:       .res 1
raster_rows_left_lo:       .res 1
raster_rows_left_hi:       .res 1
raster_row_index_lo:       .res 1
raster_row_index_hi:       .res 1
raster_pixel_x_lo:         .res 1
raster_pixel_x_hi:         .res 1
raster_pixel_y:            .res 1
raster_plot_x_lo:          .res 1
raster_plot_x_hi:          .res 1
raster_plot_y_lo:          .res 1
raster_plot_y_hi:          .res 1
raster_colour:             .res 1
raster_current_byte:       .res 1
raster_pixel_subindex:     .res 1
raster_emit_index:         .res 1
raster_row_buffer:         .res 80
.segment "IOBUF"
raster_format_version:     .res 1
raster_codec:              .res 1
raster_lz_write:           .res 1
raster_lz_flags:           .res 1
raster_lz_bits:            .res 1
raster_lz_match_lo:        .res 1
raster_lz_match_hi:        .res 1
raster_lz_full:            .res 1
raster_lz_left_lo:         .res 1
raster_lz_left_hi:         .res 1
raster_lz_distance:        .res 1
raster_lz_history:         .res 256
.endif
.segment "PARSER"
text_ink:                  .res 1
text_paper:                .res 1
.if DAAD_V3_TEXT_ONLY = 0
graphics_x:                .res 1
graphics_x_hi:             .res 1
graphics_y:                .res 1
graphics_delta_x:          .res 1
graphics_delta_x_hi:       .res 1
graphics_delta_y:          .res 1
graphics_delta_y_hi:       .res 1
graphics_line_start_x:     .res 1
graphics_line_start_x_hi:  .res 1
graphics_line_start_y:     .res 1
graphics_bound_lo:         .res 1
graphics_bound_hi:         .res 1
graphics_bound_exclusive:  .res 1
graphics_clip_left_lo:     .res 1
graphics_clip_left_hi:     .res 1
graphics_clip_right_lo:    .res 1
graphics_clip_right_hi:    .res 1
graphics_clip_bottom_lo:   .res 1
graphics_clip_bottom_hi:   .res 1
graphics_clip_top_lo:      .res 1
graphics_clip_top_hi:      .res 1
.endif
parser_state_end:
PARSER_STATE_BYTES = parser_state_end - parser_state_start

.segment "IOBUF"
ddb_read_cache:
    .res READ_CACHE_SIZE
osword_control:
    .res 10
    .res 214
save_control:
    .res 18
save_filename:            .res 8
save_brkv:                .res 2
save_stack:               .res 1
save_action:              .res 1
save_status:              .res 1
save_device:              .res 1
save_tape_handle:         .res 1
save_device_letters:      .res 2
save_expected_metadata:   .res 12
; The previously reserved OSWORD scratch area is large enough for MOS's
; full line editor; do not alias the command line or queued quoted speech.
save_name_input = osword_control + 10
.if DAAD_V3_TEXT_ONLY = 0
graphics_live_frame:
graphics_offset_lo:        .res 1
graphics_offset_hi:        .res 1
graphics_scale_code:       .res 1
graphics_mirror_flags:     .res 1
graphics_stream_end_lo:    .res 1
graphics_stream_end_hi:    .res 1
graphics_font_id:          .res 1
graphics_font_offset_lo:   .res 1
graphics_font_offset_hi:   .res 1
.assert * - graphics_live_frame = 9, error, "vector call frame layout"
graphics_font_count:       .res 1
graphics_font_directory_lo:.res 1
graphics_font_directory_hi:.res 1
graphics_glyph:            .res 1
graphics_glyph_offset_hi:  .res 1
graphics_font_row:         .res 1
graphics_resume_offset_lo: .res 1
graphics_resume_offset_hi: .res 1
graphics_text_x:           .res 1
graphics_text_x_hi:        .res 1
graphics_text_y:           .res 1
graphics_text_row:         .res 1
graphics_text_column:      .res 1
graphics_block_end_x:      .res 1
graphics_block_end_x_hi:   .res 1
graphics_block_end_y:      .res 1
graphics_block_left_lo:    .res 1
graphics_block_left_hi:    .res 1
graphics_block_right_lo:   .res 1
graphics_block_right_hi:   .res 1
graphics_block_bottom:     .res 1
graphics_block_top:        .res 1
graphics_call_depth:       .res 1
graphics_child_scale:      .res 1
graphics_child_mirror:     .res 1
graphics_target_id:        .res 1
graphics_target_stream_lo: .res 1
graphics_target_stream_hi: .res 1
graphics_scale_input:      .res 1
graphics_scale_sign:       .res 1
graphics_scale_product_lo: .res 1
graphics_scale_product_hi: .res 1
graphics_scale_repeats:    .res 1
graphics_call_frames:      .res 90 ; Ten complete nine-byte return frames.
graphics_command_count_lo: .res 1
graphics_command_count_hi: .res 1
graphics_opcode:          .res 1
graphics_command_x_hi:    .res 1
graphics_fill_target:      .res 1
graphics_fill_colour:      .res 1
graphics_fill_scan_left:   .res 2
graphics_fill_scan_right:  .res 2
graphics_fill_skip:        .res 2
graphics_fill_parent_y:    .res 1
graphics_fill_base_y:      .res 1
graphics_glyph_rows:      .res 8
graphics_fill_spans: .res GRAPHICS_FILL_CAPACITY * 5
; SAVE/LOAD run between graphics commands, when the span buffer is idle.
save_staging = graphics_fill_spans
.assert GRAPHICS_FILL_CAPACITY * 5 >= 511, error, "save staging must hold all flags/objects"
.else
; RAMSAVE uses the same 511-byte flag/object snapshot without fill workspaces.
save_staging:
    .res 512
.endif

.segment "PROCESS_STACK"
process_stack:
    .res PROCESS_STACK_BYTES

.segment "PROCESS_CONTINUATIONS"
process_entry_next:
    .res PROCESS_CONTINUATION_BYTES

.segment "RUNTIME_ARGS"
map_source_lo:
    .res 1
map_source_hi:
    .res 1
.if DAAD_BPLUS128
bplus_saved_a:             .res 1
bplus_saved_x:             .res 1
bplus_saved_y:             .res 1
bplus_saved_bank:          .res 1
.endif
.if DAAD_V3_TEXT_ONLY
asset_map_flags:
    .res 1
.endif
.if DAAD_V3_TEXT_ONLY = 0 .or DAAD_V3_RASTER
graphics_map_present:
    .res 1
.endif
entry_stack_pointer:
    .res 1
entry_processor_status:
    .res 1
timeout_option_temp:
    .res 1
extension_bank:
    .res 1

; Kept outside the two-page parser clearing loop; explicitly reset on startup.
window_state:
window_top:                .res 8
window_left:               .res 8
window_height:             .res 8
window_width:              .res 8
window_cursor_x:           .res 8
window_cursor_y:           .res 8
window_ink:                .res 8
window_paper:              .res 8
window_saved_x:            .res 8
window_saved_y:            .res 8
window_character_set:      .res 8
window_mode:               .res 8
window_lines:              .res 8
text_window_index:         .res 1
text_font_active:          .res 1
text_glyph_value:          .res 1

.segment "RAM_SNAPSHOT"
ram_snapshot_valid:
    .res 1
ram_saved_flags:
    .res 256
ram_saved_objects:
    .res 255
