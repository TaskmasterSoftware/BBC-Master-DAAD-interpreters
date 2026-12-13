# Master 128 DAAD runtime prototypes

The current interpreter line is **V2+**: V2 compatibility plus
[SETAT](../../docs/daad-setat.md), the final added CondAct. SETAT is available
for every supported database version and changes bits in Flags 28–59 only.
Separate V3 text-only and raster interpreters are now available; they are not
additional V2+ features. Start with the repository's
[build guide](../../docs/building.md), [usage guide](../../docs/using.md) and
[version comparison](../../docs/versions.md). The longer notes below include
historical investigations and optional tests requiring separately supplied assets.
Final space compaction is complete; see the
[measured memory budget](../../docs/master128-interpreter-memory-budget.md).
Feature development on V2+ is closed.

For the maintained, version-aware implementation checklist, see
the [complete CondAct status table](../../docs/daad-condact-status.md).
Update that table whenever a CondAct or its shared helpers change.

The shared [BBC native extension contract](../../docs/daad-native-extensions.md)
documents V2 EXTERN/SFX hooks, CALL, stable inline-data helpers and the verified
original GFX no-op. SFX defaults to MOS SOUND/ENVELOPE flag blocks; foreign
machine code and sound-register sequences require an explicit BBC port.

`master128_memory_probe.bas` is a BBC BASIC V program for a BBC Master 128
or a compatible emulator.

It:

- selects MODE 132 (shadow MODE 4);
- reports `PAGE`, `HIMEM`, and the raw X/Y bytes returned by OSBYTE `&84` in
  MODE 132;
- calls OSBYTE `&44` to test for sideways RAM in ROM slots 4–7;
- calls OSBYTE `&45` to report pages already assigned to pseudo-addressed
  data, and OSBYTE `&FC` to identify the current language ROM;
- uses `USR` to capture OSBYTE's returned registers and pauses between report
  screens so the output remains readable on the 40-column display;
- does not change page allocations by default, and offers an optional one-bank
  test using OSWORD `&42` (66) absolute transfers.

## Running it

Load and run the BASIC listing on the Master 128. The status path does not
change page allocations or run the optional pattern test. OSBYTE `&44` is the
MOS's own sideways-RAM presence test. For the optional write/read test:

1. Run `*ROMS` and identify the current filing-system ROM and any other
   software using sideways RAM.
2. At the prompt, enter the active filing-system ROM ID. Enter `255` to skip
   all writes if you are unsure.
3. Select only a detected RAM bank not used by live code or data. The probe
   automatically excludes the current language ROM and banks already
   allocated for pseudo-addressed data.
4. Confirm the warning. It backs up 16 bytes at sideways address `&B000`,
   writes and verifies a deterministic pattern through OSWORD `&42`, restores
   those bytes, then checks restoration. The MOS performs the page selection
   for each absolute transfer.

The test is reversible during normal execution, but not power-failure-safe.
Do not run it on a bank containing the active filing system, another live
ROM, or valuable data. If OSWORD `&42` is unavailable, the program reports an
error and attempts to restore the saved bytes if a test had started.

The probe tests absolute transfers one bank at a time; it does not reallocate
banks or test pseudo-address transfers across bank boundaries. It also cannot
estimate the final interpreter's free memory until the interpreter and its
workspace sizes are known.

The Master MOS also supports pseudo-addressed sideways RAM through `*SRDATA`
and OSWORD `&42`; the four-page data range provides 65,472 bytes because 16
bytes per page are reserved for headers. Testing that contiguous transfer path
is a separate follow-up; this first probe deliberately leaves existing page
allocations unchanged.

## Bootable DFS base disks

Run `make -C src/master128 base-disks` to generate the two blank 80-track
single-sided templates in `generated-artifacts/master128-base-disks/`. This
uses the local jsbeeb Master BASIC ROM tokenizer to create runnable loader files.
They set DFS boot option 3 (EXEC) and contain `!BOOT` plus the matching
tokenized BASIC `LOADER`. `!BOOT` clears the screen and uses `CHAIN "LOADER"`,
so BASIC does not display the loader source before running it.

SHIFT+BREAK executes `!BOOT`, which starts BASIC, sets `PAGE=&0E00`, and
chains the tokenized `LOADER`. The V2+ image carries the V2+ loader;
the V3 image carries the raster loader by default. The DAAD Ready packaging
step can use the generated `loaders/v3text/LOADER` sidecar to replace V3
`LOADER` when using the text-only interpreter.
Both images are templates only: the packager adds `DAADRUN` and the selected
game assets in the DFS root.

The real-MOS boot check is `node tools/check_master128_base_disks.mjs`; it
tests V2+, V3 text, and V3 raster boot paths against jsbeeb's Master MOS and DFS.

## Minimal asset loader

`master128_asset_loader.bas` is the short, automatic game loader. The former
388-line inspection tool is preserved unchanged as
`master128_asset_diagnostics.bas`.

### Normal loading: automatic scan or numbered choice

1. Put the current runtime on the DFS disk as **`DAADRUN`**, the short loader
   as **`LOADER`**, and the game files in the DFS root directory on drive 0.
   Name the files with one shared stem followed by **`DB`** and **`GR`**:
   for example, `MARO1DB` and `MARO1GR`. The stem must be 1–5 characters so
   both files fit DFS's seven-character limit. A `.bas` listing must be
   entered/imported as a BBC BASIC program; renaming ASCII text does not
   tokenize it.
2. Load/run `LOADER` (or `CHAIN "LOADER"`).
3. The loader scans the root catalogue. One complete DB/GR pair starts
   automatically; if several pairs exist, choose one from the alphabetized
   numbered list. A DB without its non-empty GR companion is skipped.
   V2+ still requires GR even when it contains no location pictures because
   that file supplies the game's font.

The loader checks both files, capacity and the presence/size of `DAADRUN`,
transfers and read-back-verifies the assets, builds their combined extent map,
then loads and calls the interpreter automatically. There are no
inspection-index prompts, per-run bank-mask questions, manual `*LOAD` commands
or register values to copy. Native validation handles DDB/BDG formats; this
loader does not duplicate the diagnostic parser. Host BDG validation is still
recommended:
`python3 -m tools.bdg validate FILE`.

