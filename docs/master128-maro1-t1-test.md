# Maroland 1 with T1 graphics: Master hardware test

**Hardware result:** the operator confirmed perfect font rendering at a
decent speed, but no pictures appeared. Process inspection confirmed this
Maroland database contains no PICTURE/DISPLAY commands. Use the separate
T1 picture/scroll diagnostic for pictures; this package cannot establish
that check merely by supplying GR data.

This is the original Spanish Maroland 1 database paired with all 20 converted,
filled T1 pictures. It is a combined test, not a claim that the T1 artwork was
designed for Maroland's story. Picture IDs are unchanged; only locations whose
IDs match the T1 set can display that artwork.

## Copy and run

Use a separate test disk/directory so your existing game files remain safe.
Copy these three files from the ZIP root to the same directory:

- `DAADRUN`: the Spanish interpreter from the supplied font-test package.
- `maro1db`: the unchanged Maroland 1 database.
- `maro1gr`: the complete T1 graphics using its original CPC font for text too.

Keep the names exactly as supplied, without extensions. Retain your working
tokenized `LOADER` if it already asks for a game stem and loads its DB/GR pair.
The included `LOADER.bas` is the corrected BASIC IV **text listing**, not a
tokenized program: import/type it with your normal method if needed. Renaming
the listing to LOADER does not tokenize it.

Run `CHAIN "LOADER"` and enter **`maro1`** in lowercase to match the files.

This pair needs **all four 16 KB sideways-RAM banks** available to the loader.
The loader overwrites eligible unused RAM banks. Preserve your safe bank
exclusions; do not disable protection for banks used by other software.
If fewer than four banks are free, stop rather than bypassing its checks.

## Font and size accommodation

The following figures describe the **historical default shared-font fixture**,
not the optional separate-font compacted variant described below.

The unmodified Maroland DB plus the earlier T1GR total 67,059 bytes, exceeding
the loader's 65,535-byte combined limit. This package removes the separate
ordinary-text font and uses the original T1 CPC font for both game text and
picture text/shading instead. All 20 picture streams, IDs, windows, palettes,
and the original picture/shading font are preserved.

The resulting DB/GR pair is **64,999 bytes**. The runtime and game database
are unchanged. This is not the FONTGR no-picture placeholder.

## Checks to report

1. Confirm the game loads and its Spanish text uses the T1 font.
2. Advance through the introduction and play normally. Wait for each picture
   to finish; filled/shaded rendering can take time.
3. Where a picture appears, check that it is intact and remains intact while
   the text window below it scrolls. Type `MIRAR` repeatedly if needed to
   produce enough text. Note the location and commands used.
4. Check input echo, DELETE and the flashing cursor with this font.
5. Quit with `FIN`, follow the game's Spanish S/N prompts, and decline another
   game to return to BASIC. Check that the standard BBC font is restored.

If no picture appears, report that separately; it is not a graphics pass.
If the game's text window covers the picture, report its behavior rather
than assuming it is a font fault. Do not patch the game to manufacture a pass.

T1 picture IDs: 10, 11, 15, 16, 17, 19, 21, 22, 24, 25, 26, 27, 28, 29,
30, 31, 32, 33, 34, 35.

`MANIFEST.json` contains payload sizes and SHA-256 checksums. Archive and data
validation are development checks, not physical MOS verification of this pair.

## Recreate the ZIP

From the repository root, with the supplied corrected font-test ZIP present:

```
python -m tools.package_maroland_font_check
```

## Retain a separately selected game font

For a new variant that keeps the selected ordinary-text font **and** T1's
original picture/shading font, request lossless compaction explicitly:

```
python -m tools.package_maroland_font_check \
  --font attached_assets/0_AD8x8_1796108909879.CHR \
  --compact --banks 4 \
  --output generated-artifacts/maro1-separate-fonts.zip
```

With this supplied font and the full T1 artwork, the GR is **28,708 bytes**
instead of 38,571; the unchanged DB is **28,488 bytes**. Their combined
**57,196 bytes** fit with **8,339 bytes** spare under the 65,535-byte limit,
but still require four free banks. Omitting `--compact` while retaining this
separate font fails clearly at 67,059 bytes, before creating an archive.
`--banks 3` also fails; no font is substituted to make either case pass.

Compaction extracts repeated converted command sequences into existing BDG v1
subroutines. It does not change coordinates, glyph bitmaps/IDs, font choices,
picture IDs, palettes, windows, the DDB, or the loader's address format.
Picture command bytes change, but all 20 rendered T1 pictures are pixel-equal
to their uncompressed converted versions in the host renderer. A representative
filled scene is also checked through both native language builds with simulated
MOS services. This is **not** a new physical-Master confirmation of this variant;
the hardware results above apply only to the originally supplied fixture.

Compaction is best-effort, not a guarantee that arbitrary artwork will fit.
It uses available entry IDs and bounded, call-free repeated sequences from
location pictures; existing subroutines and all font descriptors remain intact.
Additional calls must still meet the existing DISPLAY command budget. If no
safe reduction is possible, data remains unchanged and the capacity check
fails when necessary. The manifest identifies font policy, compaction request,
actual payload sizes, bank count, savings, and checksums.

Omitting `--font` deliberately recreates the historical shared-CPC-font fixture;
it is not the way to preserve a separate designer font. No existing downloadable
hardware-test ZIP is replaced by the command above.
