# BBC DAAD Vector Graphics — BDG v2.0

**Status:** Current binary contract for the graphics designer, reference tools,
BBC Master 128 builds, and the BBC B+ 128 V2+ build. Supersedes v1.0.

## 1. Changes and design requirements

The BBC MODE 1 screen is a 320×256 bitmap with four logical colours. There are
**no per-8×8 colour attributes**: all four colours can appear in any cell.
Neither rectangles nor vector glyphs must snap to character boundaries.

Version 2 uses **native pixel coordinates**, not v1's compressed 256-column
grid. Every screen pixel is addressable. `TEXT` has an arbitrary pixel anchor;
`BLOCK_TO` has arbitrary pixel boundaries. Ordinary game text still uses
8×8 cells and 40 columns; that does not restrict vector drawing.

To preserve memory, unused opcode bits carry the ninth coordinate bits and
drawing flags. No command is larger than in v1:

| Command | V2 bytes, including opcode | V1 bytes |
|---|---:|---:|
| `END` | 1 | 1 |
| `MOVE_ABS` | 3 | 3 |
| `PLOT_ABS` | 3 | 4 |
| `MOVE_REL` | 3 | 3 |
| `LINE_REL` | 3 | 4 |
| `FILL_REL` | 3 | 4 |
| `SHADE_REL` | 4 | 5 |
| `BLOCK_TO` | 3 | 3 |
| `SET_INK`, `SET_PAPER` | 2 | 2 |
| `TEXT` | 4 | 4 |
| `CALL_SUBROUTINE` | 4 | 4 |

There is **no v1 compatibility reader**. Do not change only an old file's
version byte: its coordinate meanings, signed offsets and command boundaries
have changed. Regenerate graphics from source and use a v2 interpreter.

## 2. Display, coordinates and resources

- Target: BBC Master 128 shadow MODE 129 or BBC B+ 128 ordinary MODE 1
  (identical geometry and palette).
- Physical pixels: 320×256. Origin bottom-left; X increases right, Y up.
- Absolute command coordinates: X `0..319`, Y `0..255`.
- BBC PLOT coordinates: `(4×x,4×y)`, without scaling or rounding.
- Relative fields: signed nine-bit integers, **−256..255 on each axis**.
  For a farther line endpoint, split the line deliberately; do not wrap.
- Every reachable MOVE/LINE cursor position must remain inside the screen.
  FILL/SHADE seeds may be outside it; such seeds do nothing.
- Font: 256 glyphs, each eight one-byte scanlines, MSB left, top-to-bottom.
- File size: at most 65,535 bytes. Resources use file-relative offsets, not
  fixed load addresses.
- Mandatory graphics bundle, even for text-only games: the game font lives
  here. A font plus an END-only subroutine placeholder is sufficient.

The DDB compiler and graphics designer are separate tools. The runtime loads
the interpreter, then DDB, then BDG. The active ordinary-text font occupies
`&7800..&7FFF`; DDB/BDG assets use the loader's banked extent map. Shadow
screen RAM is not resource storage. The loader must check actual available
banks and the **combined** DB+GR 65,535-byte limit.

There is no second framebuffer. FILL/SHADE use a 512-span, 2,560-byte workspace.
Solid fills recycle pending spans; shades retain visited spans independently
of pixel colours. Workspace exhaustion is an explicit `BAD DDB DATA` error,
not a successful partial image. This is an implementation limit, not a
promise that every possible connected region fits.

## 3. Palette and pens

Pixels contain logical values `0..3`. A picture's four palette bytes map these
to BBC physical colours `0..7`: black, red, green, yellow, blue, magenta, cyan,
white. The default map is `[0,7,3,4]` (black, white, yellow, blue), ink 1, paper 0.

The hardware palette is global: changing it recolours previously drawn pixels.
There is no per-cell palette or colour-clash emulation. `SET_INK`/`SET_PAPER`
select logical pens and do not alter palette entries. Vector pen state and
ordinary text pen state are independent.

DAAD INK/PAPER CondAct operands wrap modulo four. This does **not** relax the
BDG file's strict `0..3` pen validation.

## 4. File layout

All multi-byte fields are little-endian. Reserved bytes/flags are zero.
Canonical order, without padding or gaps:

