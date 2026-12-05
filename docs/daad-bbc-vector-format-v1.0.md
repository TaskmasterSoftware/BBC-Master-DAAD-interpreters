# DAAD BBC Micro Vector Graphics Format

**Status:** Superseded historical specification. The current interpreter and
tools require [BDG v2.0](daad-bbc-vector-format-v2.0.md). Do not use this v1
document for new graphics exports.

**Target:** BBC Master 128, first implementation
**Purpose:** Define a portable picture bundle for a BBC DAAD interpreter and a matching vector-picture designer.

### Master 128 verification status

The v1.0 reader/writer, preview renderer, and BBC machine-code renderer support
the complete command set below. Native CPU tests cover all commands, fill/shade,
palette, clipping, fonts and subroutine execution. The user has confirmed the
corrected T1/T2 outline and filled sample bundles on their Master 128; the
filled pictures were reported to look like the Amstrad originals. This is
operator-reported hardware evidence for those samples, not a formal physical
hardware test of every opcode and edge case.

## 1. Design direction

Keep the graphics pipeline separate from the DAAD database compiler:

1. DRC compiles adventure logic and text into a DDB.
2. A BBC graphics designer writes BBC picture bundles.
3. The BBC interpreter loads the DDB and picture bundle, then renders pictures.

The BBC format should use BBC-friendly screen geometry and palette metadata. It should reuse Spectrum/MSX command *semantics* where that is useful, but it should not require the BBC runtime to consume the Spectrum `.SDG` or MSX `.MDG` wrappers or their machine-specific runtime tails.

File extension: `.BDG` (BBC DAAD Graphics). The extension is conventional; the `BBCG` magic is authoritative.

## 2. Hardware profiles

V1 targets the BBC Master 128 as its minimum machine. MODE 1 is the file's logical display profile; the runtime should use Master MODE 129 (shadow MODE 1) so the screen is held in shadow memory. MODE 129 has the same 320 × 256 geometry and four-colour display as MODE 1. A standard 32 KiB Model B is not a v1 runtime target; it may be considered later as a separately measured, size-limited profile.

The BBC native graphics coordinate system is 1280 × 1024 PLOT units, independent of screen mode:

- The origin is at the bottom-left; `x` increases right and `y` increases up.
- MODE 4 and MODE 1 both display 320 × 256 pixels, so four native PLOT units map to one screen pixel in each direction.
- To keep command streams compact, `.BDG` v1 stores drawing points on a normalized 256 × 256 logical grid. `x=0..255` maps across all 320 screen columns; `y=0..255` maps directly to all 256 rows. The renderer converts these logical coordinates to pixels and then, when needed, to BBC PLOT units. This storage mapping is target-specific and does not impose Spectrum/MSX coordinate origins.
- DAAD picture windows are per-picture metadata, not one fixed bundle-wide crop. The window controls clearing and, on pixel-type interpreters such as the proposed BBC target, the region in which the picture is clipped.
- New BBC pictures default to the full 40 × 32 screen. Individual picture windows can reserve rows when a game layout needs a separate text area; Spectrum's two-row reserve is not imposed on the BBC default.
- Ordinary BBC game text uses the game's 8×8 font and the native 40×32 text grid. Vector `TEXT` commands and shade patterns also use full 8×8 cells and raw glyph rows.

MODE 1 is the only required profile for the first implementation. MODE 4 may be considered later as a reduced-colour profile:

| Profile ID | BBC mode | Resolution | Logical colours | Screen memory | Intended use |
| --- | --- | --- | ---: | ---: | --- |
| `1` | MODE 1 | 320 × 256 | 4 | 20 KiB | Version 1 baseline |
| `4` | MODE 4 | 320 × 256 | 2 | 10 KiB | Possible later profile |

Both profiles provide a 40 × 32 grid of 8×8 cells. V1 selects MODE 1 for the whole bundle and does not support mode changes within a file. MODE 2 (160 × 256, 16 logical colours) is outside this format version.

**Memory warning:** On a standard 32 KiB Model B, MODE 1's 20 KiB screen occupies `&3000–&7FFF`, leaving at most 12 KiB below it before operating-system workspace, the program start address, and other reservations. That is too little to promise support for arbitrary DAAD interpreters, databases, and graphics. On the Master 128, MODE 129 places the MODE 1 screen in shadow memory and leaves the main `&0000–&7FFF` RAM bank available for the runtime, subject to its actual workspaces. The 20 KiB display uses more shadow-screen memory than MODE 4 but does not take that space from the resident main-RAM range. The Master also has up to 64 KiB of sideways RAM in four 16 KiB pages; it is banked, not one flat 64 KiB address range. Some configurations can make pages unavailable by fitting ROMs, so the loader must identify usable banks and check capacity.

