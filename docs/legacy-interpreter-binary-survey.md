# DAAD 8-bit interpreter binary survey

This survey records the first-pass observations from the supplied Spectrum,
MSX, Amstrad, and Commodore interpreter files. It distinguishes file sizes and
entry bytes from conclusions that still need a control-flow analysis.

## File sizes and wrappers

| Platform | File | Bytes | Initial observation |
| --- | --- | ---: | --- |
| Spectrum | `DS48IE.P3F` | 8,064 | Begins with Z80 `JP &7E55`; no verified load header |
| Spectrum | `DS48IS.P3F` | 8,142 | Begins with Z80 `JP &7F1C`; no verified load header |
| MSX | `DMSXI.Z80` | 8,367 | Begins with Z80 `JP &CF1B`; no verified load header |
| MSX | `MSXEDI.Z80` | 8,400 | Begins with Z80 `JP &CF3A`; no verified load header |
| MSX | `MSXSDI.Z80` | 8,551 | Begins with Z80 `JP &CFCF`; no verified load header |
| Amstrad | `DCPCIE.Z80` | 7,523 | 128-byte `GILBERTSBIN` wrapper, then Z80 code |
| Amstrad | `DCPCIS.Z80` | 7,621 | 128-byte `GILBERTSBIN` wrapper, then Z80 code |
| Commodore 64 | `REDI.PRG` | 12,417 | Spanish interpreter copy; PRG load address and BASIC `SYS 2063` launcher |
| Commodore 64 | `RSDI.PRG` | 12,417 | Second copy of the Spanish interpreter, byte for byte identical |

After the 128-byte Amstrad wrappers, the code payloads are 7,395 and 7,493
bytes. The Commodore PRG begins at `&0801`; its 14-byte BASIC launcher calls
`SYS 2063`, which enters the machine code at `&080F`. That code image is
12,401 bytes and occupies `&080F–&387F`. Its first instruction jumps to
`&3593`.

The Spectrum and MSX prefixes contain absolute jumps, but these files do not
carry a load address that has been independently verified here. The jump
targets alone are not enough to prove where their loaders place the images.

## Commodore file provenance

Both supplied Commodore files are Spanish interpreter copies. The original
English file was lost years ago, and the Spanish file was the only surviving
copy, retained under both names. Their identical SHA-256 hashes confirm they
are duplicates, not evidence about how DAAD handles language variants.

The Spectrum, MSX, and Amstrad English/Spanish file pairs are not byte-for-byte
identical. A byte comparison cannot tell whether their differences are
localized strings, keyboard handling, addresses, or other implementation
changes.

## C64 startup trace

The PRG launcher at `&0801` calls `SYS 2063`, entering at `&080F`. The first
machine instruction jumps to `&3593`. The traced startup sequence then:

1. Calls C64 KERNAL routines at `&FF8A` and `&FF84` (RESTOR and IOINIT).
2. Clears 89 bytes from `&02A7` through `&02FF`, then calls the KERNAL routine
   at `&FF90` (SETMSG).
3. Sets up interrupt vectors, CIA2/VIC memory selection, and VIC display
   registers.
4. Jumps from `&3676` to `&08A4`, the first post-initialization interpreter
   path identified so far.

The execution below `&08A4` has not yet been mapped. These names and boundaries
come from the C64 address map and the observed code; the DAAD command semantics
still need to be correlated with the manual.

## What the C64 image tells us about a BBC port

The Commodore image is the most useful supplied binary for a first 6502
comparison, but it is not directly loadable as a BBC interpreter:

- The BASIC launcher and entry jump are straightforward to identify.
- The disassembly contains direct writes to C64 device addresses such as
  `&D400` / `&D418` (SID sound), `&D020` (border colour), and the VIC sprite
  register area beginning at `&D000`.
- The code calls C64 KERNAL entry points at `&FFE4` and `&FFCF` for input, and
  `&FFBA`, `&FFBD`, `&FFD5`, and `&FFD8` in file operations.
- The linear disassembly is useful for finding absolute hardware references,
  but it has not yet separated all inline tables and strings from executable
  instructions. It is not a complete routine map.

The likely porting strategy is to preserve the DAAD process/CondAct behavior
where it is machine-independent, then replace the C64 keyboard, screen,
sound, and file-system boundaries with BBC MOS and MODE 4 routines. The
existing DAAD manual should be used to label behavior; byte similarity alone
does not prove two routines are equivalent.

## Suggested next reverse-engineering pass

1. Map the Commodore startup jump table and identify executable regions
   separately from inline data.
2. Catalogue the KERNAL calls and memory-mapped I/O that form the C64
   keyboard, display, sound, and file-system boundaries.
3. Compare those hardware boundaries with the BBC MOS, screen, sound, and
   filing-system interfaces needed for the port.
4. Compare the C64 image with the Spectrum/MSX or Amstrad binaries to
   distinguish shared DAAD data structures from platform-specific startup.
5. Use the C64 binary only as a Spanish 6502 reference; do not use this
   duplicate pair to infer English/Spanish interpreter differences.

This is a structural survey, not a source recovery or a claim that the
interpreter has already been fully disassembled.