1. 24-byte header.
2. `entry_count × 20` directory bytes, sorted by entry ID.
3. `font_count × 12` font-descriptor bytes, sorted by font ID.
4. Each font's 2,048-byte bitmap, in font-ID order.
5. Each entry's command stream, in entry-ID order.

### Header — 24 bytes

| Offset | Bytes | Field | Required value |
|---:|---:|---|---|
| 0 | 4 | Magic | ASCII `BBCG` |
| 4 | 1 | Major version | **2** |
| 5 | 1 | Minor version | 0 |
| 6 | 1 | Display profile | 1, MODE 1 |
| 7 | 1 | Flags | 0 |
| 8 | 2 | Entry count | 1..256 |
| 10 | 2 | Entry-directory offset | 24 |
| 12 | 2 | Native BBC PLOT width | 1280 |
| 14 | 2 | Native BBC PLOT height | 1024 |
| 16 | 1 | Font count | 1..255 |
| 17 | 1 | Text/window columns | 40 |
| 18 | 1 | Text/window rows | 32 |
| 19 | 1 | PLOT units per physical pixel | 4 |
| 20 | 2 | Font-directory offset | `24 + 20×entry_count` |
| 22 | 1 | Default ordinary-text font ID | Must exist |
| 23 | 1 | Reserved | 0 |

The 1280×1024 header fields describe MOS PLOT units, **not** command coordinate
limits. Commands address 320×256 physical pixels.

### Entry — 20 bytes

Picture and subroutine IDs share one unique `0..255` namespace.

| Offset | Bytes | Field |
|---:|---:|---|
| 0 | 1 | Entry ID |
| 1 | 1 | Kind: 0 picture, 1 subroutine |
| 2 | 1 | Flags: 0 |
| 3 | 1 | Font ID for vector TEXT/SHADE; `FF` selects header font |
| 4 | 4 | Logical pen 0..3 → BBC physical colour map, each 0..7 |
| 8 | 1 | Initial ink, 0..3 |
| 9 | 1 | Initial paper, 0..3 |
| 10 | 1 | Window line, top-origin cell row |
| 11 | 1 | Window column, left-origin cell column |
| 12 | 1 | Window height in cell rows |
| 13 | 1 | Window width in cell columns |
| 14 | 2 | Command-stream file offset |
| 16 | 2 | Command-stream byte length, including final END |
| 18 | 2 | Reserved: 0 |

Pictures default to `(line=0,column=0,height=32,width=40)`. Their windows must be
nonempty and fit the screen. Subroutines have zero palette, pens and window
fields. The **window metadata** remains cell-based to match DAAD windows;
individual drawing operations inside it are pixel-based.

Window clipping bounds are half-open:
`x=[8×column,8×(column+width))`,
`y=[256−8×(line+height),256−8×line)`.

### Font descriptor — 12 bytes

| Offset | Bytes | Field | Value |
|---:|---:|---|---|
| 0 | 1 | Font ID | 0..254 |
| 1 | 1 | Source cell width | 6 or 8 |
| 2 | 1 | Height | 8 |
| 3 | 1 | Flags | 0, MSB left |
| 4 | 1 | Bits per pixel | 1 |
| 5 | 1 | Bytes per scanline | 1 |
| 6 | 2 | Glyph count | 256 |
| 8 | 2 | Bitmap file offset | In canonical bitmap section |
| 10 | 2 | Bitmap length | 2048 |

Glyph `g` selects bitmap bytes `[8×g,8×g+8)`. All eight bits of every row are
rendered, including source fonts declared width 6. Ordinary text uses 8-pixel
advance and 40 columns. Vector TEXT does not use the text cursor or grid.
TEXT and SHADE select the current entry's font, not necessarily the ordinary
text font. Subroutine return restores the caller's font.

## 5. Packed command encoding

The **low nibble** of the opcode selects the command. The high nibble carries
only the explicitly allowed bits below. All other opcode bits are reserved.

