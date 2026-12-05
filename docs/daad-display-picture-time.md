# DISPLAY, PICTURE and TIME: V2 behavior on the BBC

Both language profiles use the same CondActs. The control flow below was
checked by executing the supplied English and Spanish Spectrum V2 binaries.
BBC graphics remain BDG v2 in four-colour shadow MODE 1; Spectrum drawstrings,
attribute cells, border colours and ROM screen routines are not imported.

## PICTURE

- A location picture makes the condition succeed: execute the next CondAct.
- An absent ID makes it fail: skip the rest of the current entry. The previous
  buffered selection survives.
- A subroutine ID is buffered but makes the condition fail. A DISPLAY in a
  subsequent entry can still draw that subroutine.
- PICTURE does not change ISDONE, draw anything, change the hardware palette
  or install a text window. The first operand supports normal flag indirection.

The original's five-byte picture records and its patched record-table address
are supplied to the CPU comparison harness. Its actual PICTURE handler, record
classification, DISPLAY branches, window setup and graphics-control checks
execute as Z80 instructions. Only drawing, bitmap clearing, unavailable ROM
services and the keyboard interrupt wait are replaced.

BDG uses explicit kinds and a shared ID namespace rather than the Spectrum's
location-marker bit and dense table. Its valid ID range remains 0–255.

## DISPLAY

For a buffered **location**:

1. Install that entry's window in the current stream and home its cursor.
2. Clear that rectangle to the picture's initial paper, including DISPLAY 0.
   Pixels outside the rectangle are untouched.
3. DISPLAY 0 renders the stream from vector cursor (0,0), using the picture's
   initial ink/paper and font. Any nonzero operand clears without rendering.
4. Ordinary text ink/paper and the selected stream number survive. The new
   geometry and homed cursor remain active, so later text uses that window.

For a buffered **subroutine**, every DISPLAY operand renders it. There is no
location clear, palette installation, cursor reset or post-location key wait.
It uses the current text stream's window and pens and the previous drawing
endpoint. Vector CALL_SUBROUTINE commands retain their existing BDG transform,
font and bounded nesting rules.

DISPLAY before any successful buffer selection is a safe no-op.

### Flag 29

| Bit | BBC behavior |
|---:|---|
| 7 | Graphics available: set at fresh initialization/full EXIT restart. Like other flags, games can overwrite it. |
| 6 | Defer installing a location's palette until rendering finishes. This is the BBC palette adaptation; Spectrum has no equivalent hardware palette. |
| 5 | Pictures off: DISPLAY does not clear, draw, change windows/palette or wait. PICTURE still performs its condition. |
| 4 | Wait for a key after a location DISPLAY, including a nonzero clear-only DISPLAY. Does not print SM16 and is not subject to TIME. |
| 3 | Border control: ignored, because BBC MODE 1 has no programmable border colour. |
| 2–0 | No new meaning; preserved. No mouse support is claimed. |

The palette maps four global logical pens to BBC colours. It recolours existing
pixels and never changes ordinary text's logical pens. With bit 6 clear, it is
installed before drawing; with bit 6 set, the old palette remains during drawing
and the new one is installed at completion. DISPLAY never reselects the MOS
screen mode.

## TIME

TIME writes duration to Flag 48 and replaces only Flag 49 bits 0–2. Other
Flag 49 bits survive, including INPUT controls and input-result/recall bits.
Zero duration disables timeouts regardless of options.

| Option bit | Meaning |
|---:|---|
| 0 | Limit PARSE input timing to waiting for its first accepted character. If clear, accepted characters/edits restart the inactivity timer. |
| 1 | Enable a key-or-timeout wait at the SM32 More prompt. |
| 2 | Enable a key-or-timeout wait at ANYKEY. |

More prints/clips SM32, waits for a key or the configured duration, erases the
prompt and resumes the interrupted output. Each page starts a new timer.
Neither More nor ANYKEY changes Flag 49 result bits on a key or expiry.
Timed PARSE continues to report its own timeout/recall bits.

MOS centisecond timing covers the full 0–255-second range and elapsed-clock
wraparound. These are inactivity waits, not an asynchronous game clock.

## Verification and limits

`tests/test_master128_display_time.py` checks both original language binaries'
selection, clear/draw/wait branches, installed window geometry, More options,
key/expiry behavior and preserved flags. Native tests check both BBC profiles,
indirection, failed-entry continuation, ISDONE, buffered subroutines, previous
selection retention, pixels, logical paper/pens, palettes and timed paging.
Existing editor, ANYKEY, window and pixel-rendering regressions also apply.

No physical Master confirmation is claimed for these changes. The native
four-colour pixels and palette timing are BBC-specific checks, not a claim of
pixel equivalence to the Spectrum. Exhaustive filled-artwork regression remains
opt-in; ordinary checks retain the existing reduced filled-graphics sample.

No BDG encoding change is required. Existing game/viewer DDBs which assumed that
DISPLAY preserved an unrelated text window should explicitly select their text
stream after DISPLAY.
