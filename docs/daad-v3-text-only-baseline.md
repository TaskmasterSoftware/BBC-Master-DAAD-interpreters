# BBC V3 text-only baseline

The V3 text-only interpreter is a separate build of the existing BBC engine.
It retains parsing, gameplay, the supported non-picture CondActs, the English
and Spanish text profiles, and the standalone FONT. It does not link the BDG
vector picture reader, drawing routines, or fill workspace.

## Build and package

```sh
make -C src/master128 v3text-profiles
python3 tools/build_master128_v3_text_package.py
```

The ZIP is written to
`generated-artifacts/master128-v3-text-only-test.zip`. It contains English and
Spanish folders, each with:

- `DAADRUN`: the corresponding V3 text-only runtime
- `V3TSTDB`: a small playable database; enter `GO`
- `FONT`: the supplied raw 2,048-byte font file
- `LOADER`: the BBC BASIC loader source

To run a profile on a BBC Master 128 or emulator, transfer one profile folder's
files into the current disk directory. At the BASIC prompt, enter `*EXEC LOADER`
and then `RUN`. At the game-name prompt enter `V3TST`. The loader reads
`V3TSTDB`, `FONT`, and `DAADRUN`; it verifies the DDB in sideways RAM and loads
the font at `&7800`. The source file is plain numbered BBC BASIC text, intended
for `*EXEC`, not a tokenized BASIC program.

The included game asks for the command `GO`, prints a response, and exercises
both character sets in that response. Its command echo and game text use the
font file. `PICTURE` evaluates false because no pictures are loaded; `DISPLAY`
continues without drawing. Raster loading and XMessages were not part of this
initial baseline. The current text-only build additionally supports optional
[RAM-loaded XMessages](daad-v3-xmessages.md); the original baseline game still
needs no XM file. The separate raster contract is documented in
[BBC V3 raster picture format v1](daad-v3-bbc-raster-format-v1.md); it does not
change this text-only build or the V2+ BDG format.

## Memory comparison

These are linked segment sizes from the current builds. “Resident total”
includes code, tables, and allocated runtime workspaces, but excludes the
separate 4 KiB growth reserve, 1.5 KiB loader reserve, and 2 KiB active-font
area.

| Profile | V2+ code + tables | V3 text-only | Saved | Resident total saved |
|---|---:|---:|---:|---:|
| English | 16,092 B | 11,912 B | 4,180 B | 6,466 B |
| Spanish | 16,308 B | 12,128 B | 4,180 B | 6,466 B |

The V3 text-only builds leave 4,472 bytes of English and 4,256 bytes of Spanish
code/table room below the 16 KiB code ceiling, versus 292 and 76 bytes for V2+.
The I/O workspace drops from 3,037 to 811 bytes because the vector fill spans
are removed; the 512-byte RAMSAVE staging area remains. Total allocated
workspace falls by 2,286 bytes in both language profiles.

## Verification

The emulator tests check both language builds, font installation and glyph
output, typed input echo, the V3 loader's DDB-only startup map, and V2+ loader
regressions. The inline loader launch code is assembled and executed against
mock MOS calls. No physical BBC Master run has been performed.

Reproduce the focused checks:

```sh
make -C src/master128 profiles v3text-profiles
python3 -m unittest tests.test_master128_v3_text_only \
    tests.test_master128_asset_loader -v
```
