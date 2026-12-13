# BBC V3 raster picture format, revisions 1 and 2

For third-party import/export implementations, use the standalone
[B3R1 graphics interoperability specification](daad-v3-graphics-interoperability.md).
It consolidates the binary contract, native bit packing, both codecs, verified
complete-file examples and current host/native compatibility exceptions.
This page retains format history, operational notes and sizing reports.

**Status: MODE 1 and MODE 2 implemented; MODE 2 has a known boundary limitation.**
MODE 2 conversion, decoding and clipping are in place, but repeated BeebEm
frame checks still expose palette bleed into scrolling text near the split.
The user accepted completing this implementation with that known issue.
This does not mean the strict clean-frame check has passed.
The V3 text-only builds
and frozen V2+ BDG reader do not acquire this renderer. B3R1 is a BBC-native
format, not an original DAAD platform's file format.

## Decisions

- Use a separate optional `<game>GR` file for numbered raster pictures. Keep
  the required raw 2,048-byte `FONT` file separate.
- Load the complete graphics file at startup into available sideways RAM,
  alongside the DDB. Do not read the disk during `PICTURE` or `DISPLAY`, and
  do not copy a complete decoded image into main RAM.
- Store pixels as BBC-native screen bytes. Revision 1 uses per-scanline RLE;
  revision 2 also supports an independent LZSS256 stream per picture.
  Both decode one row at a time through an 80-byte maximum row buffer.
- The PNG converter selects the smaller payload per picture by default.
  Use `--compression rle` or `--compression lzss` to force one codec.
- Keep a per-picture BBC physical-colour palette in each picture record.
- Support MODE 1 pictures up to 320×256 and MODE 2 pictures up to 160×96.
  Smaller pictures are allowed; neither mode scales an image.
- Keep this container and decoder independent of the V2+ BDG vector format.

The format and loading policy fit the Master 128 target: the screen is the
decoded destination, while the DDB and compressed pictures remain in the
banked asset store. With the current loader's 16-bit combined-file map, the
DDB plus graphics and XMES files must fit within 65,535 bytes and the actual usable
sideways-RAM banks. The 64 KiB physical total is not a promise that all four
banks are free.

The B+ 128 V3 raster build uses the same B3R1 file and supports MODE 1 pictures.
It rejects MODE 2 split-picture records because the B+ runtime has no equivalent
to the Master User VIA raster-timer path. This target limit does not change the
container format or the Master MODE 2 implementation.

`GFX 2 15` enables the 96-pixel MODE 2 picture band. All 96 rows are available
to the picture: the timing separator is a separate eight-pixel row below it.
MODE 1 text starts at pixel 104 (DAAD cell row 13). Testing is emulator-only;
see [MODE 2 operation and verification](master128-v3-mode2.md).

## Screen modes, dimensions, and palette

All coordinates and dimensions in this container are pixels. Width must be
nonzero and align to a complete native screen byte:

| Mode byte | BBC mode | Maximum dimensions | Pixels per stored byte | Palette entries |
| ---: | --- | ---: | ---: | ---: |
| `1` | MODE 1 | 320×256 | 4 | 4 |
| `2` | MODE 2 upper band | 160×96 | 2 | 16 |

MODE 1 widths must be multiples of four pixels; MODE 2 widths must be
multiples of two. Height is 1 through the mode's maximum. Each row contains
exactly `width / pixels-per-byte` native screen bytes, with no row padding.
Stored bytes use the BBC's native bit/byte layout, not a portable RGB or
indexed-pixel stream.

Palette bytes are BBC ULA physical colour numbers `0..7`, in logical-pen
order. MODE 1 stores four bytes and MODE 2 stores sixteen. MODE 2 therefore
maps its sixteen logical entries onto the eight physical colours; duplicate
physical colours are valid. Flashing is not encoded. The palette is installed
when a picture is displayed, not when selected.

