# V3 raster loading: original-binary trace

**This is a reference investigation, not a new BBC graphics format.**
No finished V2+ runtime, loader or vector asset has been changed.

The supplied six historical binaries have three different raster backends.
Their source-level PICTURE/DISPLAY interface is similar, but their stored
picture bytes and hardware behaviour are not interchangeable.

## Evidence and scope

Primary evidence is the SHA-256-pinned upload set in
`tests/test_daad_v3_originals.py`. The probes in
`tests/test_daad_v3_raster.py` execute the original CPU instructions with
synthetic pictures. Firmware/KERNAL file services, Spectrum ROM row-address
calculation and hardware I/O are simulated; these are **not physical-machine
or full-game tests**.

All three backends were checked in both supplied language builds. No real V3
game/picture set has yet been supplied for an artwork or disk-image comparison.

Supporting references:

- [DAAD Ready multimedia manual](https://www.ngpaws.com/daadready/multimedia_en.html)
- [Supplied compiler's split-screen mapping](../attached_assets/drb_1796075461563.php)
- [SC2DAAD converter source](https://github.com/Utodev/MALUVA/blob/master/SC2DAAD.PAS)
- [Current C64 build script](https://github.com/Utodev/DAAD-Ready/blob/master/C64.BAT)
- [Current CPC build script](https://github.com/Utodev/DAAD-Ready/blob/master/CPC664.BAT)

Current online interpreter assets with similar names differ from the uploads.
The online scripts/converter corroborate the formats; they do not replace the
pinned binary evidence or establish an exact matching release.

## Overall result

| Supplied target | Picture lookup | Picture storage | Rendering |
| --- | --- | --- | --- |
| Spectrum 128K | Descending RAM directory, six bytes per entry | Compressed data in paged RAM | ZX0 unpack to a separate bank, then bitmap/attribute copies |
| Amstrad CPC | Three decimal digits plus `.CPC` | Individual disk files | Full screen direct load, or eight native screen-memory lanes |
| Commodore 64 | Three decimal digits plus `64`, **no dot** | Individual disk files | RLE bitmap and separate colour-data streams |

The provided Spectrum images are **128K RAM-loading builds**, not Spectrum +3
disk builds. Do not generalize their storage method to every Spectrum target.

PICTURE availability does not imply complete validation of a picture file:
the C64 selector checks its `64` prefix; the CPC selector tests the firmware
open result. DISPLAY reopens those files and performs the actual loading.
Spectrum PICTURE performs the banked unpack before DISPLAY copies it onscreen.

## Spectrum 128K

### Selection and directory

In both supplied languages, the selection backend starts at `612D`.
It rejects picture 255, finds the directory terminator below the bank map near
`F7D2`, and searches picture IDs in ascending order while moving downward by
six bytes per entry.

An entry's bytes, listed in **ascending memory address order**, are:

| Byte | Meaning |
| --- | --- |
| 0 | Source RAM bank |
| 1–2 | Stored block length, high byte first |
| 3–4 | Source address in the mapped bank, high byte first |
| 5 | Picture ID |

The native reader at `6377` walks backward from the ID byte to obtain those
fields. Directory/sentinel placement is part of the loader's RAM arrangement,
not a general on-disk six-byte file header.

Missing pictures and 255 return without paging or unpacking. The native
selection backend returns carry clear on success and set on failure.

### Stored picture block

The stored block starts with five uncompressed bytes:

| Byte | Native use |
| --- | --- |
| 0 | Width in bitmap bytes / eight-pixel columns |
| 1 | Height in eight-pixel rows |
| 2 | Text-window width in the Spectrum's six-pixel character units, used for fixed pictures |
| 3 | Fixed horizontal position in six-pixel text-column units |
| 4 | Fixed vertical position in eight-pixel rows; values 24 or higher select floating behaviour |
| 5 onward | ZX0 compressed picture bytes |

These are **runtime record units**, not the pixel units accepted by SCRMAKER's
command line. The exact converter rounding for every pixel-coordinate input
has not been established here.

The decoder uses the Spectrum bitmap arrangement, with pixels at bank-1
`C200` and attributes at `DA00`. The synthetic test expands a complete
6,912-byte bitmap/attribute image there. This proves that arrangement is
accepted, not that every real cropped asset expands to exactly 6,912 bytes.

The unpacker at `6333` is the ZX0 decoder described by the multimedia manual.
The tests exercise valid literal runs and termination, not its complete
back-reference space.

### Bank handling and display

The native loader:

1. Selects the source bank and swaps its stored block with resident staging
   memory at `8400`.
2. Copies the five header bytes to its metadata area at `63D4`.
3. Selects bank 1 and decompresses to `C200`.
4. Returns to the source bank to reverse the staging swap.
5. Restores bank 0.

The test fixture in bank 2 produces the observed bank sequence **2, 1, 2, 0**.
Both the compressed source bytes and the previous staging contents are
restored exactly. Bank paging goes through port `7FFD`.

DISPLAY's backend starts at `6153`. A floating picture uses the current window
and is clipped to its width and height. A fixed picture installs position/size
metadata before drawing. Original pixel/attribute copies were exercised for:

- A floating two-byte-wide picture clipped to a one-byte-wide window.
- A fixed picture placed at native column 4, row 2, corresponding to the
  byte-aligned position x=24, y=16.
- Independent bitmap bytes across eight scanlines and their attribute bytes.

The fixed horizontal position is converted to a screen-byte address, so
arbitrary pixel-exact placement must not be inferred from these records.
Flag 29 bit 5 is also checked before drawing; its broader mode interactions
were traced statically, not tested as a full game.

## Amstrad CPC

### Selection and naming

The picture selector at `095E` formats names such as:

```text
000.CPC
007.CPC
123.CPC
```

It calls CAS IN OPEN (`BC77`), requires carry set and zero clear, caches the
picture number, closes the file with CAS IN CLOSE (`BC7A`) and returns success.
Unlike the other two backends here, **its carry is set on success**.

DISPLAY's backend at `0990` reopens the selected file. Picture 255 is the
no-selected-picture value. Its two paths depend on the length in the firmware
file-control/header information:

### Full-screen path

For a declared `4000`-byte payload:

- CAS IN DIRECT (`BC83`) loads 16 KiB at `C000`.
- The last 16 bytes, `FFF0–FFFF`, are copied as the picture palette.
- SCR SET INK (`BC32`) applies all 16 palette entries.

The palette uses firmware colour numbers; it is not an RGB table.
The converter corroborates that this palette is stored in otherwise unused
screen-memory padding.

### Partial-screen path

After the normal AMSDOS wrapper, the native picture payload begins with:

| Offset | Meaning |
| --- | --- |
| 0 | Number of screen lanes placed in each 2 KiB input-buffer block |
| 1–16 | Sixteen firmware palette values |
| 17–18 | Bytes per screen-memory lane, little endian |
| 19 onward | Eight shortened native screen-memory lanes, grouped into padded 2 KiB input blocks |

For height `H` divisible by eight, the lane length is `H × 10` bytes: each
lane contains `H / 8` scanlines of 80 bytes. Lanes go to:

```text
C000, C800, D000, D800, E000, E800, F000, F800
```

The converter computes the lanes-per-input-block value from
`floor(2048 / lane_length)`. The first block also contains the 19 metadata
bytes; subsequent blocks start directly with lane bytes. Its padding and
legacy declared-length calculations must be checked against actual generated
files before writing a compatible converter; do not substitute a tightly
packed eight-lane file and assume it will load.

This is **not** the C64 RLE format and not the Spectrum ZX0 format. The native
routine copies the lane bytes from the firmware's read-ahead buffer.

Probes check 8-line pictures contained in one input block and 96-line pictures
requiring multiple refills. They simulate that read-ahead/refill boundary, not
the complete AMSDOS firmware or disk sector handling.

### Palette and split screen

In split operation, the loader first applies a black palette and restores the
picture palette after loading. This two-stage palette application was
observed in the probes.

The original `GFX value 15` handler at `0978` accepts:

| Value | Upper-screen mode byte |
| --- | --- |
| 0 | 1 — ordinary four-colour MODE 1 |
| 1 | 0 — sixteen-colour MODE 0 |
| 2 | 2 — two-colour MODE 2 |
| Above 2 | No change |

Other GFX service numbers leave this setting unchanged. Thus the supplied CPC
binary has a **mode-2 case beyond the documented on/off split-screen use**.
The mode byte and dispatch behaviour were CPU-tested; exact interrupt timing
for that extra mode was not.

The manual documents ordinary 320-pixel-wide, four-colour pictures and split
160-pixel-wide, sixteen-colour pictures, while retaining MODE 1 for text.
Actual raster-interrupt timing and visual stability still need machine tests.

## Commodore 64

### Selection and naming

The selector at `0946` formats five-character names:

```text
00064
00764
12364
```

There is **no dot** before `64`. SETNAM/SETLFS/OPEN select channel 2; the
current device is used, defaulting to device 8 if zero. CHKIN/CHRIN read the
file, READST checks the first read's status, and the first two bytes must be
ASCII `64`. It closes the channel and returns carry clear for success.

Tests verify names, valid magic, invalid magic and an empty-file read status.
The selector does not decompress the file or validate all its lengths.

### Picture payload and RLE

HiRes payload:

```text
"64"
height_in_8_pixel_rows
RLE bitmap
RLE screen-colour matrix
```

Multicolour payload:

```text
"64"
0                         ; marks multicolour
height_in_8_pixel_rows
RLE bitmap
RLE screen-colour matrix
RLE colour-RAM matrix
background_colour
```

Each RLE stream has its **own first-byte marker**. Thereafter:

- A byte other than the marker is a literal.
- `marker, count, value` outputs `count` copies of `value`.
- `marker, 0` ends that stream; no following value byte is consumed.
- A literal marker is represented by `marker, 1, marker`.

The original decoder at `0B3A` was tested with literals, escaped markers,
counts 1/3/255, zero-count termination and destination-page crossing.

DISPLAY's backend at `0979` reopens the file and decodes:

| Plane | Destination | Bytes for `R` eight-pixel rows |
| --- | --- | ---: |
| Bitmap | `E000` | `R × 320` |
| Screen-colour matrix | `CC00` | `R × 40` |
| Colour RAM, multicolour only | `D800` | `R × 40` |
| Background, multicolour only | VIC register `D021` | 1 |

The same bitmap bytes represent either 320 one-bit HiRes pixels or 160
two-bit multicolour pixels per scanline. These are hardware colour indices
and per-cell values, not a portable RGB palette.

The supplied decoder relies on its stream terminators; this trace is not a
claim that malformed/truncated compressed input is bounded safely.

### Split-screen handling

`GFX value 15` controls bit 6 of `02AA`: zero clears it, **any nonzero byte**
sets it. Other service numbers leave it unchanged.

With that bit set, the display loader clears VIC `D011` bit 4 before reading
the image and restores it afterward. The probes verify that all simulated
display reads occur while the screen-enable bit is clear, then see it restored.

The manual and converter describe a fixed 96-pixel multicolour region above
HiRes text. The converter adds an eight-pixel black transition band: a
96-pixel picture therefore carries 104 bitmap lines, or 13 character rows.
That conversion policy is source/manual evidence, not a visual IRQ test.

## Compiler and BBC V3 implications

The supplied compiler turns:

```text
XSPLITSCR n
```

into **`GFX n 15`** for native V3 CPC/C64 targets. Its older V2 route instead
uses a Maluva EXTERN service. This distinction must not be conflated with
V2+'s verified GFX no-op.

The portable parts for a later BBC V3 design are:

- Picture-number selection and PICTURE/DISPLAY sequencing.
- Fixed/floating image policy where supported.
- Raster size, palette ownership and loading/error states.

The platform bytes are **not portable**: Spectrum bitmap/attributes, CPC
screen-memory lanes/palette and C64 bitmap/colour streams require conversion
or dedicated decoders. This report records BBC split-mode feasibility below.
The separate [BBC V3 raster format proposal](daad-v3-bbc-raster-format-v1.md)
defines a BBC-specific container, palette encoding, and startup loading
policy. It does not extend V2+.

## BBC Master Mode 1/Mode 2 split feasibility

**Conclusion: technically feasible on the Master 128.** The production V3
raster build now installs a split IRQ handler, but no picture record activates
it yet and it has not been physically tested. BBC Master Elite is a directly relevant
precedent: its interrupt handler switches the Video ULA between Mode 1 and
Mode 2 during a frame. The Master version uses a colour Mode 1 upper area and
a Mode 2 lower dashboard.

The documented mechanism is more than a single VSync callback:

1. The System VIA detects the 50 Hz start-of-vertical-sync event.
2. The IRQ handler starts a System VIA T1 countdown.
3. T1 raises another interrupt at the chosen scanline.
4. The handler changes Video ULA control at `FE20` and remaps palette entries
   through `FE21` for the other screen region.

The Elite source/disassembly documents this chain and a measured timer value
for its own custom screen geometry. That value must **not** be copied into
DAAD: the split position, CRTC geometry, MOS setup and IRQ work all affect the
timing. The interpreter selects shadow MODE 129. Its V3 raster build now
installs an IRQ1V screen-split handler after validating the raster pack;
text-only and other interpreter builds do not.

A separate [Master split diagnostic](master128-v3-mode2-split-diagnostic.md)
has been assembled to test this mechanism without changing the interpreter.
Its startup/cleanup and shadow-screen band fill pass a py65 CPU/MOS-stub smoke
test, but that does not model VIA timer timing or video scanout. The package
uses an 8,448-tick starting estimate. One physical BBC Master 128 run showed a
red/black MODE 2 band above scrolling MODE 1 text, with the text clipped below
the 96-pixel boundary. It also exposed shared-palette bleed into MODE 1 text
when pen 15 changes. The run was visual, not instrumented; the timer remains
uncalibrated, and the diagnostic does not execute the interpreter's DAAD
Window 0 raster-clipping path.

The production handler chains unrelated IRQ1V events to the previous handler.
When its split-active state is set, it writes the 16 upper-region palette
entries at VSync, starts the provisional 8,448-tick System VIA T1 countdown,
then restores MODE 1 and its four active palette colours—including aliases
12–15—at T1. It restores the old IRQ1V vector and the prior System VIA
interrupt enables on interpreter exit, data error, or full restart. The actual
raster renderer does not set split-active: MODE 2 records remain rejected until
that renderer can decode and clip them safely. While a future split is active,
the handler owns System VIA T1 for the boundary timer.

Subsequent instrumentation measured only emulator event timing. Two identical
BeebEm 0.0.13 captures kept all 249 complete `$18` writes on one emulated
raster line. Two identical B-Em captures each for MOS 3.20 and MOS 3.50 showed
occasional one-line shifts and delayed writes, and the emulators differed by
about one scanline between VSync and the CA1 edge. These results support 8,448
ticks as an emulator estimate, not a physical calibration or a portable
constant. The B-Em capture was headless and did not validate its rendered
output. Keep the estimate provisional until a physical Master run records its
MOS, CRTC/display standard, and instrumented VSync-to-`FE20` timing.

### Implemented BBC GFX 15 mapping

BBC Mode 2 is **160×256 pixels**, not a high-resolution two-colour mode. It
uses four bits per pixel and 20 KiB of screen memory. It provides 16 logical
colour entries, including flashing variants, mapped onto eight physical
colour signals. The standard mode comparison is:

| BBC mode | Resolution | Colour depth | Screen memory |
| --- | ---: | --- | ---: |
| MODE 0 | 640×256 | 1 bit/pixel, 2 colours | 20 KiB |
| MODE 1 | 320×256 | 2 bits/pixel, 4 colours | 20 KiB |
| MODE 2 | 160×256 | 4 bits/pixel, 16 logical entries / 8 physical colours | 20 KiB |

The proposed BBC-specific mapping is:

- **`GFX 0 15`:** clear the split-state bit and use MODE 1 over the full
  screen. Pictures use the ordinary MODE 1 raster format. Variable image
  dimensions and fixed/floating placement can follow the game/window picture
  policy; the format and renderer must define clipping and placement.
- **`GFX 2 15`:** set split state and draw the picture region in MODE 2 at the
  top of the screen, fixed to 96 pixels high. MODE 1 remains active below for
  text. The split picture file must use the BBC MODE 2 encoding and palette.
- **Window responsibility:** the game designer assigns Window 0 the intended
  graphics region and size, as on the other targets. The interpreter does not
  reject a wrongly sized Window 0 or other windows crossing the split;
  resulting overlap or corruption is the designer's responsibility.

This is a BBC design proposal, not an original BBC V3 binary convention. It
borrows evidence from the CPC handler, where `GFX 0 15` selects ordinary MODE 1
and `GFX 2 15` selects a split with CPC MODE 2 above the text area, and from
the C64 handler, where zero clears its split-state bit and nonzero sets it.
The numeric screen-mode meanings are target-specific: BBC MODE 2 is
160×256/eight physical colours, unlike CPC MODE 2.

The Master Elite version proves a different pairing: MODE 1 on top and MODE 2
below. The BBC V3 raster builds now implement the MODE 2 upper / MODE 1 lower
pairing, including native row decoding, mode-aware Window 0 clipping, separate
palettes and mode switching. All 96 picture rows are retained; pixels 96–103
form a separate blank timing row and text starts at cell row 13. The split
uses User VIA T1, not the MOS System VIA clock, and keeps MOS cursor/flash
updates in the active mode. See [operation and emulator verification](master128-v3-mode2.md).

All three modes use 80 screen bytes per scanline, although their pixel
encodings differ. A V3 asset record must identify each region's mode,
dimensions, palette and encoded stream; the decoder cannot apply one mode's
pixel packing to another. The split itself does not inherently need a second
full-screen framebuffer, but actual screen addressing and mixed-mode rows
still need testing on a Master.

### Runtime work and risks

- Calibrate the line timer against the DAAD display geometry on a physical
  Master or cycle-accurate emulator. Elite's timing is evidence of feasibility,
  not a reusable constant.
- Confirm on physical hardware that repeated upper MODE 2 palette writes and
  lower MODE 1 alias restoration keep text colours stable.
- Make text windows, cursor positions, line wrapping, clearing and typed input
  aware of the lower region's mode. The current V2+ windows assume a single
  MODE 129 text grid.
- Apply picture and text palettes at their respective frame regions; avoid
  changing colors globally while leaving old text/pixels visible.
- Define BBC-specific `GFX n 15` semantics. The supplied CPC and C64 binaries
  do not use an identical value convention, and there is no original BBC V3
  binary to settle it.

This is a V3-only possibility. Keep the verified V2+ `GFX` no-op and its
single-mode graphics behavior unchanged.

References:

- [BBC Master Elite split-screen timing and mode changes](https://elite.bbcelite.com/deep_dives/the_split-screen_mode.html)
- [BBC Master Elite IRQ1 source and ULA palette switching](https://elite.bbcelite.com/master/main/subroutine/irq1.html)
- [BBC Master Reference Manual, part 1](https://retrosix.wiki/uploads/Master_Reference_Manual_Part_1-1.pdf)

## Remaining evidence needed

1. A real V3 game's matching DDB and generated raster files, preferably its
   build scripts and original source artwork, for converter/loader comparison.
2. Native emulator or hardware runs for real firmware error behaviour, palette
   changes, interrupt-driven splits, and disk-related flicker.
3. Exact source-converter coordinate rounding and all Spectrum cropped-image
   layouts, plus nonliteral ZX0 test cases.
4. Complete tape/disk boot and missing-startup-file error tests. The separate
   [startup/font trace](daad-v3-startup-fonts.md) now establishes the resident
   font/support dependency; numbered raster pictures do not replace it.

Run the targeted checks with:

```sh
python -m unittest tests.test_daad_v3_raster tests.test_daad_v3_originals -v
```