The current native renderer draws through MOS graphics calls and reads pixels with OSWORD 9; it does not keep a second full-screen framebuffer. FILL/SHADE share a 512-entry horizontal-span buffer (2,560 bytes) in resident I/O workspace. Solid fills recycle pending spans after painting; shades retain visited spans because pattern pixels can still equal the original colour. If the pending work or shade history exceeds capacity, DISPLAY stops with `BAD DDB DATA` rather than silently accepting a partial picture. The cursor is unchanged by either operation, and SHADE supports all 256 glyphs. This is a runtime memory limit, not a `.BDG` file-format restriction.

### Runtime loading and memory layout

The legacy DAAD platforms load the interpreter first, the game database next, and graphics last. BBC v1 keeps this order, but replaces the assumption of one contiguous RAM range with a Master memory map:

1. Load the interpreter into its resident main-RAM region. Use MOS memory reports rather than assuming a fixed `PAGE` or `HIMEM`: OSBYTE `&84` reports current `HIMEM`, and OSBYTE `&85` reports it for a selected screen mode; shadow mode reports `&8000`.
2. Reserve the v1 active-font slot at `&7800–&7FFF` (2,048 bytes). The runtime sets `HIMEM=&7800` before allocating BASIC workspace or loading its resident code. Keep the slot in main RAM and copy each selected font there before rendering.
3. Load the DDB game data into the available resource regions.
4. Load graphics last. Within the available resource pool, allocate graphics from the highest free bank/offset downward, while keeping the DDB at the lower end. Fail if the combined assets do not fit without overlap.

On the Master 128, `&0000–&7FFF` is main RAM. With shadow display enabled, the screen uses the separate shadow bank; do not count that displayed screen memory as available data storage. Sideways RAM is selected in 16 KiB pages through the `&8000–&BFFF` window. Only the currently selected page is directly visible there, and selecting another page changes the contents of that address window. The runtime must use MOS-supported reservation and page-selection services, claim only banks identified as RAM, and never overwrite sideways ROMs or assume all four pages are available.

The runtime builds a memory map from safe main-RAM ranges and usable sideways-RAM pages. The initial Master profile uses the observed `PAGE` as the lower boundary and `&7800` as the exclusive upper boundary for resident interpreter code and workspace; on the supplied Master, `PAGE=&0E00`, yielding a provisional maximum of `&6A00` bytes before subtracting actual interpreter and workspace sizes. Every stored resource is addressed internally by its region, bank (when applicable), and 16-bit offset. A bank switch must not invalidate code or live pointers; code that selects pages and the state needed across a switch stay in main RAM. Copy bytes into a main-RAM work buffer when an operation cannot safely consume them in place. The pool is an allocation order, not a flat CPU address space, and the runtime must track each asset's placement.

The initial loader prototype uses only usable sideways-RAM pages for the DDB and `.BDG`: it allocates DDB extents from low bank/offset to high, then graphics extents from high bank/offset downward. Both files may split at 16 KiB page boundaries; a file-offset-to-bank-and-offset extent table is retained for the runtime. The loader reads files in 256-byte chunks through a main-RAM buffer, writes them with absolute OSWORD `&42` transfers, then reads each chunk back and compares it byte-for-byte before continuing. It excludes OSBYTE `&45` pseudo-data pages and the current language ROM, and accepts an operator mask for any other pages used by live software. The operator must verify the mask before confirming writes.

Each memory profile defines the ordered resource segments used by its allocator. A main-RAM segment has profile-defined safe bounds; a sideways segment identifies one usable RAM page and offsets `0..0x3FFF`. The loader assigns the DDB from the low end of this logical allocation order and the `.BDG` from the high end, splitting either file across segments when necessary. It records each file-offset range's segment and bank separately; it must never turn the whole allocation order into a raw 16-bit pointer range.

