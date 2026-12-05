# Original CPC graphics: BBC BDG v2 conversion

**Current version:** [BDG v2.0](daad-bbc-vector-format-v2.0.md). Both interpreter
builds and reference tools now use native 320×256 pixel coordinates. Rebuild
old v1 graphics; there is no compatibility decoder. Historical hardware
confirmations described below are not confirmations of the new v2 build.

## Results

The supplied T1G and T2G binaries are DAAD CPC graphics databases with valid
128-byte AMSDOS headers. They are not raw CPC screen dumps.

| Source | Location pictures | Shared source routines | Full BDG | Outline-only BDG |
| --- | ---: | ---: | ---: | ---: |
| T1G | 20 | 40 | 30,264 bytes | Regenerate with `--outlines-only` |
| T2G | 17 | 40 | 20,093 bytes | Regenerate with `--outlines-only` |

The output preserves location-picture numbers. Shared drawing routines are
expanded into their callers, including scale, mirror and cursor handling.
Consequently the BBC files are larger than the originals. These are testing
assets, not a space-optimized production port.

**Filled versions now have a separate native test package.** Conversion is
still experimental: native/BDG pixel agreement is not proof of visual
equivalence to the CPC. Fill seeds must retain their displacement from the CPC cursor:
independently rounding the absolute cursor and seed can collapse a one-pixel
offset to zero. That put seeds on contour pixels and caused T2G picture 10's
large apparent fill leak. The converter now scales fill offsets independently
and preserves the CPC cursor across FILL/SHADE. The original CPC interpreter
also clears its half-pixel cursor bits after a subroutine call, so the converted
cursor is resynchronized at that return point.

Use the source renderer below to compare a CPC picture directly with the BDG
preview. T2G picture 10 is a useful regression case; remaining pixel
differences can reflect source rasterization and shade-pattern alignment.
The former 256-column quantization is gone. The source renderer is a visual reference, not a
cycle-accurate CPC emulator.

The former native renderer exhausted its 250-point tables on T2G picture 2.
It now tracks horizontal spans instead: solid fills recycle completed work,
while shades retain visited spans even where the pattern leaves source-colour
pixels unchanged. The shared buffer holds 512 spans, using 2,560 bytes instead
of a second framebuffer. The drawstring cursor is preserved across fills.
Glyph 255 is supported as a shade rather than mistaken for solid fill.
Both language builds retain the 16 KiB code/table ceiling and the protected
growth, loader and font areas. Graphics/I/O workspace is budgeted at 3 KiB.

**The corrected outline-only versions remain useful as a diagnostic.** They
deliberately omit FILL and SHADE, and change black contour strokes to pen 1 so
they remain visible without the removed coloured backgrounds. They are a
diagnostic view, not the original artwork's final colours.

The first hardware test of the original outline pack showed an outline rectangle
being erased to black. That report revealed both the invisible-black-contour
conversion problem and native drawing errors: the 512-byte X lookup table was
indexed as one page, X-to-PLOT conversion lost carries, and single pixels were
emitted as MOS PLOT 0 (relative MOVE) rather than PLOT 69 (absolute foreground
point). The former CPU stub incorrectly treated PLOT 0 as a point and the viewer
test checked completion, not visible output.

These problems have been corrected. All 37 outline pictures now match the host
renderer pixel-for-pixel when executed separately in both English and Spanish
CPU builds. The user confirmed the corrected outline package works on their
test system. This does not confirm filled/shaded output on physical hardware.

## Try the filled versions

Download `CPC-BBC-filled-fix.zip` and follow
[`cpc-filled-test-pack.md`](cpc-filled-test-pack.md). Replace **both** `DAADRUN`
and the graphics files; the older runtime still has the small point-table limit.
Use the stems `T1` and `T2` with the existing loader.
The package includes labelled, filled BDG previews for comparison.

All 37 filled scenes match the BDG software renderer pixel-for-pixel when
executed separately in both the English and Spanish native CPU builds.
Its MOS graphics calls are emulated by the test harness, not by a complete
Master ROM. The user confirmed that the filled scenes on their Master look
like the Amstrad originals. Arbitrarily complicated shades can exceed the
bounded 512-span history and report `BAD DDB DATA`; this is tested explicitly.

The normal regression run checks two representative real scenes plus focused
solid/shade edge cases in both language profiles. The 74-render exhaustive
comparison is intentionally opt-in because interpreted 6502 pixel-by-pixel
fills take several minutes:

```sh
DAAD_FULL_FILLED_GRAPHICS_TESTS=1 \
  python -m unittest tests.test_master128_filled_graphics
```

## Try the outline versions first

Replace **both** the runtime and outline BDGs. The corrected download contains
the English runtime already named `DAADRUN`. Keep your tokenized `LOADER`.
Copy these files to the BBC disk under short DFS names, without extensions:

| Download | BBC filename |
| --- | --- |
| `DAADRUN` | `DAADRUN` |
| `T1DB` | `T1DB` |
| `T1GR` | `T1GR` |
| `T2DB` | `T2DB` |
| `T2GR` | `T2GR` |

