# BBC V3 native XMES

Native opcode **120** is implemented in the separate English and Spanish V3
text and raster builds. V2+ remains unchanged. This is not the Maluva extension
protocol.

## Behaviour

The supplied Spectrum V3 binaries are the benchmark:

- The two operand bytes are the **low**, then **high**, byte of a file offset.
- Ordinary `@` indirection applies to the low byte; the high byte is literal.
- Printing adds **no newline** and sets ISDONE.
- `XMESSAGE` is a compiler spelling: it emits XMES with a carriage return in
  the message, not a separate opcode.
- The normal DDB dictionary, object-description substitution, text windows,
  wrapping, font selection and game FONT apply to external text too.
- The full EXIT restart retains the loaded assets and their original map.
- Nested More prompts read their system text from the DDB and preserve the
  interrupted XM cursor, dictionary expansion and remaining-byte budget.

The original handler selects a 16 KiB RAM bank, exchanges 512 bytes with its
fixed print buffer, prints using its ordinary text routine, then restores the
bank contents. The BBC instead reads bounded bytes from the existing banked
asset cache. It needs no extra 512-byte print buffer and messages may cross
physical RAM-bank boundaries. No disk reads happen while printing.

`tests/spectrum_v3_original.py` runs the actual original opcode, paging,
message loop and dictionary expansion. Its display boundary captures decoded
characters; it is not a full Spectrum display/ROM emulator.

## Game files and loading

For game stem `GAME`, place these on the game disk:

| File | Contents |
| --- | --- |
| `DAADRUN` | One matching V3 language/build |
| `GAMEDB` | Game DDB |
| `FONT` | Exactly 2,048 raw bytes, 256 8×8 glyphs |
| `GAMEXM` | Raw external-message stream, if the game uses XMES |
| `GAMEGR` | Optional B3R1 pictures, raster build only |

Both production V3 loaders match the XM name automatically. A game without
XMES needs no XM file. An existing zero-length XM file is an error. A missing
XM file, an out-of-range offset or unterminated text encountered by XMES stops
the interpreter with **XMES DATA ERROR**; it never silently skips the message.

DDB, graphics and XMessages are packed sequentially into the same available
sideways-RAM banks. The loaders preserve the existing detected/live-bank
exclusions, check capacity before copying, and read back every copied segment.
The font remains in main RAM at `&7800`; it does not consume these bank extents.

The combined mapped asset limit is **65,535 bytes**, also restricted by the
number of usable 16 KiB banks. Thus a 30,000-byte DDB with 20,000 bytes of
pictures leaves at most 15,535 bytes for XM on a four-bank machine. There is no
disk-on-demand fallback, no extra message bank reservation, and no implication
that a full 64 KiB message collection can coexist with a game in 64 KiB RAM.

### Loader map ABI

The protected launcher still passes X/Y = `&7300`. A is a bit mask:
bit 0 means a graphics-size footer is present; bit 1 means an XM-size footer
is present. The text build accepts only bit 1.

The map is `count, DDB size LE16, count × 7-byte extents`, followed by the
optional GR size and optional XM size, in that order. Extents retain their
existing `combined offset LE16, bank, bank offset LE16, length LE16` layout.
XM starts immediately after DDB + GR. At most eight extents are accepted.
The largest map is 63 bytes, ending at `&733E`; saved BASIC PAGE at `&7340`
and launcher flags at `&7342` do not move.

## Raw XM encoding

There is **no header or pointer table** in `GAMEXM`. XMES offsets address bytes
from the beginning of the file, not DDB addresses.

Every decoded message byte is XORed with `&FF`. Decoded `&0A` terminates the
message, so its stored terminator is **`&F5`**. A displayed newline is decoded
carriage return `&0D`, stored **`&F2`**.

Without a DDB dictionary the other bytes are font/control codes. With a
dictionary, decoded values 128–255 reference tokens 1–128, exactly as ordinary
DDB messages do. Token zero is skipped. The dictionary is the game's existing
high-bit-terminated DDB token table, not a second table in XM.

The standard limit is **511 decoded bytes per message** and **64 KiB per raw
collection**. The building/inspection tools validate the expanded length.
The runtime additionally requires a terminator within 512 encoded bytes and
bounds every XM read to the actual loaded file. It does not reproduce the
original's unchecked reads for malformed input.

Spectrum raw XMessage data can be reused when its offsets and DDB dictionary
are retained. Do not simply concatenate CPC/C64 numbered files and assume the
old offsets still apply. This implementation does not import disk containers
or rewrite a compiled game's offsets.

## Building and inspecting

`tools/daad_xmes.py` uses only the Python standard library and the supplied
local DDB/memory modules. Input is a JSON object of named strings, or lists of
explicit font/control byte values:

```json
{
  "first": "This has no final newline.",
  "second": "This ends with a newline.\n",
  "font": [14, 65, 15, 65, 13]
}
```

```sh
python3 -m tools.daad_xmes build messages.json GAMEXM --ddb GAMEDB
python3 -m tools.daad_xmes inspect GAMEXM 0 --ddb GAMEDB
```

The sidecar `GAMEXM.offsets.json` gives each offset and its low/high operand
bytes. Compile those offsets into the game's XMES instructions. Rebuilding a
pack can change offsets, so do not replace a compiled game's pack without
recompiling/patching its references.

With `--ddb`, the builder reuses the actual dictionary and greedily substitutes
matching tokens; it never changes that dictionary. Omit `--ddb` only for a game
without a dictionary. JSON text uses literal Latin-1 byte values, **not a
Spanish/Unicode-to-font remapping**; use explicit byte lists for custom font
slots. CR/LF and LF input are normalized to DAAD CR. Codes 128–255 are reserved
for token references when a dictionary is active. Existing files are protected
unless `--force` is specified; source/DDB files are never overwritten.

## Test package and checks

```sh
python3 -m tools.build_master128_xmes_package
uv run --extra test python -m unittest tests.test_master128_xmes
```

The ZIP contains all four V3 profiles, production loaders, game/font/XM files
and ready-to-mount DFS disks. Its deliberate XM padding tests reading text
from a second bank. It checks dictionary expansion, joining messages without
a newline, upper/lower font selection and returning to ordinary DDB messages.

The optional real-ROM loader check is:

```sh
node tools/check_master128_xmes.mjs generated-artifacts/jsbeeb
```

It uses the same pinned jsbeeb checkout/ROM setup documented in
`master128-raster-load-emulator-check.md`, runs real BASIC/MOS/DFS, checks bank
contents and executes each V3 profile through the demo's success flag. Its
video/audio devices are headless; it is not a rendered split-screen pixel test.
