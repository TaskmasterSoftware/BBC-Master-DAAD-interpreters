# DAAD DDB reader prototype

See the [CondAct status table](daad-condact-status.md) for the maintained
native-runtime inventory, known gaps, version notes and supporting evidence.

The host reader supports byte-addressed access across banked resources and
parses the compact legacy v1 header and the 60-byte DRC v2/v3 header. It also
decodes tokenized text, vocabulary entries, connections, objects, and messages.
The BBC native runtime is a separate, much narrower implementation described
below.

## Banked file access

`BankedFileReader` accepts 16 KiB bank images and the loader's file-offset
extents. `read(offset, length)` can span several extents, even when the next
file range is in another bank or at a different sideways-window offset. It
rejects gaps, overlaps, out-of-range reads, and invalid physical bank ranges.

The diagnostic Master BASIC loader uses the same mapping idea: it reads the 60-byte
DDB header from the DDB extents with OSWORD `&42`, even if those bytes cross a
bank boundary. The short default loader builds the extent map and launches the
native interpreter directly, leaving header validation to the native runtime.

## Header layout

Byte 1 contains the machine ID in its high nibble and language ID in its low
nibble. Bytes 3–7 contain the object, location, user-message, system-message,
and process counts.

The legacy v1 header is 32 bytes. Its pointer fields are:

| Header offset | Field |
| ---: | --- |
| 8 | Compressed-text table |
| 10 | Process table |
| 12 | Object-text lookup |
| 14 | Location-text lookup |
| 16 | User-message lookup |
| 18 | System-message lookup |
| 20 | Connections lookup |
| 22 | Vocabulary |
| 24 | Initial object locations |
| 26 | Object names |
| 28 | Object weight/container/wearable attributes |
| 30 | Absolute DDB end address |

DRC v2/v3 extends the header to 60 bytes, adding the extra object-attributes
pointer at offset 30, moving the absolute DDB end address to offset 32, and
placing 13 external vectors at offsets 34–59.

Words are little-endian for the 8-bit targets inspected here; Atari ST and
Amiga use big-endian words. Pointer values are absolute addresses from the
target's original load base, not file-relative offsets. The reader subtracts
that base to produce a file offset. The base table mirrors the supplied DRC
compiler: Spectrum and BBC `&8400`, C64 `&3880`, CPC `&2880`, MSX and PCW
`&0100`, Plus/4 `&7080`, and zero for the other listed targets. BBC machine ID 9
with submachine ID 1 is identified as BBC Master; the shared `&8400` pointer
origin does not make it a Spectrum database.

V1 has no external-vector area in its header. The v2/v3 external vectors remain
raw addresses; their meaning depends on the interpreter and extensions.

## Inspect a raw DDB

```sh
python3 -m tools.daad_ddb attached_assets/MYADVENT_1796137845799.DDB
```

The supplied 2,557-byte `MYADVENT` sample parses as DAAD v3 for Spectrum, with 1 object,
5 locations, 7 user messages, 86 system messages, and 10 processes. Its
absolute end address is `&8DFD`; subtracting the Spectrum base `&8400` gives
the exact file length `&09FD`.

The supplied 13,966-byte `PART1` sample parses as DAAD v1 for MSX, with 9
objects, 49 locations, 140 user messages, 63 system messages, and 17
processes. Its v1 end address is at offset 30 and resolves to the exact file
length from the MSX base `&0100`.

This prototype expects a raw DDB without a Commodore or +3DOS wrapper. It
validates the header, absolute pointers, machine byte order, and declared file
length.

## Location descriptions and exits

`DdbContentReader` uses the location-text and connection lookup tables to find
each record by its absolute address. A description is stored as bytes XORed
with `&FF`; the decoded newline byte ends the record. If the header has a
compression-table pointer, the reader scans the high-bit-terminated token
strings and expands token references after undoing the XOR. The returned value
is still a sequence of DAAD character-code bytes, not Unicode text; target
character conversion and rendering are a separate interpreter concern.

Connections are two-byte `(direction, destination-location)` pairs, followed
by `&FF`. The reader returns these as `DdbConnection` values, using
zero-based location indices.

## Objects and initial positions

Each object has a two-byte noun/adjective vocabulary-value pair. The
vocabulary table contains fixed seven-byte entries: five XOR-`&FF` characters,
the vocabulary value, and the raw word type. Values can have several
spellings/synonyms, so the reader returns all matching words of the appropriate
noun or adjective type rather than choosing one canonical spelling. The
current compiler samples identify noun type 2 and adjective type 3.

The initial-position array has one byte per object and a trailing `&FF`
terminator. Per the DAAD manual, values 0–251 are location numbers, 252 means
not created, 253 means worn, and 254 means carried. `DdbObject` preserves the
raw value and exposes the corresponding state.

The object-text lookup table at header offset 12 has one pointer per object.
Its descriptions use the same XOR-`&FF` encoding and optional compressed-token
references as other DDB text. Object-message substitutions should resolve this
description by object number rather than use the typed vocabulary noun; when
the message already supplies an article, remove the description's leading
`A`, `An`, or `The`.

The Master loader includes a hardware probe for the same path: after checking
the header it asks for a zero-based location and prints the expanded
description plus raw exit pairs. Unsupported/non-ASCII character codes appear
as `?` in that diagnostic listing.

Inspect selected records from a raw database:

```sh
python3 -m tools.daad_ddb path/to/game.DDB --location 0 --location 1
python3 -m tools.daad_ddb path/to/game.DDB --objects
python3 -m tools.daad_ddb path/to/game.DDB --message 0 --system-message 0
```