**One-time RAM setup:** line 30 sets `liveMask%=0`, matching the tested Master
whose filing-system/language ROMs do not occupy RAM banks 4–7. If other live
software uses any of those banks, set the corresponding exclusion bits
(bit 0 = ROM 4, bit 1 = ROM 5, bit 2 = ROM 6, bit 3 = ROM 7).
The loader still automatically excludes non-RAM banks, pseudo-data allocations
and the current language ROM. It also refuses to launch if MOS reserves RAM
above `&0E00`, where this native interpreter must load.
There is no overwrite confirmation: running
the loader authorizes replacement of the eligible banks' contents after
filename entry. Read-back verification does **not** preserve their old bytes.

DDB bytes grow upward from the lowest eligible bank; BDG bytes grow downward
from the highest, with 16 KiB splits and a 65,535-byte combined limit. Both
use 256-byte main-RAM transfer/verification buffers and OSWORD `&42`.

### Safe automatic launch and return

The loader sets `HIMEM=&7200`, assembles its small handoff at `&7200–&72EF`,
and places the map at `&7300–&733C`. Saved error-vector/stack bytes are at
`&72F0–&72F2`; original PAGE and the graphics flag are at `&7340–&7342`.
These addresses are outside the native resident allocation (`&0E00–&61FF`)
and the fixed font slot (`&7800–&7FFF`).

The handoff, not BASIC, executes `LOAD DAADRUN 0E00`, because that load destroys
the running BASIC program and variables. The normal loader supplies A=1 and
X/Y=`&7300` directly, and catches load-time BRK errors without following the
now-invalid BASIC error handler. On native return or load failure it restores BRKV,
acknowledges Escape, creates empty BASIC program headers at the original PAGE
and MOS user-memory base, and re-enters BASIC. The old loader program is not
resumed; use `CHAIN "LOADER"` for another run. No extra launcher file is needed.

The actual inline 6502 handoff is assembled and tested with simulated MOS
calls, including a destructive interpreter load, both map formats, failure
handling, and the real runtime running Dawn Patrol. This is **not** a full
BBC BASIC/MOS ROM execution test or hardware confirmation of the new loader.

### Separate V3 raster runtime

The V3 raster profile is separate from both the V3 text-only loader and the
V2+ `.BDG` reader. Build English and Spanish images with
`make -C src/master128 v3raster-profiles`. Copy the selected
`generated-artifacts/master128_interpreter_v3raster_<language>.bin` to the disk
as `DAADRUN`, and tokenize `master128_v3_raster_loader.bas` as `LOADER`.
Provide the game's `<stem>DB`, optional `<stem>GR`, and raw 2,048-byte `FONT`.
An optional `<stem>FN` overrides the shared FONT for the selected game; the
shared FONT remains required as a fallback, and an FN with the wrong size is
an explicit loading error. The loader discovers games from DB files and asks
for a number only when multiple stems are present.
The loader appends the GR extent after the DDB in sideways RAM; the runtime
checks the B3R1 header, directory, palettes, ranges, and every compressed row
before Process 0. A missing GR pack is valid; unmatched PICTURE IDs make the
PICTURE condition false.

MODE 1 records render through the BBC plot service, clipped to Window 0. MODE 2
records are checked as valid B3R1 data but are currently unavailable to
PICTURE because the required split-screen mode/timing support has not been
implemented. Validation uses the synthetic fixture and a 6502/MOS test
harness; physical-Master picture timing and screen appearance remain unverified.

### V3 external messages

Both separate V3 build families support native XMES (opcode 120), using the
Spectrum V3 byte-offset/text semantics. Their loaders automatically load an
optional `<stem>XM` alongside the DDB, required standalone FONT, optional
per-game FN override and optional raster GR. DDB, GR and XM share the same available sideways-RAM budget; XMES
printing does not access disk. V2+ is unchanged. See
[XMessage encoding, tools and tests](../../docs/daad-v3-xmessages.md).

Build a four-profile emulator test package with
`python3 -m tools.build_master128_xmes_package`. Its DFS disks contain a plain
numbered loader listing: use `*EXEC LOADER`, then `RUN`, and game name `XMES`.

### Diagnostic loader

Use `master128_asset_diagnostics.bas` when inspecting headers, locations,
connections, object descriptions, vocabulary or text tokens. It retains the
old bank-mask/confirmation/inspection prompts and printed manual launch
instructions. It is not the normal automatic launch path.

The host-side placement model and tests are in `tools/master128_memory.py`
and `tests/test_master128_memory.py`. The banked reader and DDB header parser
are in `tools/daad_ddb.py` and `tests/test_daad_ddb.py`. They mirror the
loader's extent mapping without accessing real memory.

## Native machine-code bootstrap

`master128_bootstrap.s` is the first native 6502 runtime image. It uses only
6502 instructions supported by the Master CPU and calls the MOS for character
output and OSBYTE `&84`; it is not a BASIC program. The `cc65` toolchain
provides `ca65` and `ld65`. Build it from the repository root with:

```sh
make -C src/master128 bootstrap
```

The raw image is written to
`generated-artifacts/master128_bootstrap.bin`. It is linked at `&0E00` for the
confirmed Master profile and must be loaded at that same address. After checking
with the memory probe that `PAGE=&0E00`, copy the file onto the Master disk as
`BOOT`, then enter:

```text
*LOAD BOOT 0E00
CALL &0E00
```

This deliberately uses RAM from `PAGE` upward, so save any BASIC program first.
After printing the report, it waits for one key and returns to the BASIC prompt.
On a `PAGE` or `HIMEM` guard failure it prints the actual value and the same key
prompt before returning. The V3 banner identifies this build. The bootstrap
refuses to report capacity if `PAGE` differs from its linked address or if MODE
132 reports a `HIMEM` below `&8000`.

The resident map for this profile is:

