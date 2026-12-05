# DAAD BBCG / `.BDG` reference tool

`bdg.py` and `bdg_render.py` are dependency-free Python reference tools for
[BDG v2.0](../docs/daad-bbc-vector-format-v2.0.md).

V2 targets the BBC Master 128's shadow MODE 1 display: 320×256 pixels and
four logical colours across the whole screen. Each picture maps those four
logical values to BBC physical colours; the palette is global, not per 8×8 cell.

## Validate a bundle

Rebuild the complete designer and hardware-test ZIP, including matching
English/Spanish runtimes, with:

```sh
python3 -m tools.package_bdg_handoff
```

The ZIP includes regenerated T1/T2 graphics and a PIX diagnostic demonstrating
unaligned glyphs/rectangles and all 320 pixel columns. Previous v1 hardware
results are not physical confirmation of the v2 build.

```sh
python3 -m tools.bdg validate path/to/game.BDG
```

The validator checks header/section layout, fonts, packed nine-bit coordinates,
command boundaries, calls, command budgets, and cursor bounds (X 0–319,
Y 0–255). TEXT is anchored at arbitrary pixel coordinates, not cells.
BLOCK_TO has pixel-accurate inclusive boundaries. PLOT, LINE and FILL use
three bytes; TEXT and SHADE use four. V1 files must be regenerated.
Bundles with fonts and an END-only subroutine placeholder are valid, but have
no renderable location picture.

## Write a minimal sample bundle

```sh
python3 -m tools.bdg example sample.BDG \
  --font attached_assets/0_AD8x8_1796108909879.CHR
```

The sample has one full-screen picture, the supplied 8×8 font, and a stream that plots a pixel at the origin. Existing output files are not replaced unless `--force` is supplied.

## Write the no-picture default bundle

```sh
python3 -m tools.bdg default default.BDG \
  --font path/to/8x8-font.CHR
```

This writes entry 0 as an END-only subroutine with the selected 8×8 font. It is a valid default graphics bundle for a game with no location pictures; `PICTURE` and `DISPLAY` do not show the placeholder. The font file must be exactly 2,048 bytes. Existing output files are not replaced unless `--force` is supplied. Older width-6 descriptors remain valid; native game text displays their complete eight-bit rows in 40 columns too.

## Render a picture preview

```sh
python3 -m tools.bdg render path/to/game.BDG preview.png --picture 0
```

The renderer produces a 320×256 PNG, clips to the picture window, and follows the v2 four-colour palette, font, line, fill, shade, text, block, and subroutine rules. The BBC physical colours are shown as ideal RGB primaries for preview; monitor and CRT colour differences are not emulated. Existing PNGs are not replaced unless `--force` is supplied.

## Convert original CPC graphics for BBC testing

```sh
python3 -m tools.cpc_to_bdg attached_assets/T1G_1796293897843.BIN \
  generated-artifacts/T1G.BDG \
  --font attached_assets/0_AD8x8_1796108909879.CHR \
  --viewer generated-artifacts/T1VIEW.DDB
```

The converter checks the AMSDOS header and graphics tables, preserves location
picture IDs, and expands drawing subroutines before converting coordinates.
See [the conversion notes](../docs/cpc-graphics-conversion.md) for supported
commands, deliberate approximations, sizes, and testing limitations.

## Convert a PNG to a BBC V3 raster picture

```sh
python3 -m tools.daad_v3_raster_convert picture.png picture.GR \
  --picture-id 7 --palette 0,7,3,4
python3 -m tools.daad_v3_raster_convert game.GR \
  --picture 7=title.png --picture 12=hall.png
python3 -m tools.daad_v3_raster_report
```

The converter accepts opaque 8-bit, non-interlaced grayscale, RGB, indexed or
RGBA PNGs up to 320×256. It maps pixels to the nearest of four logical pens,
encodes native MODE 1 bytes using row-local RLE, validates the B3R1 result, and
prints JSON with source PNG size, packed file size and uncompressed screen
size. Repeat `--picture ID=PNG` to combine multiple pictures; IDs are sorted
and must be unique. `--palette` selects the default palette, while repeated
`--picture-palette ID=COLOUR,COLOUR,COLOUR,COLOUR` options override it for
individual pictures. The size-report command compares repeat-heavy and detailed
full-screen test scenes. See the
[B3R1 proposal](../docs/daad-v3-bbc-raster-format-v1.md) for the measured
sizes and format boundaries.

### Check the Master loading limit and compact without changing fonts

```sh
# Report and check an existing pair; nonzero exit if it cannot fit.
python3 -m tools.bdg size game.BDG --database game.DDB --banks 4

# Losslessly compact an existing bundle, checking the pair before writing.
python3 -m tools.bdg compact game.BDG small.BDG --database game.DDB --banks 4

# Convert and compact after CPC coordinate expansion, retaining --font for
# game text and the original CPC font for pictures and shading.
python3 -m tools.cpc_to_bdg attached_assets/T1G_1796293897843.BIN \
  generated-artifacts/T1-small.BDG \
  --font attached_assets/0_AD8x8_1796108909879.CHR \
  --database attached_assets/maroland1_1796229359877 \
  --size-report --compact --banks 4
```