The `.BDG` offsets remain file-relative and are never RAM load addresses. Font IDs select bitmap data; they do not specify RAM locations. Startup copies the default text font's complete 2,048-byte bitmap into the fixed active-font slot. The Master installs printable rows in its MOS character RAM; ordinary game text and keyboard echo use that font with native cursor, window, clearing, and scrolling services. MOS control-code collisions are translated to printable slots; original DAAD glyph IDs remain unchanged in the source font. The MOS font is restored on normal and interpreter-error exits. Vector `TEXT`/`SHADE` read the selected entry's font from the banked bundle, preserving the parent's selection across subroutine calls without replacing the default text font. The active-font address, safe main-RAM ranges, and usable sideways banks belong to the Master runtime profile, not the bundle. If the DDB and graphics cannot fit alongside the interpreter, workspace, font slot, and screen resources, the loader must report a memory error.

## 3. Palette model

Each picture has a mapping from the four stored pixel values to BBC physical colours:

- A stored pixel value is `0..3`; palette bytes 0–3 map the corresponding logical pixel values.
- A palette entry is a BBC physical colour number `0..7`: black, red, green, yellow, blue, magenta, cyan, white.
- MODE 1 uses all four entries. MODE 4 is reserved for a possible later profile and is not valid in v1 files.
- `INK` and `PAPER` select which stored pixel value (`0..3`) to write for foreground and background operations; they do not alter the physical-colour map.
- The map is global to BBC hardware. When a location picture installs a different map, already visible pixels are displayed through the new map too.
- Startup uses shadow MODE 129, even without picture art, with logical pens
  0=Black, 1=White, 2=Yellow, 3=Blue (BBC physical map `[0,7,3,4]`).
  Text starts in pen 1 on paper 0. DAAD INK/PAPER byte operands wrap modulo
  four, including indirect operands; for example INK 5 selects pen 1.
  This CPC-style wrap does not relax BDG palette, initial-pen or vector-command
  validation. Text pen selections and vector ink/paper state are independent.
  DISPLAY installs a picture's palette without reselecting the mode or
  resetting text pens; PICTURE alone leaves the installed palette unchanged.

Flashing and palette changes within a picture are not part of v1. Editors should warn if visible pictures use different maps, since switching maps recolours the whole screen.

## 4. File layout

All multi-byte integers are unsigned little-endian unless noted. Offsets are from the first byte of the file. Version 1 files are limited to 65,535 bytes and 256 picture/subroutine IDs.

### 4.1 Header — 24 bytes

| Offset | Size | Field | Version 1 value / meaning |
| ---: | ---: | --- | --- |
| 0 | 4 | Magic | ASCII `BBCG` |
| 4 | 1 | Major version | `1` |
| 5 | 1 | Minor version | `0` |
| 6 | 1 | Display profile | Must be `1` for v1 MODE 1 |
| 7 | 1 | Flags | `0`; non-zero values are invalid in v1 |
| 8 | 2 | Entry count | `1..256`; number of directory entries |
| 10 | 2 | Entry-directory offset | `24` in v1 |
| 12 | 2 | BBC PLOT-coordinate width | `1280` native PLOT units; not the command-byte range |
| 14 | 2 | BBC PLOT-coordinate height | `1024` native PLOT units; not the command-byte range |
| 16 | 1 | Font count | `1..255`; number of font descriptors |
| 17 | 1 | 8×8 cell columns | `40` |
| 18 | 1 | 8×8 cell rows | `32` |
| 19 | 1 | PLOT units per pixel | `4` for MODE 1 |
| 20 | 2 | Font-directory offset | `24 + 20 × entry_count` |
| 22 | 1 | Default text font ID | `0..254`; must reference a font descriptor; new bundles use cell width `8` |
| 23 | 1 | Reserved | Must be `0` |

### 4.2 Directory entry — 20 bytes each

Entries are sorted by ID. IDs must be unique across pictures and subroutines.

| Offset | Size | Field | Meaning |
| ---: | ---: | --- | --- |
| 0 | 1 | Entry ID | DAAD picture/subroutine ID, `0..255` |
| 1 | 1 | Kind | `0` = picture; `1` = subroutine |
| 2 | 1 | Flags | `0` in v1 |
| 3 | 1 | Font ID | Per-entry glyph-set override for `TEXT`/`SHADE`; `0xFF` inherits the header font |
| 4 | 4 | BBC palette map | Bytes 0–3 map logical pixel values 0–3; physical colour numbers `0..7` |
| 8 | 1 | Initial ink | Logical pen `0..3` for a picture |
| 9 | 1 | Initial paper | Logical pen `0..3` for a picture |
| 10 | 1 | Window line | Top-origin 8×8-cell row, `0..31` |
| 11 | 1 | Window column | Left-origin 8×8-cell column, `0..39` |
| 12 | 1 | Window height | Cell rows, `1..32`; zero for a subroutine |
| 13 | 1 | Window width | Cell columns, `1..40`; zero for a subroutine |
| 14 | 2 | Stream offset | File-relative offset to command stream |
| 16 | 2 | Stream length | Byte length, including the final `END` |
| 18 | 2 | Reserved | Must be `0` |