| Base | Command | Following bytes | Opcode high bits | Total bytes |
|---:|---|---|---|---:|
| `0` | END | — | None | 1 |
| `1` | MOVE_ABS | `x_low,y` | bit 7 = X bit 8 | 3 |
| `2` | PLOT_ABS | `x_low,y` | bit 7 = X bit 8; bits 4/5 = flags | 3 |
| `3` | MOVE_REL | `dx_low,dy_low` | bits 7/6 = DX/DY bit 8 | 3 |
| `4` | LINE_REL | `dx_low,dy_low` | bits 7/6 = DX/DY bit 8; bits 4/5 = flags | 3 |
| `5` | FILL_REL | `dx_low,dy_low` | bits 7/6 = DX/DY bit 8; bits 4/5 = flags | 3 |
| `6` | SHADE_REL | `dx_low,dy_low,glyph` | bits 7/6 = DX/DY bit 8; bits 4/5 = flags | 4 |
| `7` | BLOCK_TO | `x_low,y` | bit 7 = X bit 8 | 3 |
| `8` | SET_INK | `pen` | None | 2 |
| `9` | SET_PAPER | `pen` | None | 2 |
| `A` | TEXT | `glyph,x_low,y` | bit 7 = X bit 8 | 4 |
| `B` | CALL_SUBROUTINE | `entry_id,scale,mirrors` | None | 4 |

Absolute X: `x=x_low+256×((opcode>>7)&1)`; reject values above 319.

Relative deltas are nine-bit two's-complement values. Decode directly:
`dx=dx_low−(256 if opcode&80 else 0)`,
`dy=dy_low−(256 if opcode&40 else 0)` (hex masks).
For example, +200 uses low byte `C8` and a clear sign bit; −200 uses low
byte `38` and a set sign bit. Do not interpret the low byte alone as signed.

Flags: opcode bit 4 is INVERSE; bit 5 is OVER. Decode as
`draw_flags=(opcode>>4)&3`. There is **no separate flags operand**.
For non-relative operations opcode bit 6 is reserved.

### Drawing rules

- **MOVE_ABS/MOVE_REL:** update cursor, no drawing.
- **PLOT_ABS:** plot at the absolute point and update cursor, even if clipped.
- **LINE_REL:** inclusive all-octant integer Bresenham from current point to
  current+delta, then update cursor. Do not move endpoints to the clipping
  edge before rasterizing.
- **BLOCK_TO:** fill the inclusive rectangle between current point and the
  absolute endpoint with current ink. Accept either corner order. Do not
  round either edge to cells or screen bytes. Do not change the cursor.
  It uses three bytes because the first corner is already the drawing cursor.
- **TEXT:** stamp an opaque 8×8 glyph with its **top-left pixel** at `(x,y)`.
  Glyph pixel `(gx,gy)` goes to `(x+gx,y−gy)`. Bit 1 writes ink; bit 0 writes
  paper. Neither anchor needs 8-pixel alignment. Clip each pixel, including
  glyphs partly beyond the right/bottom screen edges; never wrap. All 256
  glyph IDs are valid. Do not change the drawing or ordinary text cursor.
- **FILL_REL/SHADE_REL:** seed at current+delta. Find the four-connected region
  matching the seed's original logical value, clipped to the picture window.
  FILL uses an all-one pattern. SHADE repeats the selected 8×8 glyph, with
  glyph column `pixel_x mod 8` and row `(255−pixel_y) mod 8`. Pattern phase
  stays screen-aligned, but the filled region's boundaries are pixel-based.
  Neither operation changes the cursor. An offscreen seed is a no-op.
- For PLOT/LINE/FILL/SHADE, INVERSE flips the source bit. Without OVER, source
  1 writes ink and source 0 writes paper. With OVER, XOR the destination
  logical pen value with that source bit (0 or 1), toggling its low bit.
  The fill region is determined independently of newly painted colours.
- **CALL_SUBROUTINE:** target must have kind 1. Enter at current cursor and
  return with its final cursor. Ink/paper changes persist; font selection
  is restored to the caller. Maximum ten active calls; no recursion cycles.
  Maximum 65,535 executed non-END commands per DISPLAY.
- Scale 0 means 8/8; 1..7 mean that many eighths. For relative deltas only,
  apply `floor(delta×numerator/8)`, then negate X for mirror bit 0 and Y for
  mirror bit 1. Other mirror bits are reserved. Keep transformed deltas wide
  until adding them to the cursor. Absolute coordinates, glyph shapes,
  rectangles and nested call operands are not scaled by a parent call.
- **END:** exactly one final byte per stream; no trailing bytes.

### Byte examples

