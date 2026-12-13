# Using the interpreters

For the newly supplied Spectrum disk imports, see the
[per-game extraction and emulator results](spectrum-database-tests.md).
Those files are source-stripped experiments, not verified playable ports.
Current builds now implement [SAVE/LOAD opt](daad-save-load-options.md);
the report retains earlier startup evidence and other platform dependencies.

## Saving and loading on tape or disc

All database versions and both languages consume `SAVE opt` / `LOAD opt`:
`0` asks which device, `1` selects cassette, `2` selects DFS disc.
For the question, type the first letter of your game's tape/disc response
(SM54/55), then Return. Forced options skip only that question, not the filename.
The filename prompt/error use game messages SM60/59. An empty filename still
means `DAADSAV`; otherwise use 1–7 letters/digits. The selected filing system
remains active after the operation. In an emulator, enable cassette recording
or playback for tape operations; follow MOS's Record/Return prompts.

Use the matching current loader with newly built interpreters: the executable
size limit is now `&4200` rather than `&4000`, without increasing the overall
resident allocation or using the loader/font reserves.

## Machine and memory

Use a BBC Master 128 or compatible Master emulator with the required MOS,
shadow screen and usable sideways RAM. The separate BBC B+ 128 port uses its
own lower-memory layout and ordinary MODE 1 main screen; it does not use
Master-only shadow-memory controls. Verification is currently emulator-based;
these notes do not claim physical-machine confirmation.

The loader detects available resource banks and excludes unsuitable ones.
The current game's DDB, graphics and optional XMessages must fit the detected
resource capacity. It fails explicitly if they do not fit; it does not
silently switch to streaming assets from disk.

Only the current part of a multipart game is loaded. A typical current-part
database budget discussed during development is about 29–30 KB; that is an
example, not a reserved or guaranteed graphics/message allocation.

## Choose the matching loader and binary

| Build | BASIC source listing |
| --- | --- |
| V2+ | `src/master128/master128_asset_loader.bas` |
| V3 text | `src/master128/master128_v3_text_loader.bas` |
| V3 raster | `src/master128/master128_v3_raster_loader.bas` |
| B+ 128 V2+/V3 | `src/master128/bplus128_asset_loader.bas` |

Build the required language/profile, then put its binary on the DFS disk
as `DAADRUN`. Do not mix a V2+ loader with a V3 runtime/resource layout.

The `.bas` sources are **plain numbered text**, not tokenized BASIC files.
Either import/enter the listing in BASIC and `SAVE "LOADER"` to make a tokenized
program, or make a CR-separated text file named `LOADER` and use:

```text
*EXEC LOADER
RUN
```

For a tokenized program use `CHAIN "LOADER"` instead. Renaming ASCII text
to `.bas` or `LOADER` does not tokenize it.

The generated V2+ and V3 base SSDs include tokenized loaders and use
`CHAIN "LOADER"` from `!BOOT`, so users do not see the BASIC source listing.

### BBC B+ 128

Build all six B+ 128 language/runtime variants and their memory maps:

```sh
make -C src/master128 bplus128-profiles
```

The six `bplus128_interpreter_*.bin` code images each fit one 16 KiB sideways
RAM bank. Use the matching `_lowram.bin` and `_entry.bin` companions from the
same profile; on DFS disks name them `DAADLOW` and `DAADENT`, alongside
`DAADRUN`. Build a bootable B+ disk template with:

```sh
make -C src/master128 base-bplus-disk
```

The template is written to `generated-artifacts/bplus128-base-disk/`. Its
loader runs in MODE 7 at `PAGE=&3000`, leaving the low runtime area, font slot,
launcher and map free. It prompts for V2+, V3 text or V3 raster, then detects
available SWR banks, reserves one for `DAADRUN`, loads DDB/assets into the rest
and verifies every direct bank write. V3 profiles require the raw 2,048-byte
`FONT`; optional per-game `FN` overrides it. V2+ requires its BDG file.

The B+ runtime uses `&0E00-&20FF` for entry/workspace, `&2100-&23FD` for
low-memory code/tables, `&23FE-&23FF` for current/resident bank IDs,
`&2400-&2BFF` for the V3 font, and `&3000-&7FFF` for the MODE 1 screen.
One of four 16 KiB SWR banks holds the interpreter, leaving at most 48 KiB for
combined DDB, graphics and XMessages. If fewer banks are free or the combined
assets exceed that capacity, the loader stops with an error. B+ V3 raster
supports MODE 1 pictures only; it reports and rejects MODE 2 split pictures.
The DDB and graphics formats are unchanged. Set the BBC machine ID to 9 and
submachine ID to 2 for B+ 128 databases.

Put the game files in the DFS root directory (`$`) on drive 0; the loaders
scan that catalogue. A catalogue entry such as `S.DAADRUN` is in directory
`S`, so move it to `$` for automatic discovery.

## Game filenames

The Master loaders scan the DFS root directory on drive 0 for database files
ending in `DB`. They derive each **1–5-character stem** and check the
profile-specific companion files. A single valid game starts automatically.
If the disk has several valid games, the loader displays them alphabetically
and asks for a number. Orphan files without a matching database do not create
menu entries.

The B+ loader also scans the root directory for `DB` files, but lists database
stems before checking their profile-specific companions. If a selected game is
missing a required file, it stops with a clear error instead of silently
skipping that game.

For stem `GAME`:

