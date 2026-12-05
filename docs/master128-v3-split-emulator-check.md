# Reproducing BBC V3 split-screen checks

All current project testing is emulator-only. This check retains the emulator's
6502, MOS, VIA, CRTC, Video ULA and scanline framebuffer paths. SDL's dummy
driver replaces only host display output. It does not model an analogue monitor,
confirm physical Master timing. The current production-game check also tests
B3R1 MODE 2 decoding, DAAD clipping and scrolling text.

## Current production-game check

MODE 2 paths are implemented in the English and Spanish V3 raster builds,
and were accepted with a **known boundary limitation**: the full-game pixel
check still catches palette contamination in scrolling text. The user accepted
closing this work without further timing changes. The strict pixel check has
not passed and must continue to report the fault.
Use the [MODE 2 guide](master128-v3-mode2.md) for the current game fixture,
real BASIC loader and capture commands. It retains all 96 picture rows,
reserves pixels 96–103 as a separate separator, and starts text at row 13.
The split uses User VIA T1; the System VIA clock timer is not reprogrammed.
A two-stage User timer briefly defers MOS clock-IRQ dispatch around the
boundary, then services any pending tick. The interval is shorter than a
clock tick, so ticks are not lost.

The instrumentation forces every scanout to render rather than checking stale
host frames. Pixel comparisons exclude only the exact lower-region pixels
inverted by BeebEm's cursor overlay, not arbitrary extra text colours.

The diagnostic timing results later in this document are **historical**.
They describe earlier diagnostic callers, not the current production
two-stage timer or its release criteria.

## Build the probe

Use the BeebEm Unix source at
<https://github.com/stardot/beebem>, commit
`b117643aa2550f7ec8aac1ba9c1ad7207997452b`.
The source and build outputs belong under the ignored `generated-artifacts/`
directory, not in Git. BeebEm remains third-party code; do not redistribute its
ROMs or executable in the diagnostic package.

Build dependencies are a C/C++ compiler, SDL 1.2 (SDL_compat also works),
GTK 2, autoconf, automake, pkg-config and zlib development files.
`tools/beebem_split_probe.patch` contains the instrumentation used for the
recorded result. Apply it to that checkout before building:

```sh
git -C generated-artifacts/beebem apply ../../tools/beebem_split_probe.patch
cd generated-artifacts/beebem
ACLOCAL_PATH="$(pkg-config --variable=pcfiledir gtk+-2.0)/../../share/aclocal:$(pkg-config --variable=pcfiledir sdl)/../../share/aclocal:$(dirname "$(dirname "$(readlink -f "$(command -v pkg-config)")")")/share/aclocal" \
  autoreconf -fi
./configure --prefix="$PWD/../beebem-install" \
  CXXFLAGS='-O2 -fpermissive' \
  CPPFLAGS="$(pkg-config --cflags zlib)" \
  LDFLAGS="$(pkg-config --libs-only-L zlib)"
make -j4
make install
cd ../..
```

On Nix, autoreconf may need `ACLOCAL_PATH` set to the `share/aclocal`
directories containing `gtk-2.0.m4`, `sdl.m4` and `pkg.m4`. Configure the final
prefix before compiling: these old makefiles do not rebuild existing objects
when the embedded data path changes. `make clean` is required in that case.

## Capture and check

```sh
python3 -m tools.master128_v3_split_test
mkdir -p generated-artifacts/beebem-home
HOME="$PWD/generated-artifacts/beebem-home" \
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
SPLIT_IMAGE="$PWD/generated-artifacts/master128_v3_split_diag.bin" \
SPLIT_CAPTURE="$PWD/generated-artifacts/split.ppm" \
timeout 22 generated-artifacts/beebem/src/beebem -Model 3 \
  > generated-artifacts/split.log 2>&1
python3 -m tools.check_beebem_split_capture generated-artifacts/split.log
```

