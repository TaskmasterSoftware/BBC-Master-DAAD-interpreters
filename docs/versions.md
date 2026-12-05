# Versions and supported features

## Three build families, two languages each

| Feature | V2+ | V3 text | V3 raster |
| --- | --- | --- | --- |
| Main intended database generation | V1/V2, plus the final SETAT extension | V3 | V3 |
| English / Spanish builds | Both | Both | Both |
| Game font and input echo | 8×8, 40 columns; font from BDG | 8×8, 40 columns; standalone FONT | Same |
| BDG v2 vector engine | Yes | Removed | Removed |
| B3R1 raster pictures | No | No | Yes |
| MODE 1 pictures | Via vector engine | No picture engine | Yes |
| Split MODE 2 / MODE 1 text | No V3 raster split | No | Yes; accepted boundary limitation |
| SETAT | Yes, all database version paths | Yes | Yes |
| INDIR runtime second-operand patching | Not added to the frozen line | Yes, V3 path | Yes, V3 path |
| XMES / newline compiler form XMESSAGE | No | Yes, RAM-resident | Yes, RAM-resident |
| Current-part resource loading | Yes | Yes | Yes |
| BBC BEEP and native SFX / extension interface | Yes | Yes | Yes |

The native source contains version-aware V1/V2/V3 paths. Accepting a database
header does not mean that every graphics format, platform extension or later
CondAct is supported. In particular, V2+ has earlier V3-path corrections but
is **not the full V3 interpreter**. The newer V3 close-out corrections apply
only to V3 databases in the separate V3 families; frozen V2+ is unchanged.

The V3 families retain and regression-check shared older-database paths, but
do not retain the V2 vector engine or its BDG loading contract. Use the family
matching the game/resources rather than assuming all three are interchangeable.

## V2+ release boundary

SETAT was the final new CondAct on the V2+ line. It sets/clears/toggles bits
in Flags 28–59 and does not alter object attribute records. It is available
on all database paths because V1/V2 games should not normally invoke it.

V2+ was compacted without removing features. Earlier approved V3-database
compatibility corrections were shared before the final freeze; further V3
features and later V3-only fixes do not alter these two binaries.

Frozen build fingerprints:

| Language | Bytes | SHA-256 |
| --- | ---: | --- |
| English | 16,152 | `351276a817e78473c3cb33ece083ae6b7b54c3b6736b675705738f23c2a29c16` |
| Spanish | 16,368 | `45d2d7c0776bd2b0cd4fa34ff50cf4a61befe2876709de20590c12be8f081357` |

## V3 support and evidence

The separate V3 text family removed vector graphics while retaining base
gameplay, text windows, fonts, object actions and other shared CondActs.
V3 raster adds native BBC pixel layouts, per-picture/shared palettes and
scanline RLE. Fonts remain separate and required in both.

Use the [CondAct checklist](daad-condact-status.md) for operation-by-operation
details, including version gates and BBC-specific policies. "Fully implemented"
there is not a claim of exhaustive behaviour equivalence.

The selected gameplay benchmark is the supplied original **Spectrum V3**
English/Spanish interpreters, not an assumption that CPC/C64 gameplay must
always be identical. The [comparison report](daad-v3-behaviour-comparison.md)
describes 744 baseline original/native comparisons and 1,116 additional
V3-only comparisons, including lists, parser status/queued input, flag writes
and DOALL. Original binaries are not redistributed in this repository.

Recent V3-only fixes:

- Empty LISTAT prints SM53 without a forced newline.
- Conversion nouns defer implicit verb selection until the clause is scanned;
  a later explicit verb takes priority and unknown-word status follows that order.
- English ignores a second adjective before Noun 1.

## Known limits and intentional differences

- **RESET:** the BBC retains its documented recomputed-carried-count /
  continuation policy rather than reproducing the original's seeded-count
  and zero-object quirks. The exact differing fixtures are pinned.
- **MODE 2:** all 96 picture rows are preserved, but a boundary-palette
  limitation during scrolling is accepted. It has not been certified as a
  clean rendered split.
- **Original editor/ROM:** common-behaviour CPU comparisons stub platform
  services and do not certify the original keyboard editor, timeout timing
  or all ROM behaviour.
- **Full playthroughs and physical hardware:** CPU fixtures and emulator
  demonstrations are not exhaustive complete-game or physical-Master certification.
- **Foreign native code:** platform-specific EXTERN/CALL routines and sound
  sequences must be ported to BBC conventions.
- **Assets and disk streaming:** BBC formats must be used; resources are loaded
  into available RAM. There is no automatic fallback to disk-on-demand graphics
  or XMessages.

Current sizes and protected reservations are in the
[memory budget](master128-interpreter-memory-budget.md). Keep the two language
builds and all supported features intact when considering later compaction.
