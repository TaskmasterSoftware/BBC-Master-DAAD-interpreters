; BBC V2 native extensions.
; &70/71 = flags, &72/73 = object positions, &74/75 = logical DDB cursor.
; These six caller-owned ZP bytes and the MOS ROM selection are restored.
; Routines must RTS, balance the stack, and preserve these pointers unless
; deliberately advancing &74/75. X=0, A=first operand, Y=second operand.
; Code embedded in the DDB executes in its mapped bank: use relative branches
; or assemble absolute internal references for that bank's actual placement.

extension_next:
    inc $74
    bne extension_peek
    inc $75
extension_peek:
    lda $74
    sta read_offset_lo
    lda $75
    sta read_offset_hi
    jmp read_file_byte ; Carry reports EOF; do not unwind a live banked call.

; Like the original interpreter, install the two hooks only on a cold load.
; RESTART/END replay do not re-read a possibly modified DDB header.
initialize_extensions:
    lda ddb_version
    cmp #1
    beq @done
    lda #34
    sta read_offset_lo
    lda #0
    sta read_offset_hi
@copy:
    jsr read_required_byte
    ldx read_offset_lo
    sta extension_vectors - 34, x
    inc read_offset_lo
    cpx #37
    bne @copy
@done:
    rts

condact_external:
    ldx #0
    lda current_opcode
    cmp #18
    bne @vector
    ldx #2
@vector:
    lda extension_vectors, x
    sta word_lo
    lda extension_vectors + 1, x
    sta word_hi
    ora word_lo
    beq @default
    jsr pointer_to_file_offset
    bcs @data_error
    ; V2 hooks see the second operand, not the next CondAct. They leave
    ; the cursor on the last consumed inline byte; the dispatcher advances.
    lda condact_cursor_lo
    bne :+
    dec condact_cursor_hi
:
    dec condact_cursor_lo
    jsr extension_invoke
    inc condact_cursor_lo
    bne :+
    inc condact_cursor_hi
:
    jmp execute_condacts
@default:
    lda current_opcode
    cmp #18
    jne execute_condacts ; An uninstalled EXTERN returns without doing work.
    ; BBC-native SFX flag-block, MOS-function: 7=SOUND, 8=ENVELOPE.
    ; Both blocks must fit wholly within the 256 flags.
    lda parameter_two
    cmp #7
    beq @sound
    cmp #8
    bne @data_error
    lda #13
    bne @bounds
@sound:
    lda #7
@bounds:
    clc
    adc parameter_one
    bcs @data_error
    lda #<flags
    clc
    adc parameter_one
    tax
    lda #>flags
    adc #0
    tay
    lda parameter_two
    jsr OSWORD
    jmp execute_condacts
@data_error:
    jmp data_error

condact_call:
    lda parameter_one
    sta word_lo
    lda parameter_two
    sta word_hi
    jsr extension_invoke
    jmp execute_condacts

extension_invoke:
    lda word_lo
    sta @invoke + 1
    lda word_hi
    sta @invoke + 2
    lda #$FF
    sta extension_bank ; Direct calls outside the logical DDB use live memory.
    jsr pointer_to_file_offset
    bcs @enter
    lda pointer_offset_lo
    sta read_offset_lo
    lda pointer_offset_hi
    sta read_offset_hi
    lda #0
    sta read_cache_valid ; Force an extent lookup even after a cached read.
    jsr read_required_byte
    lda extent_bank
    sta extension_bank
    lda osword_control + 8
    sta @invoke + 1
    lda osword_control + 9
    sta @invoke + 2
@enter:
    ldx #5
@save_zp:
    lda $70, x
    pha
    dex
    bpl @save_zp
    lda $F4
    pha
    ldx #3
@bases:
    lda extension_bases, x
    sta $70, x
    dex
    bpl @bases
    lda condact_cursor_lo
    sta $74
    lda condact_cursor_hi
    sta $75
    ldx #0
    ldy parameter_two
.if DAAD_BPLUS128
    lda extension_bank
    bmi @invoke_direct
    lda @invoke + 1
    sta bplus_extension_target + 1
    lda @invoke + 2
    sta bplus_extension_target + 2
    ldx #0
    ldy parameter_two
    lda parameter_one
    jsr bplus_call_extension
    jmp @invoke_done
@invoke_direct:
    ldx #0
    ldy parameter_two
    lda parameter_one
@invoke:
    jsr $FFFF
.else
    lda extension_bank
    bmi :+
    jsr extension_select_bank
:
    lda parameter_one
@invoke:
    jsr $FFFF
.endif
@invoke_done:
    cld
.if DAAD_BPLUS128
    lda BPLUS_RESIDENT_BANK
    sta BPLUS_ACTIVE_BANK
    sta $F4
    sta $FE30
    pla ; Discard the saved ROM selection; B+ runtime code stays paged in.
.else
    pla
    jsr extension_select_bank
.endif
    lda $74
    sta condact_cursor_lo
    lda $75
    sta condact_cursor_hi
    ldx #0
@restore_zp:
    pla
    sta $70, x
    inx
    cpx #6
    bne @restore_zp
    lda #0
    sta read_cache_valid ; The routine may have changed database bytes.
    jmp refresh_cached_sentence

.if DAAD_BPLUS128 = 0
extension_select_bank:
    php
    sei
    sta $F4
    sta $FE30
    plp
    rts
.endif

extension_bases:
    .word flags, objects
