# Supplied V3 interpreter references: first-pass findings

This investigation does **not** change the finished BBC V2+ interpreter.
The supplied originals contain the V3 XMES, INDIR and SETAT opcode slots.
Their complete startup, graphics formats and disk behavior have not yet been
validated by running full games.

## Reference images

Names below omit only the upload timestamp suffixes. Exact filenames and
SHA-256 identities are pinned in `tests/test_daad_v3_originals.py`.
Language labels for the historical files follow their supplied filenames;
the MSX executables additionally identify their language in their own banners.

| Image | Bytes | Mapped base | Opcode table | XMES handler | INDIR handler |
| --- | ---: | --- | --- | --- | --- |
| Spectrum `DS128KE3.BIN` | 7,673 | `6000` | `6B2B` | `6AE5` | `6AEB` |
| Spectrum `DS128KS3.BIN` | 7,884 | `6000` | `6B2F` | `6AE9` | `6AEF` |
| Amstrad `DCPCIEF3.BIN` | 7,353 | `0840` | `1419` | `13D3` | `13D9` |
| Amstrad `DCPCISF3.BIN` | 7,475 | `0840` | `141D` | `13D7` | `13DD` |
| Commodore `dc64ief3.prg` | 11,143 | `0801` | `17AD` | `14DC` | `14E2` |
| Commodore `dc64isf3.prg` | 11,423 | `0801` | `17B5` | `14DC` | `14E2` |
| MSX2DAAD English `.com` | 17,378 | Not mapped in this pass | — | — | — |
| MSX2DAAD Spanish `.com` | 17,694 | Not mapped in this pass | — | — | — |

All addresses are hexadecimal. C64 load addresses come from the PRG headers;
its RTS-based dispatch tables store handler addresses minus one. The Z80
mappings are supported by the dispatcher's absolute table references and the
code at the resulting handlers, not just the initial jump.

Both MSX images contain `MSX2DAAD v3.0.1`, with respectively `#EN#8_6` and
`#ES#8_6`. This pass checks their identity/banner, not their INDIR implementation.

The new Commodore pair is byte-distinct. The earlier provenance note about
identical Spanish `REDI`/`RSDI` copies concerns the older uploads, not this pair.

## INDIR is in the original binaries

Opcode **122** has a real patching handler in all six historical images.
The Z80 handlers share this sequence:

```text
LD A,(HL)       ; value in the selected flag
PUSH BC         ; operand cursor prepared by the original dispatcher
INC BC
INC BC
INC BC
LD (BC),A       ; overwrite the next CondAct's second operand
POP BC
JP action_continuation
```

The C64 handler performs the equivalent operation:

```text
TAX
LDA flags,X
LDY #3
STA (operand_cursor),Y
JMP action_continuation
```

Here the operand cursor points at INDIR's operand, not its opcode. The next
instruction's second argument is therefore three bytes ahead:

```text
INDIR 70   LET 90 0
      ^          ^
      cursor     overwritten byte
```

The tests execute the actual handler bytes with values 29, 61 and 255 in every
historical image. They verify the exact changed byte, retained operand cursor,
balanced stack and persistent overwrite on the same memory image. They stop
at the common action continuation: they are **not** complete interpreter or
hardware runs, and do not independently test the preceding indirection decoder.

INDIR does not inspect the following instruction to find its arguments; it
patches a fixed offset. It must be emitted immediately before the intended
two-operand instruction. A future banked BBC V3 implementation must modify
the RAM copy of the DDB, not merely substitute a temporary decoded operand;
cached reads of that byte must also see the change.

### Why it may be absent from the user-facing manual

The supplied DAAD Builder `drb_1796075461563.php` already defines
`INDIR_OPCODE` as 122. Its second-parameter-indirection generation block
explicitly emits it. For example, its documented translation is:

```text
Source:       LET 100 @200
Emitted form: INDIR 200
              LET 100 0
```

The code writes `INDIR_OPCODE` and the second parameter's flag number before
the target instruction. The original binary then copies that flag's **value**
into the placeholder. Thus this is also a compiler-generated mechanism, not
only a hand-authored instruction or a modern MSX extension. This provides a
reason it need not appear as a separate source-language command in a manual;
it does not establish the manual author's intent.

## XMES storage really differs

Opcode **120** reaches different backends:

- **Spectrum:** both handlers call `627C`. That code assembles the two-byte
  operand, uses its upper bits to select a bank through a table at `F7D2`,
  maps the offset into `C000` banked RAM, and copies a `0200`-byte block to
  `BE00`. This supports the manual's RAM-resident Spectrum 128K distinction.
  The whole paging/printing chain has not been CPU-probed here.
- **Amstrad:** both handlers call `0BA4`. Its reachable code calls CPC
  firmware `BC77`/`BC80` (CAS IN OPEN/CAS IN CHAR), with a message-file name
  and a buffer. This is a file-reading backend, not the Spectrum RAM path.
- **Commodore:** both handlers call `0A4B`. The reachable routine sets up a
  file/channel and uses KERNAL calls including `FFC6` (CHKIN) and `FFCF`
  (CHRIN). This is likewise a file-reading backend. Offset decoding and all
  error paths still require a fuller trace.

The supplied builder independently selects 2 KiB XMessage files for CPC/C64
and 16 KiB blocks for Spectrum 128K. Its message-generation code records offsets,
avoids splitting a message across its selected block/file boundary, and treats
the Spectrum 128K output differently from the numbered CPC/C64 `.XMB` files.
These packaging details must be considered before designing BBC V3 loading.

### XMESSAGE and limits

The user-supplied manual specifies:

- XMES has no added newline; XMESSAGE adds a newline.
- Each message is limited to 511 characters.
- The compressed XMessage collection is limited to 64 KiB.
- Disk access may be slow and may disturb split-mode graphics.

These remain requirements to test at the compiler/data/runtime boundaries;
the handler probes above do not verify message-length or decompression limits.

The builder's XMES conversion block explicitly states that its front-end
already converts XMESSAGE into XMES with a newline in the string. It then emits
opcode 120 with the XMessage offset for native V3 targets. Consequently the
source-level XMESSAGE distinction does not require another runtime opcode
in this pipeline. The front-end source itself was not inspected in this pass.

## Graphics and next scope

The subsequent [raster-loading trace](daad-v3-raster-loading.md) maps and probes
the three native loaders, palettes and split controls. Refer to that report
for the newer findings; the limits below describe this initial survey.

V3's raster-graphics requirement comes from the user's description of this
interpreter generation. The subsequent raster-loading report covers picture
headers, compression, palette data and split controls. The
[startup/font trace](daad-v3-startup-fonts.md) establishes the separate resident
font/support requirement for all six historical images. Full-machine startup
and visual IRQ tests remain outstanding. Do not assume the existing BBC vector
BDG format is the V3 asset format.

The V2+ release remains frozen. These are references for a separate V3
interpreter, not instructions to add more features to V2+.

## Reproduce the narrow checks

```sh
python -m unittest tests.test_daad_v3_originals -v
```

Three test methods cover the four Z80 handlers, two C64 handlers and two MSX
image identities. No BBC runtime or hardware services are replaced or tested
by these probes.