For a picture entry, the window is the area cleared by `DISPLAY` and used as the clipping window by the BBC pixel renderer. A subroutine has `line=column=height=width=0`; its four palette and initial ink/paper fields are also zero because it inherits the caller's state. Picture ink and paper values must each be in `0..3`.

New pictures use these editor defaults unless the designer changes them: window line `0`, column `0`, height `32`, width `40`; palette map `[0,7,3,4]` (black, white, yellow, blue); initial ink `1`; initial paper `0`; font ID `0xFF` (inherit the bundle's 8×8 font). Existing explicit palettes remain valid and unchanged. Subroutine entries default to zero window, palette, and initial ink/paper values.

The window is top-origin in 8×8 cells. Its half-open pixel bounds are `x=[column×8, (column+width)×8)` and bottom-origin `y=[256-(line+height)×8, 256-line×8)`. Multiply pixel bounds by four for equivalent BBC PLOT-unit bounds. A full-screen window is `(line=0, column=0, height=32, width=40)`.

#### Canonical section order and offsets

All offsets are absolute from file byte 0. A conforming writer emits sections in this order, with no padding:

1. 24-byte header.
2. `entry_count × 20` byte entry directory at offset 24.
3. `font_count × 12` byte font directory, sorted by font ID.
4. Each 2,048-byte font bitmap in ascending font-ID order.
5. Each picture/subroutine command stream in ascending entry-ID order.

The header's font-directory offset is `24 + 20 × entry_count`. Each font descriptor's bitmap offset and each entry's stream offset points to its first byte in sections 4 and 5. Sections must not overlap or leave gaps. The whole file must fit within 65,535 bytes. There is one shared ID namespace for pictures and subroutines. Font IDs are `0..254`; `0xFF` is reserved to mean “inherit the header font.”

A bundle must contain at least one entry and one font, but it does not need a location-picture entry. A no-picture bundle may contain an `END`-only subroutine as a placeholder alongside its font data. The placeholder is not a location picture and must be ignored by `PICTURE` and `DISPLAY`.

#### One-picture layout example

For one picture (ID 0) and one 8×8 font (ID 0), offsets are:

```text
Header                 0..23
Entry directory       24..43
Font descriptor       44..55
Font bitmap           56..2103   (2048 bytes)
Picture stream       2104..end
```

The header's font-directory offset is `44`; the font bitmap offset is `56`; the picture stream offset is `2104` (`0x0838`). The 2,048-byte bitmap is the selected font's raw data. With the 8-byte example stream, the complete bundle is 2,112 bytes.

```text
Header:
42 42 43 47 01 00 01 00 01 00 18 00 00 05 00 04
01 28 20 04 2C 00 00 00

Entry directory (full-screen picture, default four-pen palette):
00 00 00 FF 00 07 03 04 01 00 00 00 20 28 38 08
08 00 00 00

Font descriptor (ID 0, 8×8):
00 08 08 00 01 01 00 01 38 00 00 08

8-byte stream (move to origin, plot one pixel, end):
01 00 00 02 00 00 00 00
```

### 4.3 Font descriptors — 12 bytes each

The supplied font samples are each 2,048 bytes, matching 256 glyphs × 8 scanlines × 1 byte per scanline. The Spectrum and MSX samples are byte-identical and use 6-pixel-wide text cells. The C64 sample has the heavier glyph style; the Amstrad sample uses 8 × 8 text cells. All four samples have the same raw record shape.

| Offset | Size | Field | Version 1 meaning |
| ---: | ---: | --- | --- |
| 0 | 1 | Font ID | Referenced by the entry directory |
| 1 | 1 | Cell width | `6` or `8` pixels |
| 2 | 1 | Cell height | `8` pixels |
| 3 | 1 | Flags | `0` in v1: leftmost pixel is bit 7; other values are invalid |
| 4 | 1 | Bits per pixel | `1` |
| 5 | 1 | Bytes per scanline | `1` |
| 6 | 2 | Glyph count | `256` |
| 8 | 2 | Bitmap offset | File-relative offset to raw glyph data |
| 10 | 2 | Bitmap length | `2048` bytes |

Glyphs are stored in ID order, each as eight scanline bytes, with scanlines in top-to-bottom order and the leftmost pixel in bit 7. Cell width records the source font's intended width; it does not change the eight-byte glyph stride. Bitmap offset must be in the canonical font-bitmap section and length must be exactly 2,048.

The Master runtime uses eight-pixel text cells, giving 40 columns and 32 rows. Character code `c` selects bytes `[c×8, c×8+8)` and displays all eight bits of each row. Existing width-6 descriptors remain accepted, but are displayed unmodified in an eight-pixel cell, not cropped or advanced six pixels. The previously proposed 53-column layout is not used. Picture entries may override the glyph set used by vector `TEXT` and `SHADE`. Character codes are DAAD glyph IDs; no Unicode conversion is implied.

The supplied Spectrum/MSX `AD8x6` samples establish the packing: for every printable ASCII glyph (codes 32–126), the two least-significant bits of every scanline are clear (0 set bits across 760 scanlines). Reading bit 7 as the leftmost pixel and scanlines top-to-bottom yields recognizable glyphs. For example, `A` (code `0x41`) is `70 88 88 F8 88 88 88 00`; its first row becomes `.###..` when bits 7–2 are drawn left-to-right. The exclamation-mark glyph has `0x20` in its vertical strokes, placing the mark near the centre rather than at the right edge. The 1991 manual independently specifies six-pixel text width for the compressed text mode. Thus ordinary 6×8 text uses bits 7–2 and advances six pixels.

Do not discard those two bits from the stored glyph. The complete 256-glyph table is also used for 8×8 graphics characters and shade patterns; some extended glyph rows do use the low bits. The BBC renderer preserves all eight columns for ordinary text, `TEXT`, and `SHADE`. The six-pixel packing above describes the supplied legacy Spectrum/MSX font, not a BBC text-advance rule.

The Spectrum and MSX `AD8x6` files are byte-identical; the Amstrad and C64 samples also render correctly with the same MSB-left, top-to-bottom interpretation. The attached [font comparison sheet](daad-font-verification.png) shows the printable glyphs under the verified and reversed bit orders. The uploaded executable images do not contain an exact, unmodified 2,048-byte font block, so the packing and text width are verified from the font samples, the DAAD manual, and the supplied bytecode reference rather than a live execution trace.

## 5. Version 1 command stream

Every command has the fixed byte length shown below. Integers are little-endian; signed values are two's-complement. A stream ends with exactly one `END`, which is its final byte. Unknown commands, missing `END`, or trailing bytes after `END` invalidate the bundle.

| Opcode | Command | Arguments | Total bytes |
| ---: | --- | --- | ---: |
| `00` | `END` | — | 1 |
| `01` | `MOVE_ABS` | `x:u8, y:u8` | 3 |
| `02` | `PLOT_ABS` | `x:u8, y:u8, draw_flags:u8` | 4 |
| `03` | `MOVE_REL` | `dx:i8, dy:i8` | 3 |
| `04` | `LINE_REL` | `dx:i8, dy:i8, draw_flags:u8` | 4 |
| `05` | `FILL_REL` | `seed_dx:i8, seed_dy:i8, draw_flags:u8` | 4 |
| `06` | `SHADE_REL` | `seed_dx:i8, seed_dy:i8, glyph_id:u8, draw_flags:u8` | 5 |
| `07` | `BLOCK_TO` | `x:u8, y:u8` | 3 |
| `08` | `SET_INK` | `pixel_value:u8` | 2 |
| `09` | `SET_PAPER` | `pixel_value:u8` | 2 |
| `0A` | `TEXT` | `glyph_id:u8, column:u8, row:u8` | 4 |
| `0B` | `CALL_SUBROUTINE` | `entry_id:u8, scale_code:u8, mirror_flags:u8` | 4 |

### Command behavior

- `MOVE_ABS` and `MOVE_REL` update the current logical point without drawing. `LINE_REL` draws to `(current_x+dx, current_y+dy)` and then updates the current point. `PLOT_ABS` plots at its absolute point and updates the current point even if clipping hides the pixel.
- Absolute coordinates are unsigned bytes in `0..255`; relative deltas are signed bytes in `-128..127`. After every `MOVE_REL` or `LINE_REL`, the cursor must remain within `0..255` on both axes. Conforming writers/validators reject any reachable path that leaves this normalized grid; coordinates do not wrap. This keeps the runtime cursor byte-sized. Drawing that remains on-grid is clipped to the active picture window. A FILL/SHADE seed may be outside the canvas/window and then has no effect.
- Convert logical coordinates to MODE 1 pixels before clipping: `pixel_x=floor((x×319+127)/255)` and `pixel_y=y`, with pixel origin at bottom-left. This nearest-integer X mapping places logical endpoints 0 and 255 at pixel columns 0 and 319; Y endpoints map directly to rows 0 and 255. For BBC PLOT calls, use `(4×pixel_x, 4×pixel_y)`. Rasterize lines using this exact all-octant integer Bresenham procedure after converting both endpoints; emit both endpoints and discard writes outside the clip without moving endpoints to the clip edge:
  ```text
  dx = abs(x1-x0); sx = (x0 < x1) ? 1 : -1
  dy = -abs(y1-y0); sy = (y0 < y1) ? 1 : -1
  err = dx + dy
  repeat:
      emit (x0,y0)
      if (x0,y0) == (x1,y1): stop
      e2 = 2*err
      if e2 >= dy: err += dy; x0 += sx
      if e2 <= dx: err += dx; y0 += sy
  ```
- `draw_flags` bit 0 is `INVERSE`; bit 1 is `OVER`; bits 2–7 must be zero. For `PLOT_ABS`, `LINE_REL`, `FILL_REL`, and `SHADE_REL`, inverse flips the source bitmap bit. Without over, source bit 1 writes current ink and bit 0 writes current paper. With over, each source bit toggles the destination pixel (`destination XOR source_bit`). Thus `INVERSE|OVER` toggles only source-zero pixels.
- `SET_INK` and `SET_PAPER` accept `0..3`. They select the stored pixel value used for source bits 1 and 0; the picture's four-byte BBC palette map converts stored values to physical colours.
- With `OVER` set, a source bit is the numeric mask `0` or `1` and is XORed with the existing logical pixel value (`0..3`); a set bit toggles the low bit of that value, matching the v1 one-bit source-pattern operation.
- `FILL_REL` uses the logical seed `(current_x+seed_dx, current_y+seed_dy)`, which is converted to a pixel before filling. It finds the four-connected region of pixels matching the seed pixel's original value, bounded by the picture window. It uses an all-one source pattern. `SHADE_REL` uses the same region rule and applies the selected full 8×8 glyph as a repeating pattern. Pattern phase is aligned to the screen's 8×8 grid: glyph column is `pixel_x mod 8`; glyph row is `(255-pixel_y) mod 8`. Inverse flips the pattern. Fill and shade leave the current point unchanged. If the seed is outside the window or canvas, the command is a no-op.
- For FILL/SHADE, pattern bit 1 writes ink and pattern bit 0 writes paper when `OVER` is clear. When `OVER` is set, only set pattern bits toggle pixels; clear bits do nothing. The region is determined before pixels are modified.
- `BLOCK_TO` fills the inclusive rectangle between the current point and absolute logical endpoint `(x,y)` with current ink. Both endpoints are converted to pixels using the normalized mapping; the operation is clipped to the window and does not change the current point.
- `TEXT` writes an opaque 8×8 cell: glyph bit 1 writes ink and bit 0 writes paper. Columns are `0..39`, rows are `0..31`, both zero-based from the top-left of the display grid. It uses all eight bits per row, as does ordinary text. It does not change the current point.
- Subroutines have kind `1` and picture entries kind `0`. `CALL_SUBROUTINE` starts at the caller's current point and returns with the point reached by the subroutine; ink and paper changes persist in the picture stream. Calling a picture entry is invalid. Nesting is limited to ten active subroutine calls; each non-`END` opcode executed during one `DISPLAY` counts toward the 65,535-command budget, after which that display aborts with an error.
- `scale_code=0` means 8/8 (full size); `1..7` mean that many eighths. Scale is applied to `MOVE_REL`, `LINE_REL`, `FILL_REL`, and `SHADE_REL` deltas only: `scaled=floor(delta×scale_numerator/8)`, where numerator is 8 for code 0 and otherwise equals the code. Then mirror flags are applied: bit 0 negates X; bit 1 negates Y. Other mirror bits must be zero. Absolute moves, plots, blocks, text, and nested calls are not transformed by the parent call.

### Encoding examples

```text
MOVE_ABS x=128, y=255       01 80 FF
LINE_REL dx=-4, dy=8        04 FC 08 00
TEXT glyph=0x41, col=2,row=3 0A 41 02 03
CALL_SUB id=5, scale=0, mirror-X 0B 05 00 01
END                         00
```

The BBC opcodes are a new target encoding. Importers decode the machine-specific Spectrum/MSX/C64/CPC byte layouts and emit these canonical BBC commands.

## 5.1 Runtime connection to DAAD

The interpreter manual separates picture selection from drawing:

- `PICTURE picno` loads a kind-`0` location-picture entry into the picture buffer. If the ID is missing or names a kind-`1` subroutine, no location picture is loaded and the missing-picture condition/action flow applies. Kind-`1` entries are called only by `CALL_SUBROUTINE`.
- `DISPLAY 0` operates only on a buffered kind-`0` location picture: it installs the picture's physical-colour map, sets the logical point to `(0,0)`, initializes ink/paper from the picture entry, and draws its stream. If no location picture is buffered, including after requesting a subroutine ID, `DISPLAY 0` is a no-op. It does not clear the window automatically.
- For `DISPLAY` with a non-zero value, a non-subroutine picture's palette is installed and its window is filled with its initial paper pixel value; the buffered stream is not drawn. A subroutine entry is ignored by `DISPLAY`: it is neither shown nor used to clear the screen. This also allows a default graphics bundle to carry only fonts and an empty subroutine placeholder.
- The drawstring cursor is shared across calls in a picture stream. A subroutine starts at the previous endpoint; colour state is stream state, not a per-call push/pop stack.
- The BBC pixel renderer clips drawing to the active per-picture window. This is a target behavior; the Spectrum editor/interpreter does not clip graphics to its text window in the same way.

The window directory fields mirror DAAD's per-picture window record: top-origin line, left-origin column, height, and width in the target's 40 × 32 grid. V1 defaults new pictures to 32 rows; a two-row bottom text reserve is a 30-row window.

### Pixel, cell, and clipping rules

- The active drawing clip is the intersection of the picture window and the 320 × 256 screen.
- Logical coordinate to pixel conversion is `px=floor((x×319+127)/255)`, `py=y`; pixel row `py=0` is the bottom row. Convert pixels to BBC PLOT calls with `(4×px,4×py)`.
- A window `(line, column, height, width)` covers columns `[column, column+width)` and top-origin rows `[line, line+height)`. Its bottom-origin pixel-Y interval is `[256-8×(line+height), 256-8×line)`.
- A `TEXT` cell `(column,row)` maps glyph scanline `gy=0..7` to pixel `(column×8+gx, 255-row×8-gy)`. Glyph scanlines are stored top-to-bottom and columns left-to-right from bit 7.
- The BBC hardware palette is global. On `DISPLAY 0`, install the entry's four physical colours before drawing; existing screen pixels will then use this map too. Use one shared map for simultaneously visible content if recolouring older pixels is unwanted.

## 6. Compatibility and import

The BBC renderer can share DAAD command *meaning* for movement, drawing, fill, shade, text, colour, and subroutine operations, but uses an 8-bit normalized coordinate grid and a separate wrapper. Each importer must first interpret its source format's own coordinate origin, command bits, and per-picture A-record, then map to the BBC logical grid; do not normalize MSX coordinates to Spectrum coordinates inside the BBC file.

The Spectrum runtime picture area is 256 × 176 pixels, with two 8-pixel text rows below it. For the default full-height BBC window, a proposed aspect-preserving conversion is to draw the 256 × 176 source image into 320 × 220 pixels, centered vertically with 18-pixel margins:

- `bbc_x = source_x` (the normalized X mapping expands 0..255 across all 320 pixels)
- `bbc_y = 18 + round(source_y × 219 / 175)` (the 220-pixel image is centered vertically)

The results are normalized `.BDG` logical coordinates. This is an optional conversion profile, not a bundle-wide rule: a reserved-row or differently positioned BBC window needs a corresponding source-to-window mapping. An MSX importer must apply the MSX file's own origin transform before mapping to the BBC logical grid. Import must map source inks to the selected four-colour BBC palette; artwork needing more than four simultaneous colours requires redesign or explicit reduction in MODE 1.

The manual also confirms that Spectrum's 40-column text output shares hardware attribute cells with 32-column clearing/scrolling, and that MSX uses per-pixel-line colour attributes. These differences need source-specific handling; they should not be hidden in the BBC renderer. The supplied reference's C64/CPC editor canvas sizes do not establish their runtime windows.

## 7. Validation requirements

A v1 reader should reject a bundle if:

- Magic/version/profile is not `BBCG`/`1.0`/MODE 1; dimensions or fixed grid values do not match this spec.
- Entry count or font count is out of range; IDs are duplicated or unsorted; kind is not 0 or 1; or any reserved field/flag is non-zero.
- A bundle contains no entries or no font descriptors. A bundle with only kind-`1` subroutines is valid but has no displayable location pictures.
- Any section offset, length, or canonical order is invalid; sections overlap, leave gaps, or the file exceeds 65,535 bytes.
- The default font ID is missing; a per-picture font ID other than `0xFF` is missing.
- A font descriptor has invalid dimensions/flags, a non-2,048-byte bitmap, or a bitmap outside the canonical font-data section.
- Palette values exceed `7`; picture initial ink/paper or `SET_INK`/`SET_PAPER` values exceed `3`; or a subroutine has non-zero palette/initial ink/paper fields.
- A picture window is empty or extends beyond the 40 × 32 cell grid; a subroutine has non-zero window values.
- A `TEXT` coordinate is outside the 40 × 32 cell grid, or a command has invalid flags. All absolute drawing coordinates are bytes, so every possible encoded value is within the logical grid.
- A command is truncated, the stream length is invalid, `END` is missing/not final, or trailing bytes follow `END`.
- A subroutine call targets a picture or missing ID, has invalid scale/mirror values, exceeds ten active calls, moves the cursor outside the normalized grid, or exceeds the per-display 65,535-command budget.

The designer should show these errors before export and report the picture ID and command offset.

The dependency-free Python validator, writer, and preview renderer are in [`tools/bdg.py`](../tools/bdg.py) and [`tools/bdg_render.py`](../tools/bdg_render.py); usage examples are in [`tools/README.md`](../tools/README.md).

## 8. V1 scope and conformance

- V1 is MODE 1 only: 320 × 256 pixels, four stored pixel values, 40 × 32 graphics cells, a normalized 256 × 256 command grid, and 1,280 × 1,024 native BBC PLOT units. Subroutine-only bundles are valid for default/no-picture graphics files.
- The format has a dedicated BBC command encoding. Spectrum/MSX/C64/CPC importers translate source streams into it; BBC files never contain legacy load addresses or interpreter code.
- Runtime loading follows the interpreter → DDB → graphics order and the Master 128 bank-aware allocation rules in §2. Every runnable game supplies a graphics bundle, including text-only games, because the bundle contains the font used for text and shading. Text and graphics both use MODE 129 shadow display. Reserve the profile's fixed active-font slot, map file offsets to resource segments, and reject assets that exceed available main/sideways RAM.
- MODE 4, non-Master memory profiles, animated/flashing palette changes, and more than four colours per visible frame are outside v1.
- The editor and interpreter must use the coordinate, clipping, fill, text, transform, palette, and validation rules above exactly. The raster rules are format requirements; optimizing algorithms are allowed only if they produce the same result.

## Sources checked

- DAAD Builder vector-format reference supplied for Spectrum, MSX, C64, and CPC.
- Spectrum/MSX, C64, and Amstrad font samples supplied with the project.
- *DAAD Manual* (1991), especially interpreter actions and graphics-editor behavior, pp. 44–45, 48, 50–52, 95–101, 103–109, and Appendix A p. 119.
- BBC Microcomputer System User Guide, [PLOT graphics-coordinate description](https://clp.bbcrewind.co.uk/media/BBCUserGuide-1.00.pdf).
- Francis G. Loch, [BBC Micro Screen Formats](https://www.dfstudios.co.uk/articles/retro-computing/bbc-micro-screen-formats/), for the mode geometry, colour counts, and screen-memory table.
- *BBC Master New Advanced User Guide*, [memory map and shadow-screen modes](https://ia601401.us.archive.org/7/items/bbc-master-new-advanced-user-guide/BBC%20Master-New-Advanced-User-Guide.pdf).
- Acorn Support Group, [Application Note 037: Functional Differences Between Master 128 and BBC Models B and B+](http://chrisacorns.computinghistory.org.uk/docs/Acorn/AN/037.pdf).