Run `CHAIN "LOADER"` and enter `T1`; it opens `T1DB` and `T1GR`. Press a key
to advance through the pictures; the key after the last picture returns to
BASIC. The displayed picture number identifies a problematic scene. Repeat
with `T2`.

The loader replaces contents of eligible sideways-RAM banks, just as in normal
testing; retain the existing safe bank-exclusion setup.

Do not mix in the original experimental filled BDGs: the new filled package
includes subsequent converter fixes as well as the new runtime.

## Conversion rules and limitations

- CPC firmware colours are reduced to the nearest of BBC's eight physical
  colours, with equal-distance medium-component ties rounded upward. Each
  picture still has four logical pens; some can map to the same physical
  colour. Exact CPC colours are not possible on this BBC target, and the
  BBC palette's ideal RGB preview cannot reproduce CPC monitor phosphors or
  CRT appearance.
- The 320×184 source viewport is top-aligned in the 320×256 BBC display.
  Source character-window origins and sizes are retained. The extra 72 rows
  are below the source canvas, rather than stretching the artwork vertically.
- All 320 source pixel columns are preserved. Original half-pixel positions
  are rounded down only at final physical endpoints. Relative offsets use
  packed signed nine-bit values (−256..255); longer lines are split.
- The supplied 6×8 BBC font is the ordinary text font. The source 8×8 font
  remains the picture/shading font.
- All used source shade glyphs have matching CPC bitplanes and can be
  represented by BDG's monochrome patterns. Shade background pens are
  preserved. Multicolour shade glyphs fail explicitly rather than being
  silently reduced.
- CPC TEXT and BLOCK are now supported, using the original interpreter's
  firmware-call behavior. TEXT has an arbitrary pixel anchor and preserves
  the drawing cursor. BLOCK decodes the stored CPC screen address, byte
  width and scanline height; it preserves the already-rounded source box.
  Neither command occurs in T1/T2, so synthetic conversion/native fixtures
  and original-Z80 handler tests cover them.
- CPC FILL is implemented by a directional scanline routine in the original
  interpreter (`&1AE8`–`&1C8D`), rather than the BDG host renderer's general
  flood-fill work list. The source reference draws on the native 320×184
  surface and walks horizontal runs across adjacent rows. Compare fills as
  pixels; successful BDG validation alone cannot establish visual agreement.

## Why the original interpreter was checked

The user supplied both DAAD Builder guides:

- `attached_assets/daad-drawstring-vector-file-formats_1796075277813.txt`
- `attached_assets/Pasted-DAAD-BUILDER-DRAWSTRING-CONVERSION-GUIDE-ZX-Spectru-179_1796294375060.txt`

They explain the wrappers, tables, conversion model and limitations well, but
describe Builder exports rather than every original encoding. In the attached
English CPC interpreter (AMSDOS load address `&0840`):

- `&188E` dispatches commands using opcode bits 3:1.
- `&18B2` also handles paper selection, including the `&11` seen in T2G.
- `&18F4` temporarily positions the graphics cursor for GRA WR CHAR and
  restores it afterwards.
- `&1961` indexes the stream-pointer table directly by the stored GOSUB byte:
  **zero-based**, unlike the guide's one-based statement.
- `&19DF` uses additional SHADE opcode bits to select its background pen.
- `&1A41` passes BLOCK's stored address and extents directly to SCR FILL BOX.
- `&18E4` clears half-pixel cursor bits when returning from a drawing call.
- `&1AE8`–`&1C8D` implement CPC's directional scanline fill over the native
  screen surface, rather than calling the BDG renderer's flood-fill routine.

The actual original suffix ends with count, `0,0`; the Builder guide describes
count, `1,0`. Both versions are accepted after validating section boundaries.
No unrecognised byte is copied into a BDG stream.

## Reproduce

```sh
python3 -m tools.cpc_to_bdg attached_assets/T1G_1796293897843.BIN \
  generated-artifacts/T1G.BDG \
  --font attached_assets/0_AD8x6_1796108878688.CHR \
  --font-cell-width 6 \
  --viewer generated-artifacts/T1VIEW.DDB

python3 -m tools.cpc_to_bdg attached_assets/T1G_1796293897843.BIN \
  generated-artifacts/T1LINE.BDG \
  --font attached_assets/0_AD8x6_1796108878688.CHR --font-cell-width 6 \
  --outlines-only
```

Use the T2G source and T2 output names for the second database. Add `--force`
only when replacing existing output files intentionally.

Checks:

```sh
python3 -m unittest tests.test_cpc_to_bdg tests.test_bdg tests.test_bdg_render
python3 -m unittest tests.test_cpc_graphics_native
python3 -m unittest tests.test_master128_filled_graphics
python3 -m tools.bdg validate generated-artifacts/T1G.BDG
python3 -m tools.bdg render generated-artifacts/T1G.BDG \
  generated-artifacts/T1-picture10.png --picture 10

python3 -m tools.cpc_source_render attached_assets/T2G_1796293897842.BIN \
  generated-artifacts/T2-source10.png --picture 10 \
  --compare-bdg generated-artifacts/T2G.BDG \
  --diff generated-artifacts/T2-diff10.png
```