| Address range | Use |
| --- | --- |
| `&0000` to `PAGE-1` | MOS workspace and system variables; no resident allocation (normal subroutine and MOS calls use the shared stack transiently) |
| `PAGE` (`&0E00`) to `&77FF` | Resident machine code and future runtime workspace |
| `&7800` to `&7FFF` | Reserved 2 KiB active font |
| MODE 132 screen | Shadow RAM, separate from the main-RAM resident range |
| `&8000` to `&BFFF` | One selected 16 KiB sideways-RAM page; DAAD assets are mapped by bank and offset |

On the supplied Master the address window from `PAGE` to the font slot is
`&6A00` bytes. The current image is `&03ED` bytes, leaving `&6613` bytes before
future interpreter workspace, stack requirements, and live game state are
budgeted. This is an address-space estimate, not a final interpreter memory
budget. BASIC memory is only available for reuse after the machine-code runtime
takes control; do not assume its workspace is free while BASIC is still active.

The automated smoke test builds and executes the assembled image with a 6502
CPU emulator and stubs for the MOS character, key-read, and memory-query calls.
It checks the MODE 132 request, memory report, key-wait return, and safety
guards. This is not a full BBC emulator. The Master 128 hardware check has
confirmed the V3 report, `PAGE=&0E00`, `HIMEM=&8000`, and separate output lines;
the hardware key-return path was confirmed on the preceding V2 build. Run the
test suite with the optional test dependency installed:

```sh
uv sync --extra test
python3 -m unittest discover -s tests -v
```

The resident code, DAAD state, buffer, stack, MODE 129 renderer, and active-font
budgets are tracked in
[`../../docs/master128-interpreter-memory-budget.md`](../../docs/master128-interpreter-memory-budget.md).

The first runnable native interpreter slice is built with:

```sh
make -C src/master128 mode129
python3 -m tools.master128_native_smoke
```

The build prints the measured code/table and workspace sizes and checks that
the growth reserve and active-font slot remain protected. The historical
`interpreter` and `skeleton` targets still build the same image.

Separate `english` and `spanish` build targets now produce
`generated-artifacts/master128_interpreter_english.bin` and
`generated-artifacts/master128_interpreter_spanish.bin`. Run
`make -C src/master128 profiles` to build and budget-check both. The historical
`interpreter`/`skeleton` target and
`generated-artifacts/master128_interpreter_skeleton.bin` remain available for
existing tests and loader instructions.

The `DAAD_LANGUAGE_PROFILE` constants now select language handling at assembly
time. The compatibility `interpreter`/`skeleton` image defaults to English.
Spanish parser routines and their two workspace bytes are not included in the
English binary. Both binaries retain the same shared CondAct implementation;
neither is a complete interpreter yet, and actions must not be pruned based on
language or these two sample games.

The Spanish parser attaches adjectives to the preceding noun, without English
compound-noun merging. A recognized verb ending in `LO`, `LA`, `LOS` or `LAS`
inserts the saved noun/adjective from Flags 46/47 before later explicit nouns.
Thus a later explicit noun becomes Noun 2 and a third noun is ignored. Noun 1
IDs of 50 or more become the next stored object reference; proper-name IDs
below 50 and nounless commands do not replace it. Vocabulary pronouns (type 6)
also restore this pair when Noun 1 is empty. Queued clauses keep the reference.
V3 Flag 53 bit 2 suppresses enclitics for verb IDs 240–254; it does not affect
V1/V2 or lower verb IDs.

The Spectrum HABLA correction resolves the `HABLA` vocabulary entry's verb ID
at startup and exempts that verb from suffix inference. It does not hardcode
31: Maroland Part 2 uses 32. As manual §4.4.1 requires, short-verb suffix
synonyms and stressed/unstressed vocabulary forms remain the game author's
responsibility; the interpreter does not invent absent vocabulary entries.
These behaviors are CPU-tested in `tests/test_master128_spanish_parser.py`,
including both uploaded Maroland vocabularies and adjective-based automatic
object selection. This is not an original-Spectrum or Master hardware check.

To test the Spanish variant, copy
`generated-artifacts/master128_interpreter_spanish.bin` to the SSD as `DAADRUN`
instead of the English/compatibility binary; the loader and native entry
address are unchanged. With native INK/PAPER implemented, Maroland Part 1
reaches the first command prompt in Goil and Part 2 reaches its access-code
prompt in CPU tests. This is not a full play-through or a hardware check;
text accents and other unimplemented CondActs remain.

Spanish accent input/rendering and language-specific object-message articles
are not completed by this parser work. Accent rendering should reuse the font
library supplied with the graphics database where available. Maroland Parts 1
and 2 remain initial, expandable Spanish validation games.

The compatibility runtime image is
`generated-artifacts/master128_interpreter_skeleton.bin`; the companion DDB
fixture is `generated-artifacts/master128-native-smoke.DDB`. Both files are
generated and ignored by Git. Copy the runtime to the Master disk as `DAADRUN`
and the DDB as `SMOKEDB`; DFS filenames are limited to seven characters.

Copy `generated-artifacts/master128-test.BDG` as `SMOKEGR`. Run the short asset
loader and enter `SMOKE`; it opens both files and starts `DAADRUN` automatically.
The runtime copies the map before starting and reads DDB and `.BDG` bytes
directly from their sideways-RAM banks with OSWORD `&42`; it does not stage
either asset in resident RAM. The handoff supplies A=1 for this required
paired-asset map. Type `GO` and press Return; the nested process prints
`NATIVE PATH OK.` and Process 0 finishes, returning to BASIC. Escape while
waiting for input also returns.

This remains a partial interpreter, not a claim of complete DAAD compatibility.
Spectrum DDB versions 1, 2, and 3 are accepted; V1 reads its end pointer at
header offset 30, while V2/V3 use offset 32. Other machine IDs are still rejected.
The runtime starts Process 0 and follows the DDB's own `PROCESS`, `PARSE 0`,
`REDO`, `RESTART`, `DONE`, and `NOTDONE` execution. There is no separate host
command loop and no special response-process number. A child table returns to
its caller's next CondAct; finishing Process 0 returns to BASIC. An empty
Process 0 or a database containing only Process 0 is valid.

