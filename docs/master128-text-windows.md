# Master 128 text windows

WINDOW, WINAT, WINSIZE, CENTRE, SAVEAT, BACKAT and PRINTAT work in both
language builds and with native V1–V3 databases. They currently use MOS
eight-pixel text cells: **40 columns by 32 rows in shadow MODE 1**. This does
not introduce the planned six-pixel font renderer or change BDG coordinates.

## Rules

- Window 0 starts full-screen. All seven other windows also start full-screen,
  at the top-left with INK 1, PAPER 0 and an initial top-left checkpoint.
- WINDOW selects a slot, retains the previous cursor and pens, restores the new
  window, and reports its index in Flag 63. Writing Flag 63 alone does nothing
  to the actual selection. Native indices outside 0–7 wrap modulo eight;
  the original Spectrum binary's unsafe out-of-range memory reads are not copied.
- WINAT uses line, column. Each invalid origin coordinate becomes zero.
  WINSIZE uses height, width. Both clip to the physical screen without byte
  overflow; zero dimensions become one cell, since MOS cannot represent empty
  windows safely. Moving a previously clipped window does not enlarge it.
- Geometry changes home the cursor. CENTRE preserves the window's top line,
  using `20 - floor(width/2)` for its left column, matching the original's
  midpoint convention. It does not centre a sentence.
- PRINTAT uses relative line, column. If either is outside the selected
  rectangle, both coordinates become zero. Only the first argument of these
  two-argument CondActs may be flag-indirected.
- SAVEAT is an explicit **per-window absolute-cell checkpoint**, not the
  automatically retained live cursor. BACKAT does not consume it. After moving
  or shrinking a window it restores that same screen cell if still inside the
  new rectangle, otherwise top-left. Before SAVEAT, BACKAT also safely homes.
- Messages, decimal printing, object text, prompts and ordinary input use the
  selected MOS window. Wrapping, scrolling and CLS stay inside its rectangle.
- INK and PAPER are logical pens modulo four, retained separately for each
  window. Pictures still change the one shared physical palette globally.
  A location DISPLAY installs its picture rectangle in the current stream
  and homes/clears it, preserving the text pens. A buffered subroutine instead
  uses the live stream's window without homing or clearing. See
  [V2 graphics behavior](daad-display-picture-time.md).

## Evidence and limits

The CPU tests execute the actual assembled 6502 images. The bounded MOS test
screen rejects invalid VDU 28/31 coordinates and models local wrapping, scrolling,
clear, input editing and cursor reads. Original English Spectrum V2 comparisons
execute its selection, geometry, SAVEAT, BACKAT and PRINTAT code, with only
screen/keyboard services and the missing ROM bitmap-row-address service modeled.
The comparison also checks a marker after the operations, so an accidental
return before later CondActs cannot look like success.

The original uses 42 six-pixel text columns and 24 rows; native dimensions are
intentionally different. Native Flag 63 reporting follows the manual contract;
this particular original V2 binary changes its private selection without
updating that report byte. Its unsafe zero/oversized geometry is not reproduced.
Neither character translation/control-code completeness nor proportional text
is claimed by this change.

## Physical Master checklist

CPU verification is not hardware confirmation. Generate the small window probe:

```sh
uv run --extra test python -c 'from pathlib import Path; from tests.test_master128_windows import hardware_fixture; Path("generated-artifacts/WINDOW.DDB").write_bytes(hardware_fixture())'
```

Copy `WINDOW.DDB` to the disk as `WINDODB` and the minimal
`generated-artifacts/master128-test.BDG` bundle as `WINDOGR`. Use the normal
asset-loader procedure with the rebuilt English or Spanish DAADRUN and enter
`WINDO`. While waiting at its command prompt:

1. Confirm the top-left `MARK.` guard is unchanged.
2. Confirm two small panels start at line 4, columns 4 and 24, each 12 cells wide
   and four lines high. Their MARK. text should use logical yellow and blue.
3. Confirm the left panel's saved cursor was restored: its second MARK. starts
   immediately after its first one. The right panel has only one MARK.
4. Confirm the input prompt and flashing cursor remain inside the left panel.
   Type a line longer than 12 characters and delete several characters; text
   should wrap/scroll only inside that panel, leaving the right panel and guard.
5. Press Return to finish. BASIC may then print in the full-screen window.

Record the build profile and any difference in wrap, scrolling, colours or
cursor placement. Do not mark the hardware check passed from CPU tests alone.

## Physical Master observations

**English profile — operator-reported pass for wrapping, scrolling and
deletion.** The supplied photo shows the top-left `MARK.` guard and the blue
right-panel marker still visible while typed text is yellow in the left panel.
The operator reports that text stayed within the yellow panel, wrapped and
scrolled upward after its four lines, and deletion stayed within that panel.

An initial-screen photo from the same English run shows `MARK.MARK.` adjacent
in yellow, one blue `MARK.` in the right panel, and the input prompt/cursor
inside the left panel. This confirms the visible SAVEAT/BACKAT restoration and
independent panel colours. The exact interpreter binary hash, Master model and
MOS version were not recorded.

**Spanish profile — operator-reported same result.** The operator reports the
same initial markers, prompt/cursor placement, local wrapping, four-line
scrolling and deletion behavior as the English run. No difference was reported.