Use a fresh process for each repeat. The probe injects the binary at `&0E00`
after 4,000,000 emulated CPU cycles and calls it from `&0D00` after MOS boot.
It emits ULA writes, a raw PPM framebuffer snapshot after 10,000,000 cycles,
and `PIXELS` counts for each frame between 6,000,000 and 14,000,000 cycles.
This excludes initial mode setup and the final return-to-MODE-129 transition.
It checks frames during the scrolling sequence and the final scrolled display,
not every startup raster. It exits successfully on the diagnostic's return to
the synthetic caller, and fails if it reaches 24,000,000 cycles without returning.
The probe exits without SDL's host-window cleanup, which can loop under the
dummy display driver; emulated program cleanup has already returned by then.

For this geometry the 640-pixel picture occupies framebuffer y=32..127 and
the text y=128..287. Pixel counts cover those regions before host scaling.
`upper_bad` counts colours other than red/black, not changes to the band's
exact pattern. The CPU smoke test checks the exact bitmap pattern separately.
The PPM snapshot has unused margins; the documentation image crops it to the
640×256 active region and doubles rows for legibility without smoothing.

The original build produced red pixels in all 201 measured frames. The fixed
build produced 201 clean measured frames on each of two fresh launches. Both
fixed launches returned at cycle 14,797,924 after starting at cycle 4,003,367.
Emulator MOS ROM SHA-256:
`3ddd234beca13cef755cb7be9dbefe66511b2aec1a30f906ac8b82fdb864bb17`.

## Production handler verification

The production handler is **not** the standalone diagnostic handler.
`tools/master128_production_split_probe.py` builds the ordinary English or
Spanish V3 raster binary and a small synthetic caller at `&0A00`. The caller
uses the runtime's exported install/restore routines and enables its real IRQ;
it does not copy, relocate or replace the IRQ code. The patched emulator loads
the full runtime at its normal `&0E00` address after MOS boot. The caller uses
temporary DFS workspace below `&0D00`; it is an emulator fixture, not a program
to load alongside a game or call from BASIC.

The fixture fills the shadow picture with MODE 2 red, reserves its last two
scanlines as black, prints 30 lines of MODE 1 blue text through MOS's row-12
VDU 28 window, idles for about five seconds, and calls production cleanup.
The runtime's normal MODE 2 record gate is **unchanged**: the fixture sets the
activation flag directly, without claiming B3R1 decoding or DAAD Window 0
clipping is ready.

### Production palette and timer derivation

The former production restore covered ULA entries `0..3,12..15`, which are not
the MODE 1 alias groups. MODE 1's two pixel bits drive ULA address bits 3 and 1;
bits 2 and 0 are aliases. Restoring a complete MODE 2 palette therefore needs
all sixteen entries, grouped as:

| MODE 1 pen | ULA entries |
| --- | --- |
| 0 | 0, 1, 4, 5 |
| 1 | 2, 3, 6, 7 |
| 2 | 8, 9, 12, 13 |
| 3 | 10, 11, 14, 15 |

The restore now writes these groups without the old indexed loop, then selects
MODE 1. Its body takes 128 CPU cycles plus RTS before bus stretching, leaving
room for all aliases to change in the switching interval. Active VSync puts T1
in one-shot mode, so it cannot retrigger later in the frame. Inactive installation
does not change MOS's ACR; final cleanup restores the saved ACR and interrupt
enables/vector.

The production timer is **7,472 VIA ticks**, derived from the diagnostic's
rendered timing anchor, not copied from it. Assembled CPU tests lock these
instruction budgets in both language layouts:

| Path, from IRQ1V entry through the indicated store | Diagnostic CPU cycles | Production CPU cycles | Extra cycles |
| --- | --- | --- | --- |
| VSync through T1 high-byte load/start | 51 | 685 | 634 |
| T1 through the final MODE 1 ULA control write | 41 | 188 | 147 |

