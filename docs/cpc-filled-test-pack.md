# Filled CPC graphics test package

This package replaces the earlier outline-only graphics test with filled and
shaded T1G/T2G pictures. Replace the runtime as well as the graphics.

## Files to copy

Keep your existing tokenized `LOADER`. Copy these files onto your BBC disk,
using the short DFS filenames in the right-hand column:

| Package file | BBC filename |
| --- | --- |
| `DAADRUN` | `DAADRUN` |
| `T1DB` | `T1DB` |
| `T1GR` | `T1GR` |
| `T2DB` | `T2DB` |
| `T2GR` | `T2GR` |

The PNG previews and this readme stay on your modern computer.

## Run

1. `CHAIN "LOADER"`
2. Enter `T1`. The loader opens `T1DB` and `T1GR`.
3. Let each picture finish drawing, then press a key for the next picture.
4. The key after the final picture returns to BASIC.
5. Repeat with `T2`.

There are 20 T1G pictures and 17 T2G pictures. Numbers are the original location
IDs, not consecutive slide numbers. If something looks wrong, note the T1G/T2G
set and displayed picture number.

The loader replaces contents of eligible sideways-RAM banks, as in your
earlier tests. Retain the existing safe bank-exclusion settings.

## What changed and what remains experimental

- Solid fills and shades use horizontal spans rather than a small per-pixel
  worklist. Large simple regions, including a whole screen, are supported.
- Shading retains visited-span information even when part of its pattern is
  the source colour. Fills no longer move the drawstring cursor.
- This runtime also contains the corrected outline and pixel-coordinate
  handling. Do not use the old `DAADRUN` with these filled BDGs.
- The previews show the converted BBC four-colour result, not an exact CPC
  reproduction. Coordinate rounding, palette reduction and pattern alignment
  can still differ from the CPC.
- Automated native CPU tests compare all pictures with the BDG software
  renderer in both language builds; the full 74-render comparison is an
  opt-in slow test. The regular regression checks two representative scenes.
  The included `DAADRUN` is English.
  The MOS graphics calls are modelled by the tests; this is not a full ROM
  emulator or physical-Master verification of fills.
- Extremely complex shades can still exhaust the bounded 512-span history.
  They fail with `BAD DDB DATA` rather than silently being accepted.
- Shaded scenes can take longer to draw than outlines. Wait for the picture
  number and key prompt before advancing.