It reads MYADVENT and the uploaded V2 OBJTEST and DAWNPAT files from their bank
maps and expands compressed text without copying the DDB into main RAM.
`PARSE 0` scans up to 127 characters using five-character vocabulary matches.
It fills the logical sentence using the original V2 language-specific rules,
including conversion nouns, pronouns, English compounds, punctuation and
implied verbs in queued clauses. Unknown words do not invalidate a recognized
verb or noun. Success advances to the next entry; failure continues the current
CondAct list. Nonzero PARSE operands consume the independent quoted stream.
`INPUT stream options` selects command-echo windows, clearing/reprinting and
partial-line recall. TIME supports both first-character and inter-character
timeouts, preserving the prior sentence on expiry. See
[parser and INPUT evidence](../../docs/daad-parse-input.md).
Overlong commands are drained and rejected, not executed as truncated commands.
`DPRINT n` prints the unsigned little-endian value in Flags n/n+1 as decimal
(0–65535), without padding or an added newline. Its operand supports flag
indirection; valid pairs begin at 0–254. The manual leaves DPRINT 255 undefined.
This completes Dawn Patrol's `MES 25 / DPRINT 31 / MESSAGE 26` turn summary.
`END` then prints system message 13 and reads a reply: an initial matching
system message 31 returns to BASIC. With V2 databases other nonempty replies
re-enter Process 0 with HERE zero while retaining other flags and objects;
V1/V3 retain their previous fresh-start behavior pending original evidence.
`QUIT` prints system message 12 and compares the reply with system message 30:
a match continues the entry, otherwise it skips the rest of that entry.
QUIT is a condition, not an implicit END; the game chooses what follows it.
Both use the game's response letters (not fixed English Y/N), support edited
responses, discard queued clauses and bypass ordinary PARSE prompt selection
and TIME controls. V2 QUIT success sets ISDONE, leading spaces are significant,
empty replies keep waiting, and the database response initial is not uppercased.
V2 OK prints SM15 without adding a newline and then performs DONE.
Nonzero EXIT still resets flags, objects and startup video; V2 END does not.
Both preserve loaded assets and the BASIC caller. See
[original V2 evidence and verification limits](../../docs/daad-end-quit-original-v2.md).

`RAMSAVE` replaces a single volatile snapshot of all 256 flags and the game's
object locations. `RAMLOAD n` restores flags 0 through `n` inclusive and all
object locations; flags above `n` retain their live values. The limit supports
first-operand indirection, including a full 256-flag restore at 255. Restored
verb/noun flags are synchronized with entry matching. Successful operations
set ISDONE and execute the next CondAct: they do not rewind a process, cancel
DOALL, redraw the location, or restore a screen/palette. A game can follow the
load with RESTART or its own description process as appropriate.

If RAMLOAD is used before RAMSAVE, it discards queued clauses and skips the
rest of the current entry without changing flags, objects or live ISDONE.
That fallback, ordinary/indirect partial restores, overwrite/repeated-load
behaviour, nested callers and warm RESTART survival have same-DDB comparisons
with the supplied original English Spectrum V2 binary. Other versions use
the same fallback provisionally, without an independent original comparison.
The 512-byte resident buffer (256 flags, 255 possible locations and one
validity byte) survives warm RESTART, END replay and nonzero EXIT. A fresh
native CALL invalidates it. Snapshot storage is separate from startup-cleared
runtime workspace, and no disc file or sideways-RAM asset allocation is used.

`SAVE` and `LOAD` prompt for a persistent filename in the active MOS filing
system's current directory: `FILE (DAADSAV): ` in English or
`FICHERO (DAADSAV): ` in Spanish. Enter **1–7 letters or digits**, followed by
Return. Lowercase is converted to uppercase; MOS's normal line editing works.
Paths, drive/directory prefixes, spaces, punctuation and wildcards are rejected,
not truncated or interpreted as filing-system commands. The conservative leaf
name limit works on both DFS and ADFS. For example, SAVE with `START`, later
SAVE with `CAVE2`, then LOAD with `START` keeps two independent checkpoints.
Saving under an existing name replaces that file without another confirmation.

**Press Return without typing a name to use `DAADSAV`.** Existing single-slot
files remain loadable with no conversion: LOAD, then Return. To copy an old
save to a new slot, load it this way, then SAVE with a new name.
Escape cancels the operation and skips the rest of that process entry.
Filename input is independent of PARSE's TIME options, command line and
queued quoted/main clauses. A successful SAVE otherwise continues silently.

Each file contains the 256 flags and the current positions of the game's
actual objects. Its unchanged catalogue metadata identifies the save format
and DDB profile. LOAD checks file type, metadata and exact length, then uses
MOS OSFILE verification and reads into temporary storage. Only a fully
successful read is committed to the live flags and objects, including when
a filing-system error occurs partway through the read. Temporary storage
reuses idle graphics-fill workspace, not the volatile RAMSAVE snapshot.
A missing, invalid or unverifiable file reports `NO VALID SAVE`
(`NO HAY PARTIDA VALIDA`); an invalid name reports `INVALID FILENAME`
(`NOMBRE NO VALIDO`); a filing-system error reports `FILE ERROR`
(`ERROR DE FICHERO`). These failures skip the rest of the current entry,
discard queued input and leave the live flags and object positions intact.
MOS error handling is restored after every file operation, so another SAVE
or LOAD can be attempted. A failed SAVE does not guarantee preservation of
an existing file if the filing system has already begun replacing it.
Files survive leaving the game, but do not include parser queues,
process/DOALL state, video state or the volatile RAMSAVE slot.
Both profiles and DDB V1–V3 are CPU-tested; real DFS/ADFS media and Escape/error
recovery on a physical Master have not been verified.

`RESET` (127) silently restores every actual object's position from the banked
object-start table and recomputes Flag 1 from carried (254) objects only.
Worn (253), not-created (252) and container positions are copied unchanged.
It sets ISDONE and continues the current CondAct list, including nested
processes and active DOALL; iteration keeps its cursor and searches the
restored live positions. It preserves all other flags, the player's location,
the referred-object snapshot, queued clauses and any RAMSAVE snapshot.
Startup shares only this small banked-copy helper, not game initialization;
there is no additional resident table or workspace.