The production paths add 781 CPU cycles, rounded up to 391 one-MHz VIA ticks.
Subtract those from 7,872, reserve four more VIA ticks for the additional
ACR/stale-T1 accesses and bus phasing, then round earlier to a 16-tick boundary:
`(7872 - 391 - 4) & 0xFFF0 = 7472`.
That calculation is an initial timing budget; the rendered frames below, not
the arithmetic alone, establish that it works in this emulator setup. MOS
interrupt latency still varies. The separator is mandatory: its two scanlines
must be zero-filled with upper pen 0 set to physical black. This is not an
exact physical Master calibration or permission to display arbitrary data in
the separator.

### Reproduce the production runs

Build BeebEm with the updated patch above, then run:

```sh
python3 -m unittest tests.test_master128_v3_split_diag tests.test_beebem_split_capture
python3 -m tools.master128_production_split_probe \
  --emulator generated-artifacts/beebem/src/beebem --language english --runs 2
python3 -m tools.master128_production_split_probe \
  --emulator generated-artifacts/beebem/src/beebem --language spanish --runs 2
python3 -m tools.check_beebem_split_capture --production \
  generated-artifacts/production-split-english-1.log
```

Run the two language commands sequentially; the builder shares its temporary
symbol include. Each invocation starts fresh emulator processes. Output logs
and raw PPM images stay under ignored `generated-artifacts/`; the runner fails
on emulator timeout, an incomplete return, missing scrolling/idle phases, or
any checked pixel mismatch. Odd launches capture the idle image near 10 million
cycles, even launches capture scrolling near 6.5 million. The images are raw
framebuffer snapshots, before host scaling; they are supporting illustrations,
not a substitute for checking all completed frames.

The production probe reports exact instruction-boundary phase transitions.
The checker skips setup and the first two frames after scrolling begins, then
checks every reported completed frame before cleanup. It requires at least 200
frames overall and at least 20 each during scrolling and idle. Unlike the
older diagnostic's upper colour-set check, production `upper_bad` checks each
pixel's expected position: red at y=32..125 and black at y=126..127.
`lower_bad` rejects every lower pixel other than black/blue, rather than only
red/yellow contamination. At least one blue pixel must be present in each
checked frame. The synthetic fixture is intentionally simple; CPU tests
separately verify arbitrary palette values and all sixteen restore entries.

### Recorded production result

BeebEm Unix 0.0.13 at the pinned source commit above, Master model 3, bundled
Master MOS/BASIC IV, SDL dummy display/audio, same MOS ROM hash as above:

| Runtime | Fresh launches | Frames per launch | Scrolling / idle frames | Wrong text pixels | Wrong picture/separator pixels |
| --- | --- | --- | --- | --- | --- |
| English V3 raster | 2 | 359 | 84 / 275 | 0 in every frame | 0 in every frame |
| Spanish V3 raster | 2 | 359 | 84 / 275 | 0 in every frame | 0 in every frame |

All four launches returned from the fixture at CPU cycle 18,929,846
(start 4,003,367); cleanup began at 18,716,020. Thus **1,436 rendered frames**
passed. These results cover scrolling and idle with the actual production IRQ,
not just correct ULA register writes. The CPU checks also cover inactive
passthrough, unrelated VIA interrupts, register preservation, one-shot ACR
selection, exact timer load, and final ACR/vector/enable restoration.

Machine-readable results and binary hashes:
[`fixtures/master128-v3-production-split-emulator.json`](fixtures/master128-v3-production-split-emulator.json).

During scrolling:

![Production IRQ during MOS scrolling](fixtures/master128-v3-production-split-scrolling.png)

After scrolling:

![Production IRQ during idle](fixtures/master128-v3-production-split-idle.png)

No physical machine, other MOS version, full MODE 2 decoder, game-driven
activation, or DAAD Window 0 clipping result is claimed. Keep MODE 2 unavailable
until those existing decoding/clipping prerequisites are met.