Within a screen region the BBC palette is global. Installing a MODE 1 picture
palette changes existing MODE 1 pixels and text that use those logical pens.
In the split, a MODE 2 picture's sixteen-entry palette affects only the upper
band; the lower text retains its independent four-entry MODE 1 palette.
The graphics designer should use a consistent palette across simultaneously
visible content when that recolouring is unwanted. The agreed default MODE 1
map is `[0, 7, 3, 4]` (black, white, yellow, blue).

## File layout

All multi-byte integers are unsigned, little-endian. Offsets are absolute from
the first byte of the `GR` file. The exact file length must equal the length in
the header. There is no load address or disk wrapper in the file.

### 16-byte header

| Offset | Size | Meaning |
| ---: | ---: | --- |
| 0 | 4 | ASCII magic `B3R1` |
| 4 | 1 | Revision: `1` (RLE only) or `2` (RLE and/or LZSS256) |
| 5 | 1 | Header flags, exactly `0` |
| 6 | 2 | Picture count |
| 8 | 2 | Directory offset, exactly `16` |
| 10 | 2 | Complete file length, `1..65535` |
| 12 | 4 | Reserved, exactly zero |

The count may be zero for a valid pictureless graphics pack. The `PICTURE`
condition then fails for every picture number. A text-only game may omit the
graphics file entirely.

### 16-byte directory entry

There are `picture_count` entries in ascending picture-ID order. IDs are unique.

| Entry offset | Size | Meaning |
| ---: | ---: | --- |
| 0 | 1 | DAAD picture ID, `0..254` (`255` is never a record) |
| 1 | 1 | Mode byte, `1` or `2` |
| 2 | 2 | Width in pixels |
| 4 | 2 | Height in pixels |
| 6 | 2 | Palette offset |
| 8 | 2 | Compressed picture-data offset |
| 10 | 2 | Compressed picture-data length |
| 12 | 1 | Codec: `0` = per-row RLE; `1` = whole-picture LZSS256 |
| 13 | 3 | Reserved, exactly zero |