Same-DDB original English Spectrum V2 execution confirms restoration,
reference preservation, nonempty ISDONE/continuation, nested DOALL and RAM
snapshot interaction. Two deliberate differences satisfy the native RESET
contract: original V2 **adds** the initial carried count to live Flag 1 on
each RESET, and zero-object RESET ends the harness's Process-0 execution
without running following CondActs or caller continuations. Native RESET
instead recomputes Flag 1 (including zero) and always continues.
See [RESET evidence](../../docs/daad-reset.md) and
`tests/test_master128_reset.py`. Native V1–V3/both-language CPU checks are
not independent original V1/V3, original Spanish or physical Master evidence.

`DROPALL` is a separate, silent bulk action: all carried (254) and worn (253)
objects are placed at the current location, and Flag 1 is cleared even if no
objects move. It preserves other object positions (including container
contents), current-object metadata and queued clauses, sets ISDONE and
continues without cancelling nested processes or DOALL. It does not run each
object's DROP/REMOVE checks or print individual responses. Same-DDB original
English Spectrum V2 comparisons cover these side effects and boundary counts.
This is not a replacement for a game's DOALL-based `DROP ALL`; Dawn Patrol's
existing command follows that separate path and remains unchanged.

For a self-checking database that executes DROPALL directly on the Master,
see the [DROPALL hardware-test instructions](../../docs/master128-dropall-test.md).
Generate its `DROPALL.DDB` with `python3 tools/master128_dropall_test.py`.

For a separate self-checking RAMSAVE/RAMLOAD hardware database, see the
[RAM snapshot hardware-test instructions](../../docs/master128-ram-test.md).
Generate `RAMTEST.DDB` with `python3 tools/master128_ram_test.py`; it checks
full/partial restores, the inclusive 254/255 boundary, overwrite and repeated
loads. Automated CPU checks do not constitute physical Master confirmation.

BBC Delete (`&7F`) and backspace (`&08`) remove the last character from
both the displayed line and the parser's buffer. They cannot erase the `>`
marker on an empty line. Once a line has exceeded the 127-character limit,
editing does not make its truncated buffer executable; that line remains
rejected when Enter is pressed.
Vocabulary type-5 conjunctions retain later clauses for the next DDB-driven
`PARSE 0`; `NEWTEXT` and `RESTART` discard the remaining main clauses.
Quoted `PARSE 1` speech has an independent, consumed clause stream, including
noun-only names, and never prompts. Both Maroland games now accept genuine
dialogue; see [secondary-parser evidence](../../docs/daad-secondary-parser.md)
for original V2 comparisons and queue ownership. English pronouns/compounds,
INPUT window options, partial-line recall and inter-character timeouts are
implemented; see [parser evidence](../../docs/daad-parse-input.md).
Every nonzero PARSE operand selects the secondary stream, as in original V2.
MYADVENT and the V2 samples reach their own input loops. On startup
they display their initial text and wait for a key; enter
`LOOK` to repeat the starting location. The native
input prompt first prints the system message selected by Flag 42. With Flag
42 zero, the shared clock-seeded eight-bit pseudorandom generator selects messages 2–5.
It then prints a newline and the existing `> ` marker; the MOS input cursor
remains unchanged. Queued clauses do not print a second prompt. Missing
selected messages are data errors, not a reason to substitute English text.
ANYKEY prints the game's message 16 before waiting. PAUSE does not print a
response: V1/V2 and nonzero V3 values use the MOS centisecond clock, while
V1/V2 PAUSE 0 waits 256 centiseconds. Native V3 PAUSE 0 waits for a key and
stores its code in Flag 60, clearing Flag 61.

`RANDOM flagno` writes an unbiased inclusive 1–100 draw, sets ISDONE and
continues. It supports direct/indirect destinations 0–255, synchronizes
logical-word caches and uses the checked flag writer: HERE accepts only
values below the room count, otherwise reporting GAME ERROR 1.
`CHANCE percent` continues when the draw is at most its direct/indirect
unsigned operand, otherwise skipping the current entry without changing
ISDONE. Thus 0 never succeeds and 100–255 always succeed.

Both share the prompt generator's private byte. It seeds once on first use
from the MOS clock, never sticks at zero, and rejects excess raw values before
folding onto 1–100 to avoid modulo bias. Explicit prompts do not draw.
Warm RESTART and RAMLOAD do not reset this stream; full initialization does.
RAMSAVE remains only the flags/object snapshot. Original English Spectrum V2
comparisons, full-cycle native CPU tests in both profiles/V1–V3, and measured
budgets are documented in [RANDOM/CHANCE evidence](../../docs/daad-random-chance.md).
These checks do not claim identical machine-specific sequences or hardware
confirmation.

`SET`, `CLEAR`, `PLUS`, `MINUS` and `LET` write flags, including the system
flags, and keep cached verb/noun matching synchronized. `ADD`/`PLUS` saturate
at 255; `SUB`/`MINUS` saturate at zero, matching both original V2 language
builds. HERE checks are CondAct-specific: LET and arithmetic reject invalid
room values, while SET may write 255. `MODE` selects the per-window upper glyph
set and More suppression without changing BBC MODE 129. Normal paging uses
the game's SM32, with TIME-controlled expiry when enabled. Generic
MESSAGE/MES/SYSMESS object substitutions and their newline differences are
implemented. See [output behavior and original evidence](../../docs/daad-output-modes.md)
for the source comparisons, BBC prompt clipping and reproducible flat
English/Spanish hardware packages.

