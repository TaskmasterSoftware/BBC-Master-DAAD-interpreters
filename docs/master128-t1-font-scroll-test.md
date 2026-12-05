# T1 pictures and game-font scrolling: physical Master test

This is a standalone diagnostic, NOT a patched Maroland game. The supplied
Maroland 1 database has no PICTURE or DISPLAY commands, so adding T1 graphics
to it cannot exercise picture output.

## Run

Copy `DAADRUN`, `T1DB` and `T1GR` from this ZIP's root into a separate test
directory alongside your working tokenized `LOADER`. Enter **T1** at its
game-name prompt. This pair needs three free 16 KB sideways-RAM banks;
preserve your normal safe bank-exclusion settings.

The included LOADER.bas is a corrected BASIC IV text listing. Import/type it
if needed; renaming it does not create a tokenized BASIC program.

## What should happen

1. Filled T1 picture **10** appears in the upper part of the screen, with a
   caption below. Wait until drawing finishes.
2. Press a key to start printing 24 numbered text lines. Press a key at any
   `More` prompt. Text should use the T1 game font and scroll only in the
   lower window. **The picture above must remain intact.**
3. At `SCROLL DONE`, inspect the result, then press a key.
4. Repeat for filled T1 picture **21**, including shades.
5. The last key returns to BASIC, where the standard BBC font should return.

Please report both pictures, lower-window scrolling, whether either picture
was damaged, and font restoration at BASIC. If drawing fails, note the
picture number and any error text; a missing picture is not a pass.

The package uses the same confirmed Spanish DAADRUN as the prior font test
and the same complete T1 graphics/shared CPC font as the Maroland test pair.
All 20 pictures remain in T1GR; the diagnostic deliberately selects two.
The DDB explicitly executes PICTURE and DISPLAY before scrolling.

This is controlled diagnostic coverage, not proof of a complete picture
game's integration or of all MOS versions.

## Recorded hardware result

On 2026-12-03 the operator reported **“Works perfectly”** and supplied two
photographs. Both show the picture intact above scrolled text lines 12–24
and the SCROLL DONE marker. This is an **operator-reported pass** of the
requested diagnostic, with photographs supporting both pictures and scrolling.
See [the full evidence and its limits](master128-game-font-hardware-check.md).

Recreate with:

```
python -m tools.package_maroland_font_check --picture-check
```
