# BBC B+ 128 DAAD interpreter memory budget

The B+ 128 profiles reuse the Master DAAD engine and existing DDB, BDG v2,
font and B3R1 asset formats, but use a separate memory and loading profile.
The interpreter executes from one 16 KiB sideways-RAM bank; short bank
switching routines and constant tables run from main RAM so code can safely
read or patch asset banks without paging itself out.

## Main memory map

| Address range | Size | Use |
| --- | ---: | --- |
| `&0E00-&0E1F` | 32 bytes | Stable entry and extension jump stubs |
| `&0E20-&20FF` | 4,832 bytes | Interpreter workspace and snapshots |
| `&2100-&23FD` | 766 bytes | Bank read/write helpers and constant tables |
| `&23FE-&23FF` | 2 bytes | Active and resident SWR bank IDs |
| `&2400-&2BFF` | 2,048 bytes | V3 raw text font |
| `&2C00-&2CFF` | 256 bytes | Protected launch and return code |
| `&2D00-&2D3E` | 63 bytes | Runtime asset map |
| `&3000-&7FFF` | 20,480 bytes | Normal MODE 1 screen RAM |
| `&8000-&BFFF` | 16,384 bytes | Selected sideways-RAM window |

The BASIC loader starts in MODE 7 at `PAGE=&3000`; it does not occupy the
runtime's low-memory area. The protected launcher loads `DAADLOW` to `&2100`
and `DAADENT` to `&0E00` only after the loader has finished using BASIC.

The machine has four 16 KiB sideways-RAM banks in slots 4–7. The loader
reserves one available RAM bank for the interpreter, leaving up to three banks
for combined DDB, graphics and XMessages assets. Thus the maximum asset capacity
is 49,152 bytes only when all four banks are available. One free bank is not
enough to run: one bank is required for code and at least one for assets.
`liveMask%` in the loader can exclude banks used by other software. The loader
checks actual OS bank masks, file sizes and read-back data before starting.

## Measured interpreter images

These are current ca65 link-map measurements. `Low support` is the combined
`LOWCODE` and `TABLES` image; workspace is BSS and is not part of the code file.

| Runtime | Language | Interpreter bank | Low support | Workspace |
| --- | --- | ---: | ---: | ---: |
| V2+ | English | 15,945 bytes | 707 bytes | 4,741 bytes |
| V2+ | Spanish | 16,152 bytes | 707 bytes | 4,743 bytes |
| V3 text | English | 12,257 bytes | 711 bytes | 2,505 bytes |
| V3 text | Spanish | 12,454 bytes | 711 bytes | 2,507 bytes |
| V3 raster | English | 15,374 bytes | 742 bytes | 2,965 bytes |
| V3 raster | Spanish | 15,571 bytes | 742 bytes | 2,967 bytes |

Build and validate all six profiles with:

```sh
make -C src/master128 bplus128-profiles
```

The build fails if interpreter code exceeds its 16 KiB SWR window, workspace
reaches display memory, low support overlaps the two bank arguments or font
slot, or a companion image does not match the link map. The build emits
`bplus128_interpreter_<profile>.bin`, plus `_lowram.bin` and `_entry.bin`
companions in `generated-artifacts/`. All three files must come from the same
profile and be copied to DFS as `DAADRUN`, `DAADLOW` and `DAADENT`.

## Runtime compatibility and limits

- The B+ runtime selects ordinary MODE 1 and leaves screen bytes in main RAM.
  It does not access Master ACCCON shadow-memory controls, Master OSWORD `&42`
  block transfers, or the Master User VIA timer.
- Asset reads copy a bounded cache through the selected SWR window. V3 INDIR
  writes the updated DDB byte through the same bank-switching helper.
- The B+ target is BBC machine ID 9, submachine ID 2. The runtime rejects
  incompatible DDB identities.
- V2+ BDG v2 and V3 raster MODE 1 pictures use the existing binary formats.
  V3 raster MODE 2 split pictures are unsupported on B+; the runtime reports
  that limitation and rejects a MODE 2 picture record. The file format itself
  remains unchanged.
- V3 text and raster builds load the raw 2,048-byte font at `&2400`. V2+
  continues to take its font from the existing BDG package.
- Verification is emulator-only. It does not claim physical B+ hardware
  confirmation.

Create a bootable blank DFS template with:

```sh
make -C src/master128 base-bplus-disk
```

The template contains the tokenized BASIC II loader, not interpreter or game
assets. See [using the interpreters](using.md#bbc-b-128) for the root filenames
and loader choices.