The native
condact set includes the conditions, state changes, `DESC`, `MOVE`, and process
calls used by this path, plus `CREATE`, `DESTROY`, `PLACE`, `SWAP`, `GET`, and
`DROP` for object state. `AUTOG`, `AUTOD`, `AUTOW`, and `AUTOR` now resolve
matching objects before calling the corresponding explicit action.
`AUTOG` and `AUTOD` also search the remaining object locations if their
three preferred sources contain no match. An object found elsewhere (including
not-created objects) becomes the referred object, but is not moved; the game
supplies SM26 for AUTOG or SM28 for AUTOD. A recognised noun/adjective naming
no object instead uses SM8 and clears the referred-object snapshot. A missing
noun cannot select an unnamed object and uses SM26/28 with a cleared snapshot.
All these failures discard queued clauses and finish the current process,
while allowing an owning DOALL to continue. Original English Spectrum V2
comparisons cover these distinctions; native V1–V3 tests cover both language
builds, without claiming independent original V1/V3 confirmation.
AUTOG's primary matches still inherit GET's documented weight/count-limit
priority and recursive-container-weight limitations.
For the self-checking `AUTOACT.DDB` hardware test and its command sequence,
see the [AUTOG/AUTOD test instructions](../../docs/master128-auto-test.md).

`PRINT flagno` prints one unsigned flag as decimal (0–255), with no leading
or trailing spaces or added newline. It supports indirection and Flag 255,
leaves flags unchanged, sets ISDONE and continues the current entry.
`DPRINT flagno` shares its converter but reads a little-endian flag pair
(0–65535); valid pairs start at Flags 0–254. Neither action cancels DOALL.
The [PRINT hardware test](../../docs/master128-print-test.md) shows expected
and actual numbers on two paused pages; generate `PRNTEST.DDB` with
`python3 tools/master128_print_test.py`.

The `ADJECT2` condition compares its operand with Flag 45,
including 255 for an absent second adjective; it supports indirection and
preserves ISDONE. A mismatch skips the rest of that process entry.

`ISNOTAT objno locno` is the inverse of `ISAT` for valid objects. Its
second operand stays literal, with 255 meaning HERE (Flag 38); indirection
applies only to the object operand. Both conditions leave object positions,
the referred-object snapshot and ISDONE unchanged. Invalid object references
fail either condition.

`WHATO` silently resolves Noun 1/Adjective 1 using carried, worn, HERE, then
anywhere priorities, taking the lowest matching object index within each
priority. The final search includes defined not-created and contained objects.
An absent adjective is a query wildcard; a missing noun never matches unnamed
objects. An unmatched search selects null (255) and clears Flags 54–59.

`SETCO objno` and every shared selector caller snapshot Flag 51 and Flags 54–59:
live position, true recursive saturated weight, container/wearable masks, and
low/high user attributes. V1 has no user-attribute table. Zero-weight containers,
depth limits and cycles follow WEIGH's rules, independently checked on original
English Spectrum V2 before sharing the helper.

`PUTO locno` silently moves the referred object without selecting it again.
Even manually overridden metadata remains untouched. The direct/indirected
operand resolves 255 to HERE; every other byte, including undefined room
numbers, is accepted, unlike PLACE. Flag 1 tracks live carried transitions;
GET/WEAR capacity checks and response messages are not applied.

Original V2 writes a sentinel slot for null-reference PUTO, even adjusting
Flag 1. Native code isolates that slot in one reused scratch byte instead of
overwriting adjacent state; repeated null moves retain the same count behavior.
Other invalid object references fail safely rather than reproducing unchecked
memory writes. These actions set ISDONE, preserve sentence fields/queued input,
and continue nested processes/DOALL without changing its private cursor.
See [object-reference evidence](../../docs/daad-object-reference.md).
Both builds/native V1–V3 are CPU-tested; only original English V2 was compared,
not original V1/V3/Spanish or a physical Master.

`WEIGH objno flagno` writes an object's true weight to the destination flag.
It includes nested container contents, saturates at 255, and treats a
zero-weight container and its contents as weightless. Original English V2
tests establish the cutoff: nine container nodes contribute, with an ordinary
leaf allowed at level ten; a container at that level contributes zero.
The object operand supports indirection; the destination stays literal,
including Flag 255. A HERE (Flag 38) destination accepts valid room numbers;
an out-of-range value reports GAME ERROR 1.
WEIGH preserves object locations and the referred-object snapshot, sets
ISDONE, and continues nested processes/DOALL. It uses existing scratch and
bounded CPU-stack recursion without a new resident workspace.
The existing GET/TAKEOUT recursive-capacity limitations remain separate.

`WEIGHT flagno` writes the true combined weight of carried and worn objects.
It counts only top-level carried/worn roots and includes their nested contents
through WEIGH's bounded helper, so contents are not counted twice. Zero-weight
containers suppress their contents, the combined total saturates at 255, and an
empty inventory (including a zero-object game) produces zero.
Its destination supports indirection, including Flag 255 and aliases of the
pointer flag; an out-of-range HERE (Flag 38) value reports GAME ERROR 1.
Valid room values are accepted. Logical-word
destinations remain coherent for subsequent entry matching. Apart from the
explicit destination, flags, referred-object metadata and object positions are
unchanged. WEIGHT sets ISDONE and continues processes/DOALL without applying
carrying limits. It reuses existing scratch without a new resident allocation.
Both language builds/native V1–V3 and identical-database original English V2
comparisons are covered by `tests/test_master128_weight.py`; these are CPU
checks, not a physical-Master confirmation. This does not fix the separate
GET/TAKEOUT capacity-check limitations.

All five copy actions are dispatched in both builds:

- `COPYOF object flag` copies an object's position to a flag without selecting it.
- `COPYOO source-object destination-object` copies the source position.
- `COPYFO flag object` copies a flag's value to the object's position.
- `COPYFF source-flag destination-flag` copies one byte between flags.
- `COPYBF destination-flag source-flag` reverses the flag-copy direction.

Only the first operand supports indirection, so COPYBF can indirect its
destination while keeping its source literal. Object copies validate indices;
flag copies support indices 0/255 and self/alias copies. COPYOO/COPYFO capture
their source before selecting the destination, retain its **pre-move** snapshot
and adjust Flag 1 for carried transitions. They allow undefined room numbers
and container positions, without PLACE's room/HERE conversion. COPYFO value
255 instead reports GAME ERROR 2 before selection; COPYOO copies even that
source byte unchanged, matching original English Spectrum V2.

