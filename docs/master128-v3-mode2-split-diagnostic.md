# BBC Master MODE 2 / MODE 1 split diagnostic

## Current testing policy

All testing will be on an emulator; physical machine testing is not currently
possible. Record emulator results as emulator results, not as physical Master
confirmation. Hardware-only checks and physical timing calibration remain
unverified.

This is a standalone screen test, not an interpreter or release build. It
installs a temporary IRQ1V handler to show a 96-pixel MODE 2 band above MODE 1
text, then restores the previous IRQ1V vector after about five seconds. The V3
raster runtime continues to reject MODE 2 records. Its separate production IRQ
has now been retimed and verified using an emulator-only caller; see the
[production check](master128-v3-split-emulator-check.md#production-handler-verification).

## Files and setup

Use `docs/fixtures/daad-v3-mode2-split-diagnostic.zip`. It contains the
extensionless `SPLITDI` machine-code program (a seven-character DFS filename)
and its `.inf` sidecar.
Use a BBC Master 128 emulation with standard 50 Hz display timing and
shadow RAM available. Save any BASIC program first; this test temporarily
claims the low-memory region beginning at `&0E00` and uses System VIA T1.
It temporarily selects the shadow RAM bank for direct screen writes, restores
the prior mapping, and uses System VIA T1. Avoid running it while another
program relies on System VIA T1. It returns automatically after about five
seconds; no key is needed.

At a clean BASIC prompt, enter the following, using the end address printed by
`python3 -m tools.master128_v3_split_test` in place of `PAGE_END`:

```basic
PAGE=&0E00
*LOAD SPLITDI 0E00
PAGE=&1200
CALL &0E00
```

The package prints `PAGE=&1200` as the safe BASIC limit for the current
binary. The program selects shadow MODE 129, displays the 12-row MODE 2 band,
and prints 30 numbered lines through a 20-row text window whose top edge is
the proposed 96-pixel boundary. VDU 28 uses screen coordinates from the
top-left, so its lower text area is rows 12 through 31. It returns to MODE 129
and BASIC automatically after five seconds, even if MOS keyboard scanning is
unavailable during the test.

## What to record

Record the Master model, MOS and BASIC versions if known, display standard,
the exact `PAGE_END` used, and whether the following all held:

1. Twelve 8-pixel colour bands appear above the MODE 1 text, with a clean
   boundary at the top of text. The final two picture scanlines are a black
   switching separator, still inside the 96-pixel picture area.
2. Upper bands appear red; the MODE 1 text remains blue. The VSync handler
   assigns logical pen 15 to red for MODE 2, then the T1 handler restores its
   MODE 1 alias to blue (physical colour 4). No red or yellow pixels should
   appear in the lower text.
3. All 30 numbered lines appear and scroll within the lower text window.
   The upper bands remain unchanged after scrolling.
4. Text does not cross the window's top edge. Report whether the split looks
   stable over several seconds.
5. The program automatically returns to BASIC after about five seconds, with
   the old IRQ1V restored and MODE 129 selected.

The current diagnostic timer is 7,872 1 MHz VIA ticks. The earlier 8,448-tick
estimate switched one character row late in the BeebEm rendered output:
text starts at PixmapLine 128, but that switch occurred at PixmapLine 136.
Subtracting 512 ticks corrects the row, and a further 64 ticks allows for
interrupt latency during MOS scrolling. The two black separator scanlines
provide an interval in which the mode and palette can change without colouring
picture or text pixels incorrectly. The text window still starts at row 12.
This is an emulator-tested diagnostic setting, not a measured Master value or
a general-purpose production timing constant.

## Scope and limits

The handler changes Video ULA control at vertical-sync and T1. At vertical
sync, it maps MODE 2 logical pen 15 to red. At T1, it restores the shared logical
pen 15 entry to blue before selecting MODE 1, matching MODE 1 logical pen 3.
T1 is temporarily put into one-shot mode so it cannot generate extra boundary
interrupts later in the frame; its previous ACR setting is restored on exit.
The production V3 raster runtime still rejects MODE 2 records. It installs its
own inactive split handler, with separate upper/lower palette state, but does
not activate it for game records. Its longer palette-writing paths need their
own timing; the diagnostic's 7,872 ticks must not be copied unchanged.

## Hardware result and limits

One operator run on a BBC Master 128 with an Acorn 1770 DFS banner and an
SD/SSD interface showed the red/black MODE 2 band above scrolling MODE 1 text.
The text stayed in the lower VDU 28 window, the boundary appeared at the
intended 12-row / 96-pixel position, and the test returned to BASIC
automatically. That run used the earlier palette probe and showed red/yellow
pixels in the blue text. The updated palette restoration needs a new physical
run to confirm that those pixels are gone.

This is a visual result from one machine, not a physical timing calibration or
confirmation of the updated palette restoration. The Master MOS/BASIC versions
and display standard were not recorded. The emulator-only captures below still
do not calibrate a physical Master. The historical 8,448-tick estimate has been
superseded for both IRQs, not made portable. The VDU 28 test exercises MOS text
clipping and scrolling at the boundary, but does not invoke the interpreter's
DAAD `Window 0` raster-clipping path. The diagnostic also does not test B3R1
decoding or in-game picture integration. Keep MODE 2 records unavailable until
a split-aware runtime restores the MODE 1 palette and its Window 0 clipping is
tested.

## Emulator-only timing captures

The historical captures in this section used the **old 8,448-tick diagnostic**.
They do not describe the corrected diagnostic's switch position.

These captures timestamp the diagnostic's VSync event, System VIA T1, and the
write of `$18` to `FE20`. They are emulated CPU/video events, not a measurement
of a monitor's physical VSync or analog scanout. The timer interval is close to
8,448 microseconds in both emulators, but the full VSync-to-write interval also
includes the VSync-to-CA1 edge and interrupt-handler work.

| Emulator setup | Repeated captures | Emulated VSync-to-`FE20 $18` | Boundary observation |
| --- | --- | --- | --- |
| BeebEm 0.0.13 Unix port, source commit `ec66cea`, Master model 3, bundled MOS ROM SHA-256 `3ddd234beca13cef755cb7be9dbefe66511b2aec1a30f906ac8b82fdb864bb17` | Two launches; each had 249 complete intervals and the traces were byte-identical | 8.715–8.754 ms; mean 8.719 ms. T1 load-to-flag was 8.4495–8.4520 ms. | All 249 `$18` writes were at CharLine 13, raster 0, PixmapLine 136. The emulated VSync period was 19.968 ms (50.08 Hz). |
| B-Em source commit `a76c365`, headless timing build, Master model 10 / MOS 3.20 | Two launches; each had 249 complete intervals and the traces were byte-identical | 8.6345–8.7405 ms. T1 load-to-flag was 8.4475–8.4500 ms. | 244 writes were at CRTC `vc=12, sc=7`; four were one raster earlier (`vc=12, sc=6`) and one was one raster later (`vc=13, sc=0`). |
| B-Em source commit `a76c365`, headless timing build, Master model 15 / MOS 3.50 | Two launches; each had 249 complete intervals and the traces were byte-identical | 8.656–17.107 ms. T1 load-to-flag was 8.4475–8.4500 ms. | 246 writes were at `vc=12, sc=7`; one landed on the following output line and two were delayed to `vc=29, sc=3`, about 8.49 ms after T1 flagged. One VSync interval was 39.936 ms instead of 19.968 ms. |

The B-Em run could not create an RGB GLX display in this environment, so its
local timing build bypassed rendering and audio output while retaining the
6502, System VIA, CRTC, and Video ULA paths. It did not provide a visual
confirmation. B-Em also places the CA1 falling edge 128.5 microseconds after
its VSync event; BeebEm placed it 189.5–194.5 microseconds after VSync. That
roughly one-scanline difference changes the total VSync-to-write delay even
though the T1 countdown is similar.

The captures identify `$18` by its register value, not by a mode label. They
show that 8,448 is a reproducible emulator starting point, but not that the
physical Master boundary is calibrated: B-Em produced occasional one-raster
displacements and delayed writes, especially with MOS 3.50. The user's
BeebEm recording remains visual evidence only; it does not expose emulated
cycles, raster counters, or repeated restarts. No instrumented physical Master
run or scanline capture was available. Do not promote this value to a
production timing constant until the physical MOS/CRTC and display setup are
recorded and measured.

## Latest reported BeebEm result

The user-provided screenshot showed the red upper bands and blue lower text,
with slight red colour bleed on the boundary text where the split ends.
The user confirmed that scrolling and automatic return to BASIC worked.
The BeebEm version, emulated MOS/BASIC versions, display settings, and exact
`PAGE` limit were not supplied. That run did not pass the clean-blue-text
check, and no physical machine result is claimed.

## Corrected diagnostic: local BeebEm verification

The original diagnostic was reproduced in BeebEm 0.0.13 (Unix source
`b117643aa2550f7ec8aac1ba9c1ad7207997452b`), Master model 3, bundled Master
MOS/BASIC IV ROMs, standard 50 Hz geometry. SDL dummy video retained BeebEm's
scanline renderer and framebuffer; no display post-processing was applied.
This is not the user's unspecified BeebEm build and is not physical hardware.

| Build | Launches | Checked frames per launch | Lower red pixels | Lower yellow pixels | Upper colours |
| --- | --- | --- | --- | --- | --- |
| Original 8,448-tick diagnostic | 1 | 201 | Present in all 201 frames; up to 112 per frame | 0 | Red/black |
| Corrected 7,872-tick diagnostic, separator and one-shot T1 | 2 | 201 each | 0 in every checked frame | 0 in every checked frame | Red/black only in every checked frame |

Each corrected run completed the 30-line scrolling sequence and returned from
the diagnostic automatically after 5.397 seconds of emulated time, including
setup and cleanup. The CPU/MOS-stub test separately checks all 30 output lines,
the row-12 text window, exact band/separator bytes, restored IRQ1V, and restored
ACR/shadow mapping. The full emulator probe calls the diagnostic from a
synthetic caller after MOS boot; it checks return to that caller, not an
interactive BASIC prompt. The user's preceding run confirmed BASIC return.

![Corrected diagnostic rendered in BeebEm](fixtures/master128-v3-split-clean.png)

See [the reproducible emulator check](master128-v3-split-emulator-check.md) for
the instrumentation, capture limits, and commands. That page also records the
subsequent, separate production-handler retiming and rendered verification.

Rebuild the package with:

```sh
python3 -m tools.master128_v3_split_test
```