The supplied samples were decoded successfully: `MYADVENT` locations 1 and 2
read as “I'm at location number one/two” with the expected north/south exits.
The Spanish `PART1` descriptions also expand their compiler tokens; accented
characters remain DAAD character codes for now.

User and system messages use the same XOR terminator and optional token
dictionary as location text. `read_message(index)` and
`read_system_message(index)` use their respective lookup tables and also
return DAAD character-code bytes rather than Unicode.

## First BBC native interpreter slice

The Master 128 machine-code runtime now reads the supplied MYADVENT DDB from
banked extents, expands its 55 compressed tokens as needed, and resolves its
five-character vocabulary words. Its tested `LOOK` opening path runs the real
Process 0 startup, description, and exit-listing condacts, including the move
from the placeholder location to location 1. It does not copy the complete DDB
into resident RAM.

The native runtime starts Process 0 and follows the game's own process calls
and input loop. The number of processes is variable: process 9 has no special
meaning to the interpreter. `PARSE 0` gets input and skips to the next entry on
success, but continues the current entry on failure. `REDO` restarts the current
table; nested calls preserve both the caller's CondAct and next-entry cursors.
`RESTART` discards the call stack and restarts Process 0 without resetting game
flags. `DONE`/`NOTDONE` return a done/not-done result to the caller; completing
Process 0 returns to BASIC. The current parser scans up to 127 characters,
matching each word's first five characters against the DDB vocabulary.
It fills verb, two nouns, two adjectives, adverb and preposition in encounter
order, including typed DOALL exclusions such as `GET ALL EXCEPT BRIDLE`.
That encounter-order adjective rule describes the English/compatibility
profile. The Spanish build instead attaches an adjective to its preceding
noun and includes Spanish enclitic-pronoun handling, Flags 46/47 reference
maintenance, and the vocabulary-driven HABLA exception. Short-verb forms must
still exist in the DDB vocabulary. Both profiles share the same CondAct engine.
Overlong lines are rejected. Vocabulary type-5 conjunctions queue later main
clauses for PARSE 0, and quoted speech has a separate, consumed PARSE 1 stream
without keyboard input. This includes noun-only names used by both Maroland
games; see [secondary-parser evidence](daad-secondary-parser.md) for reference
comparisons and compatibility limits. General English pronouns/compound nouns
and full input-stream/recall/timeout support remain unfinished.

The runtime accepts Spectrum V1's short header and Spectrum V2/V3's extended
header. This is header and core execution support, not full compatibility with
every game or target machine. The uploaded V2 OBJTEST and DAWNPAT databases
reach their own parse loops in emulator checks; a full Spectrum comparison
remains separate. Their different process counts are game structure, not a
format-version distinction.

The emulated MYADVENT `SAY BILL` replies check location, flag 64, and the torch's
position. The first reply prints `hi` and sets flag 64. If the torch is carried,
the next reply prints `wow`, sets flag 64 to 255, and moves the torch to its
not-created position; a later reply prints `no more`. If the torch is elsewhere,
the reply instead asks `where torch` and leaves flag 64 unchanged. This remains
a narrow interaction, not a playable adventure: other response branches, most
game actions, and native `.BDG` drawing remain unimplemented. Unknown verbs and
nouns use MYADVENT system message 6, and commands with no matching response
after its conditions use system message 8. Unsupported condacts stop with an
explicit error. Emulator tests execute the assembled 6502 image against the
real DDB across two non-contiguous sideways-RAM banks; the separate synthetic
fixture now explicitly uses `PARSE` before nested `PROCESS`, `MESSAGE`, and
`DONE`, rather than depending on an interpreter-owned prompt loop.

### Completion status and process-return reference check

The process-return implementation was compared with the
[MSX2DAAD process engine and CondActs](https://github.com/nataliapc/msx2daad/blob/master/src/daad_condacts.c)
and the 1991 manual's `ISDONE`/`ISNDONE` descriptions. The completion flag is
live execution status, not a per-frame accumulated result:

- Entering a process clears it. `DONE` sets it; `NOTDONE` clears it.
- Ordinary implemented actions set it, so `ISDONE` can succeed before a
  process returns. A failed `MOVE` still counts as an action.
- `PARSE` clears it on both valid- and invalid-sentence paths.
- Conditions, `SKIP`, and `REDO` leave it unchanged. `RESTART` restarts
  Process 0 with done status set.
- Reaching a table's end or returning to a caller preserves the live status;
  it must not resurrect a caller's earlier result. The caller's CondAct and
  next-entry cursors are restored independently.

Regression fixtures in `tests/test_master128_process_loop.py` cover these
transitions, including nested empty/condition-only tables and explicit
`NOTDONE` after actions. The nested caller-cursor behavior already matched;
the live status and control-operation classification required corrections.
The later native DOALL work has its own fixtures in
`tests/test_master128_doall.py` and
[compatibility notes](daad-condact-status.md#doall-compatibility-and-verification).
Version-specific SYNONYM semantics remain outside this check.

### Implemented system-flag mapping and startup defaults

As specified in manual section 4.5, Flag 35 is the first adjective and Flag 36
is the adverb. The corresponding conditions and automatic object matching use
that mapping; automatic object matching must not use the adverb as an adjective.

Before Process 0 runs, Flag 37 defaults to 4 carried objects and Flag 52 to 10
weight units. Database initialization may override either value, including with
zero. `RESTART` preserves current values; a full initialization through
`EXIT` with a nonzero argument restores the defaults before rerunning Process 0.
Other unfinished system flags are to be implemented with the features that
read or maintain them, rather than claiming complete section 4.5 support.
Noun 2 and Adjective 2 (Flags 44/45) start undefined (255) for DOALL exclusion
matching. DOALL maintains Flag 50 and, for V3 only, the no-object bit in Flag 53.