```text
MOVE_ABS (319,255)                 81 3F FF
PLOT_ABS (319,10), OVER            A2 3F 0A
MOVE_REL (+200,−200)               43 C8 38
LINE_REL (−256,0), normal          84 00 00
FILL_REL (1,−1), INVERSE           55 01 FF
SHADE_REL (−1,+200), glyph 255,
  INVERSE|OVER                    B6 FF C8 FF
TEXT glyph 255 at (301,97)         8A FF 2D 61
BLOCK_TO endpoint (319,11)         87 3F 0B
CALL_SUBROUTINE id 5, full,
  mirror X                        0B 05 00 01
END                               00
```

An END-only one-picture, one-font file has header/directory/font offsets
0/24/44/56, first stream at 2104 (`0838`), and total size 2105 bytes.

## 6. Runtime integration and source conversion

`PICTURE` buffers an entry without changing the palette or window. Kind 0
succeeds; kind 1 is buffered but fails the condition; an absent ID fails and
retains the previous selection. Failure skips the remaining CondActs in the
entry without changing ISDONE.

For a location, DISPLAY installs/homes the current stream's picture window
and clears it to the entry's paper. `DISPLAY 0` then renders from `(0,0)` using
the picture's ink/paper/font; any nonzero value only clears. Text pens survive,
but the new window remains active. A buffered subroutine renders for every
DISPLAY value without clearing, starting at the previous vector endpoint and
using the current stream's window and text pens.

Flag 29 bit 5 suppresses DISPLAY. Bit 4 waits for a key after a location
display (not timed by TIME). Bit 6 delays installing the location palette
until completion; otherwise it is installed before drawing. Border control
is ignored on the BBC. See [V2 control-flow evidence](daad-display-picture-time.md).
Do not reselect the screen mode on each display, as that would erase text and
pictures. No BDG encoding change is required for these runtime semantics.

### Amstrad CPC importer

- Preserve native source X pixel positions exactly; no 320→256→320 mapping.
  Keep the 320×184 source canvas top-aligned: `bbc_y=cpc_y+72`.
- Decode the original CPC's doubled cursor coordinates before rounding a
  half-pixel endpoint down to a physical pixel. Expand original source calls
  with their source scale/mirror state.
- CPC TEXT saves the graphics cursor, moves to its encoded absolute point,
  calls GRA WR CHAR, then restores the cursor. Its top-left glyph anchor
  maps directly to BBC TEXT. This was checked against the supplied original
  English CPC machine code at `&18F4`.
- CPC BLOCK passes its encoded screen address and extents to the firmware
  rectangle routine (`&1A41`). Preserve that **already rounded** rectangle,
  not the editor's original unrounded corner. Its encoded Mode-1 width is in
  four-physical-pixel screen bytes and its vertical extent is in scanlines.
  The DAAD manual describes the editor rounding its left edge/width to
  multiples of eight; these are source-generation rules, not a restriction
  on BBC v2 rectangles. Do not apply a second round during import.
- Decode a standard CPC screen address as
  `offset=address−C000`, `scanline=offset//2048`,
  `(character_row,byte_column)=divmod(offset%2048,80)`.
  Then left=`byte_column×4`, top row=`character_row×8+scanline`,
  width=`width_bytes×4`, height=`height_byte`.
- The current importer retains a separate selected ordinary-text font and
  the original CPC picture font. Multicolour CPC shade bitplanes that cannot
  be represented by a one-bit BDG glyph fail explicitly; they are not
  silently converted to monochrome. Palette reduction to eight BBC physical
  colours remains approximate.

## 7. Validation and verification

Reject invalid magic/version/profile; reserved bits; invalid IDs, pens or
palettes; invalid font metadata; bad section bounds/order; empty or offscreen
windows; truncated/unterminated streams; X above 319; cursor movement outside
the 320×256 screen; invalid calls, cycles, depth or command budgets.

TEXT anchors inside the screen are valid even when part of the glyph is
clipped. Cell alignment is **not** a validation rule for TEXT or BLOCK.

The dependency-free `tools/bdg.py`, `tools/bdg_render.py`, and
`tools/cpc_to_bdg.py` implement this contract. Tests compare the 6502 renderer
with host pixels in both languages, exercise all 320 columns, unaligned
glyphs/rectangles, clipping, packed signs/flags and subroutine transforms.
Separate tests execute the original CPC TEXT/BLOCK command handlers with
only the firmware calls intercepted.

Earlier T1/T2 hardware confirmations apply to the previous renderer and
format. **V2 still needs physical Master confirmation.** Host images and CPU
tests are not physical screenshots or proof of every CPC edge case.