| Filename | V2+ | V3 text | V3 raster |
| --- | --- | --- | --- |
| `DAADRUN` | Required selected V2+ language build | Required selected V3 text build | Required selected V3 raster build |
| `GAMEDB` | Required DDB | Required DDB | Required DDB |
| `GAMEGR` | Required BBC BDG v2 file, including font | Not used | Optional B3R1 raster pack |
| `FONT` | Font comes from BDG instead | Required fallback font | Required fallback font |
| `GAMEFN` | Not used | Optional per-game override | Optional per-game override |
| `GAMEXM` | Not supported | Optional, needed by games using XMES | Optional, needed by games using XMES |

For multipart games, stems such as `MARO1` and `MARO2` are discovered from
`MARO1DB` and `MARO2DB`, then select the corresponding `GR`, `FN`, and `XM`
companions as supported by the build.

### Fonts

V3 `FONT` must always be present and exactly **2,048 raw bytes**: 256 glyphs × 8 bytes, one
8×8 bitmap per character, without a file-format header. The game font is used
for game text and typed-command echo, including selectable character sets.
An optional `<stem>FN` file overrides `FONT` for that game and must also be
exactly 2,048 bytes. The shared `FONT` remains mandatory as the package fallback;
an invalid override is reported as an error rather than ignored. A V3 text-only
game does not need a blank graphics file just to carry its font.

V2+ instead requires the font/support data in its BDG graphics package,
including for a text-only game.

## Bootable base SSDs

Generate the blank 80-track single-sided disk images with:

```sh
make -C src/master128 base-disks
```

The images are written under `generated-artifacts/master128-base-disks/`.
Both use DFS's EXEC boot option. On a packaged disk, **SHIFT+BREAK** starts
`!BOOT`, which selects BASIC, sets `PAGE=&0E00`, and chains the tokenized
`LOADER`; users do not see the BASIC source listing.

The V2+ base image contains the V2+ loader; the V3 base contains the V3 raster
loader. The output directory also has tokenized loader files in `loaders/v2plus/`,
`loaders/v3text/`, and `loaders/v3raster/`. For a V3 text-only interpreter,
replace root `LOADER` with `loaders/v3text/LOADER`. The packager must install
the matching `DAADRUN` and game files in the DFS root. The templates contain
no interpreter or game assets.

## Graphics and sound

- **V2+:** use BBC [BDG version 2](daad-bbc-vector-format-v2.0.md), not raw
  CPC/Spectrum/C64 graphics. [CPC conversion](cpc-graphics-conversion.md)
  is available as source; original artwork is not included.
- **V3 MODE 1:** B3R1 uses 320-pixel-wide native MODE 1 screen geometry and
  four palette colours. Pictures may be smaller and positioned/clipped by
  the game window. `GFX 0 15` selects the full MODE 1 path.
- **V3 split MODE 2:** `GFX 2 15` selects a 160-pixel-wide MODE 2 picture
  band occupying the upper 96 screen rows, followed by an eight-pixel separator
  and MODE 1 text. The game controls the windows: use Window 0 at text-cell
  row 0, column 0, height 12, width 40, and a separate text window from row 13.
  Palette records have 16 logical entries selected from eight solid BBC
  colours; MODE 1 text has its own four-colour palette. Designers are
  responsible for windows placed across the split.

For graphics-tool authors, the standalone
[B3R1 import/export specification](daad-v3-graphics-interoperability.md)
covers both modes, revisions and codecs with complete worked files.
See also [B3R1 sizing/loading notes](daad-v3-bbc-raster-format-v1.md) and
[MODE 2](master128-v3-mode2.md). The accepted split-boundary palette limitation,
especially during scrolling, still applies. A demo's PASSED text confirms
its game flow, not clean rendered pixels at the boundary.

BEEP uses BBC sound. SFX defaults to the BBC-native SOUND/ENVELOPE extension;
foreign sound registers, EXTERN routines and CALL machine code need a BBC
port, not direct reuse from another machine. See
[native extensions](daad-native-extensions.md).

## XMessages

Separate V3 builds support RAM-resident external messages in `<stem>XM`.
The standard text extraction/format and compressor tooling are documented in
[XMES](daad-v3-xmessages.md). XMESSAGE is the newline-adding compiler form,
not a second missing runtime opcode to add to the table.

XMessages share resource RAM with the current DDB and graphics. These builds
do not implement the CPC/C64 disk-on-demand approach or automatic disk swaps
during play.

## Example: make a V3 raster DFS image

Supply your own `my-game/GAMEDB`, `my-game/FONT`, and optional `GAMEGR` /
`GAMEXM`. Build `v3raster-english`, then run this standard-library Python
example from the repository root:

```python
from pathlib import Path
from tools.master128_raster_load_fixture import disc_image

game = Path("my-game")
runtime = Path("generated-artifacts/master128_interpreter_v3raster_english.bin")
loader = Path("src/master128/master128_v3_raster_loader.bas").read_text()
files = {
    "DAADRUN": runtime.read_bytes(),
    "LOADER": ("\r".join(line.lstrip() for line in loader.splitlines()) + "\r").encode(),
    "GAMEDB": (game / "GAMEDB").read_bytes(),
    "FONT": (game / "FONT").read_bytes(),
}
assert len(files["FONT"]) == 2048
for name in ("GAMEGR", "GAMEXM"):
    if (game / name).is_file():
        files[name] = (game / name).read_bytes()
Path("generated-artifacts/GAME.ssd").write_bytes(disc_image(files))
```

Mount `GAME.ssd` in your emulator using DFS, select directory `$` if needed,
type `*EXEC LOADER`, then `RUN`, and enter `GAME`.
This imports existing BBC assets; it does not convert arbitrary original-platform
databases, graphics or machine-code extensions into BBC-compatible files.