Each range must lie wholly inside the file and outside the header/directory.
A current native-validation adjacency exception is documented in the
[interoperability guide](daad-v3-graphics-interoperability.md#8-runtime-context-and-implementation-compatibility);
writers should place each palette before its own data.
A directory entry's palette length is implied by its mode. Codec 1 requires
revision 2. Revision 2 may mix both codecs, modes and independent palettes.
For codec 0, data length is the sum of its `height` row records; for codec 1,
it is the length of one compressed stream without row headers.

Palette ranges may alias only when both records have the same mode and exactly
the same palette start and end offsets. Pictures with identical final logical-pen
mappings can therefore share one palette block without changing the directory
layout. Partial palette overlaps and cross-mode palette overlaps are invalid.
Palettes must never overlap row data, and row-data ranges must never overlap
each other, even when their bytes or complete extents are identical.

### Palette and codec 0 rows

The palette is the mode's exact number of single-byte colour values described
above. It is followed, at the separate data offset, by exactly `height` row
records. A row record is:

```text
encoded_length:u16  encoded_bytes[encoded_length]
```

The decoder must consume the complete encoded row and produce exactly the
stored row width. Tokens are:

- `00..7F`: copy the next `token + 1` literal bytes.
- `80..FF`: repeat the next byte `(token & 7F) + 1` times.

Runs cannot cross row boundaries. Truncated tokens, output past the row
width, short output, unused trailing bytes, or a row length outside the
picture's declared data range make the picture invalid. The decoder does not
need an end marker.

### Codec 1: LZSS256

The uncompressed data is the concatenation of all native screen-byte rows,
left to right, top to bottom: exactly `row_bytes * height` bytes. There are no
row-length words in the compressed stream.

Read one flag byte, then up to eight tokens in least-significant-bit-first order:

- Flag bit 1: one following byte is a literal.
- Flag bit 0: two following bytes are `distance_minus_one` and `length_minus_three`.
  Copy `3..258` bytes from `1..256` bytes behind the current output position.

Matches may overlap and cross scanline boundaries. The 256-byte history resets
at the start of every picture, including repeated DISPLAY calls; a match may
not reference bytes preceding that picture. Stop at the exact uncompressed
picture length. Unused high flag bits must be zero, the last match must not
overrun that length, and the compressed extent must be consumed exactly.
Truncation, trailing bytes, invalid initial distances and overlong matches
are errors, not partial pictures or silent fallbacks.

The BBC decoder keeps its history in main RAM and decodes every source row
even when a window clips the destination. It restores main-RAM mapping after
shadow-screen writes. No full decompressed picture buffer is allocated.
See [integration and test package](master128-lzss256.md).

The uncompressed upper bounds are 20,480 bytes for a full MODE 1 image and
7,680 bytes for a full MODE 2 band. Directory, palette and compression
overheads are additional. Either codec can expand incompressible data;
automatic selection compares complete encoded payloads, including the
per-row length words needed by RLE, and reports the final container size.

### PNG converter and sizing sample

`python3 -m tools.daad_v3_raster_convert source.png picture.GR` converts one
8-bit, non-interlaced PNG (up to 320×256) to a B3R1 MODE 1 pack. To combine
multiple images, pass the output path followed by one `--picture ID=PNG` option
per image, for example:

```sh
python3 -m tools.daad_v3_raster_convert game.GR \
  --picture 7=title.png --picture 12=hall.png
```

Use `--mode 2` for an all-MODE-2 pack (up to 160×96), or
`--picture-mode 12=2` to mix MODE 1 and MODE 2 records in one file.
The default MODE 2 palette is `[0,7,1,2,3,4,5,6]` repeated twice.
An explicit MODE 2 palette must contain sixteen physical-colour values.

The converter sorts directory entries by DAAD picture ID and rejects duplicate
IDs or a combined file that exceeds the 16-bit B3R1 size limit.
It stores one palette block per distinct `(mode, palette bytes)` pair, sharing
its offset among matching records regardless of their dimensions or row data.
Each additional matching MODE 1 picture saves exactly four bytes; a shared
MODE 2 palette saves sixteen bytes per additional picture. For example,
ten MODE 1 pictures using one
mapping store four palette bytes rather than forty, saving 36 bytes. No row
data is shared or recompressed by palette deduplication.
Grayscale, RGB, indexed and opaque RGBA PNGs are accepted. Each source colour
maps to the nearest of the four or sixteen logical pens in that picture's physical-colour
palette. The default palette is `[0, 7, 3, 4]`; pass `--palette 0,7,3,4` to
choose a different default, or use `--picture-palette 12=0,2,5,7` to override
the palette for picture 12. Picture-specific palettes work with repeated
`--picture` options and with the single-image form. `--picture-id` chooses the
single image's DAAD picture ID. The converter validates its own output with the
same B3R1 validator used by the loader tests and refuses to replace an existing
output unless `--force` is specified.

The JSON report includes:

- `source_bytes`: total size of all source PNG files;
- `packed_bytes`: complete B3R1 file size, including header, directory,
  palette, row-length words, and encoded rows;
- `uncompressed_screen_size`: total native screen bytes across all pictures.

To check a game's DDB and B3R1 pack against the Master banks, provide either
the DDB file path or its byte size and the graphics pack path:

```sh
python3 -m tools.daad_v3_raster_report game.DDB game.GR \
  --ram-mask 0x0f --pseudo-data-mask 0x02 \
  --language-rom 12 --occupied-mask 0x04
```

The masks use OSBYTE `&44` RAM availability and OSBYTE `&45` pseudo-data
occupancy; the language ROM is excluded when it occupies a candidate bank.
`--occupied-mask` additionally excludes banks used by other live software.
All masks are optional except `--ram-mask`, which must reflect the machine's
available-bank configuration. The output reports usable bank IDs, combined
bytes, physical bank capacity, the 65,535-byte combined-map limit, effective
capacity, spare or excess bytes, and fit status. Effective capacity is the
smaller of the map limit and the actual usable-bank capacity. A B3R1 file is
validated before its size is counted, and fitting bundles are passed through
the same bank allocator used by the Master memory planner.
The report selects the raster BASIC loader's sequential policy: DDB first,
then graphics immediately after it, across ascending usable banks. It does
not use the memory planner's default top-down graphics policy.

Both the sizing samples and asset-fit report include `palette_usage` totals
and a `by_mode` breakdown keyed by `"1"` and `"2"`. Each contains `references`
(picture records), `distinct_blocks` (referenced palette offsets),
`bytes_without_sharing`, `stored_bytes`, and `saved_bytes`. MODE 1 blocks
contain four bytes; MODE 2 blocks contain sixteen. Equal mappings stored at
different offsets count as separate blocks and save nothing. Unreferenced
bytes or padding are not palette blocks, but remain part of the complete
graphics file size. These figures describe sharing already present in the
pack; savings are not subtracted again from asset sizes or RAM usage.

Fitting reports also include `asset_extents` for the DDB and graphics and
`free_ranges` for every unused interval, ordered by bank then offset. Each
free range has `bank`, `bank_offset`, `bank_address`, and `length`; its end
offset is exclusive (`bank_offset + length`). Fully unused usable banks are
included, occupied/excluded banks are omitted, and exact bank fits have an
empty range list. Non-fitting reports omit both allocation lists.
See [the real-ROM emulator load check](master128-raster-load-emulator-check.md)
for an observed multi-bank comparison and reproducible commands.

The free-range lengths sum to `bank_spare_bytes`, the physical unused bank
capacity. With fewer than four usable banks this equals `spare_bytes`. With
four banks it is one byte larger, because `spare_bytes` retains the
65,535-byte combined-map limit while the banks physically hold 65,536 bytes.
That extra physical byte does not increase the permitted combined asset size.

Run `python3 -m tools.daad_v3_raster_report` to regenerate the deterministic
full-screen comparison below. The two scenes are algorithmically generated
reference artwork: a large-area landscape and a detailed stone interior. They
show the range of this row-local codec; they are not measurements of a
particular commercial game's art. `source_bytes` is the PNG input file size;
compression savings are measured against the uncompressed native screen size,
not against PNG.

| Reference scene | Source bytes | Packed bytes | Uncompressed screen |
| --- | ---: | ---: | ---: |
| Repetitive landscape | 1,508 | 3,234 | 20,480 |
| Detailed stone interior | 9,302 | 18,615 | 20,480 |

Both sample packs are validated and decoded back to the exact native screen
bytes in `tests/test_daad_v3_bbc_raster.py`. The B3R1 pack size—not the PNG
size—is the amount to add to the DDB when estimating the combined sideways-RAM
asset requirement.

## Selection, display, and windows

These are implemented BBC V3 runtime semantics, not claims about an original BBC
interpreter:

- `PICTURE id` looks up a location record and buffers its ID and metadata. A
  found record makes the condition true. A missing ID or ID 255 makes it
  false, skips the current condition/action continuation as DAAD specifies,
  and leaves the previous selection unchanged. Selection does not change the
  screen, palette, window, or text pens.
- The record's mode must match the active BBC `GFX 0 15` full-screen MODE 1 or
  `GFX 2 15` split MODE 2 selection. A valid record for the other mode behaves
  as unavailable and does not replace the previous selection.
- `DISPLAY 0` displays the buffered location. A nonzero `DISPLAY` clears the
  clipped drawing window to logical pen 0 without decompressing the picture.
  With no valid buffered location for the active mode, `DISPLAY` does nothing.
  Changing mode retains the selection but does not reinterpret its pixel data.
- Flag 29's pictures-off bit suppresses all display effects, but not the
  `PICTURE` lookup/condition.
- MODE 1 pixels map to the 320×256 screen. The configured Window 0 is the
  drawing viewport in the existing 40×32 DAAD cell grid, with each cell
  covering 8×8 MODE 1 pixels.
- For the MODE 2 split, Window 0 describes the upper 160×96 graphics
  band in the same 40×12 cell grid, with each cell covering 4×8 MODE 2 pixels.
  A blank cell row follows at pixels 96–103; MODE 1 text starts at row 13.
  The game designer is responsible for
  choosing appropriate Window 0 geometry and keeping other windows out of the
  graphics band.
- Pictures are opaque and drawn from their top-left at the viewport's top-left.
  The renderer clips at the viewport and the active mode's screen boundary;
  it never scales. Pixels outside the image remain untouched. A smaller image
  does not clear the rest of the window on `DISPLAY 0`.
- The interpreter does not silently repair an incorrectly sized Window 0.
  Its clipping result is deterministic; overlapping text or windows remain a
  game-design issue.

`GFX 0 15` selects full-screen MODE 1 and clears Flag 29 bit 6.
`GFX 2 15` enables the split and records it in that bit. Other selector/value
combinations do not switch the BBC display. GFX never repositions game windows
or converts existing screen bytes. Entering the split clears the separator
to logical pen 0; use matching background colours in both regions if a uniform
separator is wanted.

Native packing, with pixels numbered left-to-right inside each byte:

- MODE 1 pixel `p=0..3`: pen bit 1 goes to bit `7-p`, pen bit 0 to `3-p`.
- MODE 2 pixel `p=0..1`: pen bits 3, 2, 1, 0 go to bits
  `7-p`, `5-p`, `3-p`, `1-p`, respectively.

## Loading and failure policy

At startup, the loader opens the optional graphics file and copies nonempty
graphics to unused sideways RAM without changing the existing FONT slot or
DDB. The BASIC loader treats a zero-byte GR as absent; it is not a valid
B3R1 file. Before Process 0, the interpreter checks the exact declared length
and validates the header, directory order, IDs, modes,
dimensions, reserved bytes, palette ranges, offsets, and all row-stream
boundaries before starting the game. A missing graphics file is accepted
without statically inspecting the DDB for picture references; its normal
`PICTURE` lookup simply fails when no matching pack record exists.

Malformed headers, impossible extents, invalid palettes, or bad row streams
produce an explicit loader/runtime data error; they must not be treated as an
empty or missing picture. `DISPLAY` validates/decodes a complete row into the
small row buffer before changing that row on screen. A decoding error aborts
the display and reports the data error; it must never overrun the row buffer
or write outside the active viewport. Full startup validation should make
such a display-time error exceptional.

The first implementation must prove the graphics pack and DDB fit in the
loader's actual usable sideways banks. It must fail explicitly on insufficient
space instead of dropping pictures, reducing the font, or using main-RAM space
reserved for the interpreter.

## Test fixture

[`fixtures/daad-v3-raster-8x2.hex`](fixtures/daad-v3-raster-8x2.hex) is a
45-byte complete `B3R1` file containing picture 7: an 8×2 MODE 1 image, the
default four-colour palette, one repeated row and one literal row. The `.hex`
extension is intentional: whitespace-separated hex bytes are the fixture
source, not a binary disk file. Its rendered native rows are:

```text
00 00
55 AA
```

It is small enough for parser/decoder tests while exercising the header,
directory, palette, row lengths, both RLE token forms, and exact expansion
checks. Malformed variants are covered by the host and native tests; this
fixture does not replace representative game artwork or rendered-frame checks.

## Implementation boundary

Use `master128_interpreter_v3raster_english.bin` or its Spanish counterpart
with `master128_v3_raster_loader.bas`. The loader accepts optional GR/XM assets
and requires FONT. The separate V3 text-only profiles remain available.

MODE 1 and MODE 2 share a bounded native-byte shadow-screen copier: both
formats use eighty bytes per full scanline. No full-image buffer is allocated.
The V2+ vector renderer is unchanged.

The split reserves **User VIA Timer 1**, leaving the System VIA MOS clock
alone and passing vertical sync to MOS. Cleanup restores the prior IRQ vector,
interrupt enables and User VIA configuration/latch, and returns to MODE 1.
The prior User VIA timer is restarted from its saved latch, not its exact old
counter phase. Native extensions using that timer must coordinate with GFX.
Cursor and flash control remain synchronized with the MOS ULA-control copy.
See [the current test package and verification](master128-v3-mode2.md).