The common copy/weight writer synchronizes logical words and accepts a HERE
destination only when the value is below the room count. Original comparisons
corrected the earlier assumption that all writes to Flag 38 were forbidden.
Writing Flag 63 does not select another window. All five actions set ISDONE
and continue nested processes/DOALL without responses or capacity checks.
COPYOO/COPYFO share SETCO's completed recursive snapshot weight for nonempty
containers, including its zero-weight, saturated and bounded-depth semantics.
`tests/test_master128_copy.py` covers both profiles/native V1–V3, original V2
comparisons, all flag byte values, bounds, aliases, error timing, bank splits
and nonempty-container snapshots. This is not a physical-Master confirmation.

`DOALL` now implements object iteration for commands such as `GET ALL` and
`DROP ALL`, maintaining Flag 50 and the selected object's noun/adjective.
It survives nested process calls; DONE, NOTDONE and table exhaustion continue
the owning loop. Nesting a second DOALL reports Game Error 4. Count-limit
failures in GET/TAKEOUT cancel the loop; restart cancels it too.
Typed Noun-2/Adjective-2 exclusions now work wherever the DDB vocabulary
provides the words, including Dawn Patrol's `GET ALL EXCEPT BRIDLE`.
Adjectives fill their own first/second slots, not inferred English noun
phrases; see the checklist's parser notes. Empty searches follow the reference
runtime's NOTDONE behavior; see the
[compatibility note](../../docs/daad-condact-status.md#doall-compatibility-and-verification).

For a Dawn Patrol hardware check, replace `DAADRUN` on the SSD with the latest
`generated-artifacts/master128_interpreter_skeleton.bin`, keeping the current
short asset loader. Put the DDB on disk as `DAWNPDB` and its graphics/font
bundle as `DAWNPGR`, then enter `DAWNP` in the loader. Acknowledge the opening
screen, then enter `E`, `E`, `GET ALL`, `I`, `DROP ALL`, `I`.
Both saddle and bridle should be taken, listed, dropped and absent from the
final inventory. Also try `GET ALL EXCEPT BRIDLE`, `I`, `GET ALL`,
`DROP ALL EXCEPT BRIDLE`, `I`, `DROP ALL`: the first exclusion takes only
the saddle, the second leaves only the bridle carried, and the unqualified
commands clear the previous exclusion. These exclusion paths are CPU-tested,
not yet newly confirmed on the Master. Unsupported CondAct numbers in the runtime error are printed
in hexadecimal: the former `55` error was DOALL, opcode `&55` / decimal 85.

`LISTOBJ` and `LISTAT` list object descriptions and set the LISTED flag.
`GET`/`DROP` and `WEAR`/`REMOVE` update object positions and Flag 1, check
Flag 37's carried-item limit where applicable, and print the DDB's standard
system messages. An object-message underscore now resolves the object's DDB
description, strips a leading `A`, `An`, or `The` when the message supplies its
own article, and preserves descriptive text such as `(lit)`. It also avoids an
extra message period when the description already contains one. Failure
wording is taken from the database: REMOVE uses SM50 for an object
carried/here and SM23 for an object elsewhere; WEAR uses SM49 for an uncarried
object here and SM28 for one elsewhere. Container responses compose SM44/45/52,
the container's description and SM51 as one response, preserving the selected
action object's Flags 51/54–59. See `tests/test_master128_system_messages.py`
for custom-language messages, fixed/random prompts, queued clauses and
container punctuation across the supported DDB versions.

Object weights
come from the low six bits of the DDB attribute table and still count while an
object is worn. `CREATE` places an object at the current location, `DESTROY`
makes it absent, and `SWAP` exchanges two objects' positions; each keeps Flag 1
synchronized with carried objects. `PUTIN` stores a carried object at the
referenced container location and lowers Flag 1. `TAKEOUT` retrieves an object
stored at that location, checks Flag 37 and Flag 52, and raises Flag 1. Both
actions validate their object and location references and use the DDB's standard
object-action failure messages. Nested-container weight is not implemented.
The native runtime starts in four-colour shadow MODE 129 even without a BDG.
The default global palette is Black, White, Yellow, Blue, represented by BBC
physical colours `[0,7,3,4]`. Text starts with INK 1 and PAPER 0. Both
CondActs wrap their byte operand modulo four, as on the CPC: 4 selects pen 0,
5 selects pen 1, and 255 selects pen 3. First-argument indirection wraps after
reading the flag. This is logical-pen selection, not Spectrum colour mapping.
Ordinary CondActs and vector SET_INK/SET_PAPER use independent pen state.
Eight text windows now retain geometry, cursors, SAVEAT checkpoints and pens
independently. CLS clears only the selected rectangle using its PAPER. WINDOW,
WINAT, WINSIZE, CENTRE, PRINTAT, SAVEAT and BACKAT use the MOS 40x32
eight-pixel-cell grid. Game text and typed command echo use the default BDG
font, copied in full to `&7800–&7FFF` and installed in Master MOS character RAM.
All eight bits of every glyph row are retained. Existing six-pixel font
descriptors also display in eight-pixel cells. DAAD accents (16–31), forced
space (127), and the alternate character set (`\g`/`\t`, codes 14/15) select
the game's glyphs, not a hardcoded Spanish table. Text controls 11/12 clear
the selected window or wait for a key; 0–15 are controls, not ordinary glyphs.
Character-set selection is retained per window. Both normal and interpreter
error exits restore the MOS font. Vector TEXT/SHADE use their entry-specific
font without changing the default game-text font. Native text services retain
the flashing input cursor, eight-pixel DELETE, wrapping, and scrolling.
CPU tests cover both languages/all DDB versions. The user confirmed the
English/Spanish BDG font tests and a T1 picture/scroll diagnostic on their
physical Master; that does not verify every graphics command. Flag 63 reports
the selected window but writing it does not switch windows. See
[`docs/master128-text-windows.md`](../../docs/master128-text-windows.md) for
clipping rules, original V2 evidence and a physical Master probe/checklist.

The native runtime accepts the loader's combined DDB/`.BDG` extent map; the
normal loader requires both files. `PICTURE` (condact 84) buffers an entry and
succeeds for kind-0 locations; an absent ID or kind-1 subroutine skips the
current entry. Missing IDs retain the prior buffer; subroutines are buffered
despite the false condition. `DISPLAY 0` (condact 28) installs the picture's four BBC
physical colours and runs the full v2 command set: movement, plotting,
lines, fills, shades, blocks, glyph text, pen changes and subroutine calls.
Drawing is clipped to the picture window in shadow MODE 129. The native
renderer and host reference tests cover all commands; the user has also
confirmed the corrected T1/T2 filled and outline packages on their Master,
but that is not a physical test of every format edge case.

For locations, DISPLAY installs/homes the picture window in the current
stream and clears it to the picture's paper; a nonzero value only clears.
Buffered subroutines instead draw from the previous vector endpoint using
the live stream's window/pens, for every DISPLAY value and without clearing.
Flag 29 controls pictures-off, post-location key waits and deferred palette
installation; its graphics-available bit is set at fresh initialization.
See [V2 evidence](../../docs/daad-display-picture-time.md).
DISPLAY does not reselect the mode: doing so would clear
unrelated text/pixels. Installing another picture palette globally recolours
existing pixels while preserving their logical pen values and selected text
INK/PAPER. PICTURE alone does not install a palette. Full EXIT resets the
default palette and text pens; RESTART preserves them. Explicit palettes in
existing BDGs remain unchanged. New pictures default to `[0,7,3,4]` with
drawing ink 1/paper 0. The current file contract is
[`BDG v2.0`](../../docs/daad-bbc-vector-format-v2.0.md): native 320×256 pixel
coordinates, arbitrary TEXT anchors and rectangle boundaries, packed ninth
coordinate bits and flags. PLOT/LINE/FILL use three bytes and TEXT/SHADE four.
V1 files must be regenerated; no compatibility decoder is included.

### Comparing the uploaded Spectrum V2 files

Build with `make -C src/master128 interpreter`, then copy the runtime image as
`DAADRUN`. Put `objtest_1796211680197.ddb` on the DFS disk as `OBJTEDB`, and
`DAWNPAT_1796239200584.DDB` as `DAWNPDB`. This is the later, complete
Dawn Patrol supplied and confirmed working on the Spectrum; the earlier
`dawnpat_1796211680199.ddb` upload was incomplete. These are different files from the
earlier generated object-action test fixture. Select either uploaded DDB in
the short loader by entering `OBJTE` or `DAWNP`. Each stem also needs a
matching no-picture BDG (`OBJTEGR` or `DAWNPGR`) with the font to use for that
game. For parser/command tests without a matching font, the small
`generated-artifacts/master128-test.BDG` bundle can be copied under those
matching names.

For OBJTEST, dismiss the introductory screen, then compare `LOOK`,
`REMOVE COAT`, `WEAR COAT`, `DROP TORCH`, and `GET TORCH` against the Spectrum.
The initial states are torch carried, coat worn, chest in location 1. DAWNPAT
has emulator startup, `LOOK`, conversion-noun direction and east/west route
checks, not a verified full-game walkthrough.
The test harness can run these DDBs without a graphics bundle, but the normal
Master loader requires the matching `GR` file.

### Trying MYADVENT on the Master

Use the shared stem `MYADV`: copy the DDB as `MYADVDB` and its graphics bundle
as `MYADVGR`. Keep `DAADRUN` on the disk as well. Rebuild the interpreter,
copy the new `generated-artifacts/master128_interpreter_skeleton.bin` to the
Master as `DAADRUN`, then:

1. Run the short asset loader and enter `MYADV`.
2. The loader opens both files and starts `DAADRUN` automatically.
3. Press a key after the initial `EMPTY DATABASE - DAAD V2.` text appears.
   Type `LOOK` and press Return.
4. At the next prompt, type `SAY BILL` four times. With the supplied initial
   state, the replies should be `hi`, `wow`, `no more`, and `no more`. The
   second reply moves the carried torch to its not-created state.

The opening output uses the MOS `OSNEWL` routine for line breaks. On the
40-column display, the room description wraps naturally; the exits heading,
direction, and next prompt appear on separate rows:

```text
I'm at location number one. A road leads
 north.

Visible exits:
north

I can't do that.

What should I do now?
>
```

The prompt wording above is one possible database-selected prompt.

Escape returns to BASIC. The runtime supports several state-dependent
`SAY BILL` replies: `hi`, then `wow` when the torch is carried (moving it to
MYADVENT's not-created state), or `where torch` when it is elsewhere; after
the `wow` branch, later replies are `no more`. The emulator also tests the
`where torch` branch with the torch initially at the current location. Most
other response branches and gameplay commands are not implemented, so
recognized vocabulary does not imply that every action works.
`LOOK` displays the room and exits, then shows `I can't do that.` because the
DDB has no matching response-process entry for that verb.
The emulator models the 40-column screen, line wrap, form-feed clear, and MOS
`OSNEWL` behavior; still copy this rebuilt image to the Master and check the
physical display.

The fixture also retains a nested `PROCESS` test for the 10-call/8-byte-frame
stack. A bounded 32-byte cache keeps sideways-RAM reads within each DDB extent
and bank boundary; the MYADVENT opening uses about 159 OSWORD reads in the
emulator.

The linker map reports code, static tables, and runtime workspace separately.
The build fails if code and tables exceed 16.5 KiB or resident allocations exceed
21,504 bytes, preserving the 4 KiB growth reserve. The emulator tests cover the
real MYADVENT opening, the nested-process limit, and explicit unsupported-data
paths. The `skeleton` target remains as a compatibility alias for this runtime.

## References

- Acorn, *Master Series Reference Manual, Part 1*, §D (OSBYTE calls) and §G.7
  (sideways RAM and OSWORD 66).
- Dickens & Holmes, *The New Advanced User Guide*, §§6.6, 12, and 17.2.

