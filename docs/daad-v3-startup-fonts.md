# V3 startup fonts and minimal support data

## Answer

**The supplied Spectrum, CPC and C64 V3 interpreters still require resident
font/support data even when there are no pictures.** It is not a universal
standalone "blank graphics file" opened by the interpreter at startup:

| Target | Packaging input | What is present when the interpreter starts |
| --- | --- | --- |
| Spectrum 128K | `DAAD.SDG`, plus the selected charset | A minimal graphics/support block, font, pointers and defaults in bank 0 |
| Amstrad CPC | `BLANK.GRA`, plus the selected charset | The support block and font appended to the combined game binary, then relocated |
| Commodore 64 | `APART1` template, patched with the selected charset | A font/support PRG loaded separately before the interpreter |

These support assets are distinct from the numbered raster picture files and
XMessage data. A pictureless game can omit raster pictures, but not simply
discard its font/support initialization.

## Evidence and limits

- The six English/Spanish interpreter images are the pinned uploads identified
  in `tests/test_daad_v3_originals.py`.
- `tests/test_daad_v3_startup_fonts.py` executes original startup instructions
  and font-address calculations. ROM/firmware calls are stubbed; these are not
  complete tape/disk boots or physical-machine tests.
- The uploaded `DAAD.SDG` and `BLANK.GRA` templates establish their byte layouts.
- Current upstream build scripts and packaging-tool source explain how the
  files are assembled. These are corroboration, **not proof that the current
  scripts are the exact release matching the uploaded binaries**.
- The separate MSX2 rewrite is not covered by this investigation.

No BBC V2+ runtime or assets were changed.

## Spectrum 128K

In both supplied language builds, startup reads support pointers from the top
of bank-0 RAM and uses them to initialize interpreter state:

- English startup is at `7D5B`; Spanish startup is at `7E2E`.
- The pointer at `FFF3` is installed in a support-table accessor.
- The pointer at `FFF9` supplies the initial display settings.
- The glyph renderer reads the font pointer at `FFF7`, then calculates
  `font_base + character_code × 8`. Probes check codes 32, 65, 164 and 255 in
  both languages. This is a complete charset dependency, not a special
  Spanish-glyph path.

The uploaded minimal SDG is 2,089 bytes: 13 header bytes, 2,048 font bytes and
28 trailing support bytes. Loaded at `F7D7`, it ends at `FFFF`; its font begins
at `F7E4`, matching its `FFF7` pointer.

The upstream `ZX128K.BAT` patches the selected charset into `DAAD.SDG` and
passes that block to `daadmaker`. The packager emits it into the tape image,
along with any prepended raster directory. The interpreter consumes its
resident bytes, rather than opening a font file during startup.

An important distinction: the upstream `daadmaker` command can accept **no SDG
argument**, but then it creates an `EmptyGraphics` SDG internally. Omitting the
input file is therefore possible in that tool; omitting the resulting resident
font/support block is not equivalent. The tool also supports replacing its
font from a supplied CHR file.

## Amstrad CPC

Startup relocates the appended graphics/support block towards `A600`, using the
length patched into the interpreter header. For the supplied minimal GRA
payload, its 2,096 bytes occupy `9DD0–A5FF`; the 2,048-byte custom font occupies
`9E00–A5FF`.

Both language builds preserve that font across firmware reinitialization:

1. Save `9E00–A5FF` into the workspace at `0040–083F`.
2. Initialize firmware/program state.
3. On reset, initialize the text system and call `TXT SET M TABLE` (`BBAB`)
   with `DE=0`, `HL=9E00`.
4. Restore the saved custom font over the initialized matrix table.
5. Normal text output eventually calls firmware `TXT WR CHAR` (`BB5D`).

The CPU probes simulate the firmware overwriting the matrix table and confirm
that the original code restores every custom font byte in both languages.

The upstream `CPC664.BAT` calls `MCRF` with the interpreter, DDB, `BLANK.GRA`
and selected 8×8 charset. `MCRF` requires the graphics-file argument, strips its
AMSDOS wrapper, appends its payload, patches the custom font at payload offset
48 and writes the graphics length into the combined program.

Thus **the build needs the minimal GRA input, but the released game does not
need a separate `BLANK.GRA` disk file**. Its contents are already in the
combined game binary. Numbered `.CPC` pictures are separate disk resources.

