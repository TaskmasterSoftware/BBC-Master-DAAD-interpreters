# BBC Master V3 MODE 2 graphics

**Implementation accepted with a known split-boundary limitation.** The
native renderer, converter and complete 96-row layout are implemented.
Some scrolling frames still show upper-region palette colours in the lower
text near the split. The user accepted closing this work with that issue
documented rather than continuing timing changes. The strict rendered-frame
check still fails; CPU tests and the game-flow PASSED message do not establish
a completely clean split.

The English and Spanish **V3 raster** builds support both B3R1 modes. The
V3 text-only and frozen V2+ vector builds are separate.

## Game configuration

```text
WINDOW 0
WINAT 0 0
WINSIZE 12 40
GFX 2 15
PICTURE 1
DISPLAY 0
WINDOW 1
WINAT 13 0
WINSIZE 19 40
```

The picture band is 160×96, including rows 94 and 95. Pixels 96–103 are a
blank separator outside the picture, not two discarded image rows.
MODE 1 text remains 40 columns with the supplied 8×8 FONT. Window 0's
40×12 grid represents 4×8 MODE 2 pixels per cell; ordinary text cells are
still 8×8 in the lower MODE 1 region. GFX does not rearrange windows.

`GFX 0 15` returns to full MODE 1. Set Window 0 to the desired viewport
again when necessary: GFX does not expand a previous 12-row window.
Mixed packs may contain both modes; PICTURE rejects a mode mismatch without
replacing the previous selection, and DISPLAY never reinterprets old data.
`DISPLAY n` for nonzero n clears the clipped viewport without decoding rows.

MODE 2 has sixteen logical palette entries mapping to eight solid colours.
Its palette does not recolour MODE 1 text. Matching logical background 0 in
both palettes gives a uniform separator. Equal palettes are deduplicated
within each mode. See the [B3R1 specification](daad-v3-bbc-raster-format-v1.md)
for encoding, limits and converter arguments.

## Hardware ownership

The split uses System VIA CA1 for vertical sync and **User VIA Timer 1**
for the lower boundary. It forwards VSYNC and unrelated IRQ sources to MOS.
It never borrows or reprograms the System VIA T1 clock used by MOS.
The User timer has a guard stage: MOS clock-IRQ dispatch is briefly masked
for about two milliseconds around the lower boundary, then any pending tick
is serviced. The hardware clock continues running and no tick is lost.
This prevents a keyboard/sound clock handler already in progress from
delaying the palette change into the first text line.
User VIA T1 is reserved while the split is active; native extensions using
that timer must coordinate with GFX.

The mode-switch helper also updates MOS's ULA-control copy at `&0248`.
Cursor blinking/flash updates therefore retain the currently active mode
instead of occasionally switching the picture back to MODE 1.

GFX 0, normal Process-0 return and error/exit cleanup restore the old IRQ
vector, enables and User VIA configuration/latch. The old user timer restarts
from its latch rather than resuming its previous counter phase.

## Reproducible checks

```sh
uv run --extra test python -m unittest \
  tests.test_master128_mode2 tests.test_daad_v3_bbc_raster \
  tests.test_master128_v3_split_diag tests.test_master128_xmes -q
node tools/check_master128_mode2.mjs
uv run --extra test python -m tools.check_master128_mode2_capture \
  --emulator generated-artifacts/beebem-install/bin/beebem --runs 2
```

The Node check uses the pinned jsbeeb checkout and the unmodified BASIC
loader with real MOS/DFS. It saves the actual asset handoff for the second
emulator; it does not fabricate a replacement loader. jsbeeb's fake video
is **not** the rendered-screen proof.

Build the optional instrumented BeebEm as described in
[the split-emulator guide](master128-v3-split-emulator-check.md).
The probe suppresses host inactive-window freezing and forces every emulated
frame to render. Without the latter, repeated stale host frames can conceal
cursor-blink corruption. CRTC, ULA, VIA and MOS paths remain active.

The game test uses a 30,000-byte DDB, a mixed GR crossing a RAM-bank boundary,
and XMES in later RAM. Its MODE 2 bars use high logical pens 9–14; the first
row is white and the final two rows are yellow. Forty lines scroll below
the picture, followed by two PAUSE 255 waits (510 centiseconds total).
The checks compare all picture pixels, separator and lower-text colours
(excluding only pixels genuinely inverted by the emulator's cursor overlay),
then verify full MODE 1 return and interrupt cleanup. Both languages are
tested in fresh emulator launches. No physical-machine result is claimed.
The rendered check currently fails before a successful results report is
written; its failure must not be suppressed or treated as a passing run.

## Test package

```sh
uv run --extra test python -m tools.build_master128_mode2_package
```

This produces `generated-artifacts/master128-v3-mode2-test.zip`, containing
English/Spanish disks and loose files, FONT, loaders, mixed graphics, XMES,
source PNGs, converter and format documentation. Mount the appropriate
`test.ssd`, enter `*EXEC LOADER`, then `RUN`, and choose game name `M2`.
