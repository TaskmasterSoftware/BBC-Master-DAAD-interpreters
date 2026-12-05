# Using the interpreters

## Machine and memory

Use a BBC Master 128 or compatible Master emulator with the required MOS,
shadow screen and usable sideways RAM. Verification is currently emulator-based;
these notes do not claim physical-Master confirmation.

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

Keep the files in one DFS directory; the disk-image example below uses `$`.
If a catalogue shows `S.DAADRUN`, that is directory `S`, not part of a
seven-character leaf filename. Select the correct directory or copy all
required files consistently.

## Game filenames

The prompt accepts a **1–5-character stem**. The loader derives the related
filenames, allowing all of them to fit DFS's seven-character leaf-name limit.

For stem `GAME`:

| Filename | V2+ | V3 text | V3 raster |
| --- | --- | --- | --- |
| `DAADRUN` | Required selected V2+ language build | Required selected V3 text build | Required selected V3 raster build |
| `GAMEDB` | Required DDB | Required DDB | Required DDB |
| `GAMEGR` | Required BBC BDG v2 file, including font | Not used | Optional B3R1 raster pack |
| `FONT` | Font comes from BDG instead | Required | Required |
| `GAMEXM` | Not supported | Optional, needed by games using XMES | Optional, needed by games using XMES |

At the prompt enter **`GAME`**, not `GAMEDB`.
For multipart games, stems such as `MARO1` and `MARO2` select `MARO1DB` /
`MARO1GR` / `MARO1XM` or their part-2 equivalents. A V3 disk's standalone
`FONT` is shared by games on that disk; there is no automatic per-stem font name.

### Fonts

V3 `FONT` must be exactly **2,048 raw bytes**: 256 glyphs × 8 bytes, one
8×8 bitmap per character, without a file-format header. The game font is used
for game text and typed-command echo, including selectable character sets.
Missing/wrong-length fonts are load errors. A V3 text-only game does not need
a blank graphics file just to carry its font.

V2+ instead requires the font/support data in its BDG graphics package,
including for a text-only game.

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

See [B3R1](daad-v3-bbc-raster-format-v1.md) and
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