## Commodore 64

Both supplied startup routines initialize screen/interrupt state and jump to
the reset loop without opening a font file. The actual glyph routine reads
its base pointer from `CBF7/CBF8` and adds `character_code × 8`. The probes check
both startup paths and the same representative low/high character codes.

The upstream `APART1` template supplies that pointer and font:

- PRG load address: `C3CE`.
- Font begins at `C3DC` and occupies 2,048 bytes through `CBDB`.
- Support data continues through `CBFF`.
- The font-base word at `CBF7` contains `C3DC`.
- The palette/defaults pointer at `CBF9` refers to the support trailer.

`C64.BAT` replaces the template's font bytes with the selected charset and
writes the result to disk as `APART1`. The upstream disk-template loader loads
`APART1`, increments its filename to load `BPART1` (the DDB), then loads
`EDI`/`SDI` and starts the interpreter.

So C64 does not use the CPC's `BLANK.GRA` filename, but it **does still load a
minimal font/support file**. Its numbered raster picture files do not replace
`APART1`.

## Missing files and BBC implications

The traced interpreter paths assume that the loader/packager has already put
valid support data in RAM. The font-address calculations do not select a ROM
font when a support pointer is missing. Removing these bytes is therefore not
a supported text-only configuration.

This investigation does not establish every original loader's missing-file
error message or retry policy: those require complete original-machine boots.
It establishes the resident-data dependency and how the upstream tools meet
it.

### Agreed BBC V3 font contract

BBC V3 uses a required standalone `FONT` file rather than a blank graphics
database. The user approved this separation to simplify game packaging.

- The file is exactly 2,048 raw bytes: 256 glyphs, eight bitmap rows per glyph,
  in character-code order.
- It contains no graphics header or load-address prefix. Developers can
  supply their own font using this layout.
- The V3 loader validates its size and loads it into the active-font area.
  Missing or incorrectly sized files are explicit loading errors, not a
  silent substitution of the BBC font.
- Retain the existing use of the game font for game text and typed input,
  and DAAD selection between the lower and upper 128-slot character sets.
  Control meanings in message streams do not remove glyphs from the file.
- The interpreter initializes its own pointers and startup defaults.
- Raster assets carry picture-specific palettes, dimensions, placement and
  directory information; these do not belong in `FONT`.
- A text-only V3 game requires its font but no blank graphics file or dummy
  picture records.

This format is implemented by the separate BBC V3 text-only build and loader.
The existing V2+ loader and BDG format remain unchanged.

## Reproduce the checks

```sh
python -m unittest tests.test_daad_v3_originals tests.test_daad_v3_raster \
    tests.test_daad_v3_startup_fonts -v
```

## Supporting source

Upstream snapshots inspected for this investigation:

- [Spectrum packaging script](https://github.com/Utodev/DAAD-Ready/blob/3ed0d7a8275f68bce368476bf5435b9851447208/ZX128K.BAT)
- [CPC packaging script](https://github.com/Utodev/DAAD-Ready/blob/3ed0d7a8275f68bce368476bf5435b9851447208/CPC664.BAT)
- [C64 packaging script](https://github.com/Utodev/DAAD-Ready/blob/3ed0d7a8275f68bce368476bf5435b9851447208/C64.BAT)
- [CPC MCRF source](https://github.com/Utodev/DRC/blob/71df4e54b7db39b5e7ceeb3b7e5d7dea1cebda95/src/mcrf.pas)
- [Spectrum daadmaker source](https://github.com/Utodev/DRC/blob/71df4e54b7db39b5e7ceeb3b7e5d7dea1cebda95/src/daadmaker.pas)
- [C64 font/support template](https://github.com/Utodev/DAAD-Ready/blob/3ed0d7a8275f68bce368476bf5435b9851447208/ASSETS/C64/apart1.prg)
- [C64 disk/loader template](https://github.com/Utodev/DAAD-Ready/blob/3ed0d7a8275f68bce368476bf5435b9851447208/ASSETS/C64/C64_EN.D64)
- [CPC firmware TXT SET M TABLE contract](https://github.com/Bread80/Soft968-Amstrad-Firmware-Manual/blob/main/md/TXT_SET_M_TABLE.md)