`--size-report` reports DB + GR bytes, the effective capacity, spare/excess
bytes, required/available 16 KB banks, and bytes saved. The capacity is the
smaller of 65,535 and `--banks * 16384`; the fourth bank does **not** permit a
65,536-byte pair. Supply the actual DDB with `--database`; without it the DB
size is zero, or the generated slideshow's size when using `--viewer`.
`--viewer` and `--database` are mutually exclusive. The converter enforces
capacity when requesting a report, compaction, a database, or a non-default
bank count. Neither output is written on capacity failure. Existing files
require `--force` to replace, even after successful compaction.

Compaction only factors identical command-boundary sequences in location
pictures into unscaled, unmirrored BDG v2 helpers. It preserves all selected
fonts (even identical ones), picture metadata, coordinates, glyph IDs, and
rendered output. Existing subroutines remain unchanged. It is a bounded,
best-effort reduction, limited by free entry IDs and DISPLAY's command budget,
not an optimal compressor. Some files cannot shrink; if the resulting pair
still cannot fit, the tools fail without replacing fonts or dropping artwork.
The BDG file-size and loader address formats are unchanged. Input BDGs must
already be valid v2 files of at most 65,535 bytes.

Python callers can use `compact_bundle(data)` and
`size_report(len(graphics), len(database), available_banks=4).require_fit()`
from `tools.bdg`; `convert(..., compact=True)` also preserves both fonts.
Plain `build_bundle` / `write_bundle` retain their original behavior and do
not infer a DDB size or free RAM bank count.

## Use the writer from Python

```python
from tools.bdg import CommandStreamBuilder, Entry, Font, build_bundle, validate_bytes
from tools.bdg_render import render_picture

font = Font(font_id=0, cell_width=8, bitmap=font_bytes)  # exactly 2,048 bytes
stream = CommandStreamBuilder().move_abs(0, 0).plot_abs(0, 0).finish()
picture = Entry(entry_id=0, kind=0, stream=stream)
bundle_bytes = build_bundle((picture,), (font,), default_text_font_id=0)
parsed = validate_bytes(bundle_bytes)
preview_png = render_picture(parsed, picture_id=0).to_png()
```

`CommandStreamBuilder` has typed methods for every v1 opcode and `finish()` appends the required final `END`. Matching `encode_*` functions are available when building streams another way. Absolute coordinates use one unsigned byte per axis; relative deltas use one signed byte per axis. The helpers check coordinate, flag, and integer ranges before writing bytes. `build_bundle` sorts entries and fonts into canonical order. The reference tools do not import the legacy machine-specific formats.

## Run tests

Install the test extra (`uv sync --extra test`) and the cc65 assembler tools.
The test extra includes `py65` for the native CPU tests and pinned `z80` for
same-DDB comparisons against the supplied original Spectrum interpreter.

```sh
uv run --extra test python -m unittest discover -s tests -v
```

## Plan Master 128 resource placement

`master128_memory.py` models the initial MODE 132 profile and maps DDB extents
from the low end of usable sideways RAM and graphics extents from the high end.
It accounts for the OSBYTE `&44` RAM mask, OSBYTE `&45` pseudo-data mask, the
language ROM, and an operator-supplied mask for other live software. It does
not access the target machine's memory.

```python
from tools.master128_memory import plan_assets, usable_banks

banks = usable_banks(ram_mask=0x0F, pseudo_data_mask=0, language_rom=12)
layout = plan_assets(ddb_size=13966, graphics_size=8192, banks=banks)
for extent in layout.ddb:
    print("DDB", extent.file_offset, extent.bank, hex(extent.bank_address), extent.length)
for extent in layout.graphics:
    print("BDG", extent.file_offset, extent.bank, hex(extent.bank_address), extent.length)
```

## Inspect a raw DDB

```sh
python3 -m tools.daad_ddb path/to/game.DDB
```

This validates the DDB header, reports its machine/language and table pointers,
and converts target absolute addresses to file-relative offsets. The
`--location N` option also prints one location's expanded text bytes and
connection list; `--objects` reports object vocabulary aliases and initial
positions; `--message N` and `--system-message N` inspect those text records.
The `BankedFileReader` API performs reads across non-contiguous bank extents;
see [`docs/daad-ddb-reader.md`](../docs/daad-ddb-reader.md) for the supported
records and current limitations.

## Build the direct DROPALL hardware test

```sh
python3 tools/master128_dropall_test.py
```

This writes `generated-artifacts/DROPALL.DDB`, a self-checking, three-page
database that calls DROPALL directly, without a graphics file or DOALL loop.
See the [Master test instructions](../docs/master128-dropall-test.md) for
disc filenames, expected results and verification.

## Build the AUTOG/AUTOD hardware test

```sh
python3 tools/master128_auto_test.py
```

This writes `generated-artifacts/AUTOACT.DDB`, a five-page, ten-case
database using real parser input and the actual automatic actions.
See the [Master test instructions](../docs/master128-auto-test.md) for
the command sequence, expected response markers and state checks.

## Build the PRINT hardware test

```sh
python3 tools/master128_print_test.py
```

This writes `generated-artifacts/PRNTEST.DDB`, a two-page test with
expected/actual numbers, indirect PRINT and Flag 255. No typing or graphics
file is required. See the [Master instructions](../docs/master128-print-test.md)
for the visual comparisons and automatic state checks.
