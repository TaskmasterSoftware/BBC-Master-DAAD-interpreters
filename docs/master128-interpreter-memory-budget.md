# BBC Master 128 DAAD interpreter memory budget

This is the resident-memory sizing target for the native 6502 interpreter.
Text and graphics startup use MODE 129 (shadow MODE 1), sharing four logical
palette pens even for text-only games. It separates confirmed hardware
limits from estimates that must be checked against the assembled interpreter.

## Current linked measurements

V3 compatibility close-out (2026-12-05), from the linked maps:

| Build | Language | Code + tables / 16,384 | Code/table headroom | Workspace | Total / 21,504 |
| --- | --- | ---: | ---: | ---: | ---: |
| Frozen V2+ | English | 16,152 | 232 | 4,769 | 20,921 |
| Frozen V2+ | Spanish | 16,368 | 16 | 4,771 | 21,139 |
| V3 text | English | 12,472 | 3,912 | 2,497 | 14,969 |
| V3 text | Spanish | 12,678 | 3,706 | 2,499 | 15,177 |
| V3 raster | English | 15,960 | 424 | 2,701 | 18,661 |
| V3 raster | Spanish | 16,166 | 218 | 2,703 | 18,869 |

The V3-only list/parser corrections add no workspace. All six budget checks
pass, including the protected growth/loader/font reservations. Both V2+
images retain their frozen hashes. The frozen totals include the earlier
approved V3 compatibility changes made after the historical audit below.

### Historical post-SETAT compaction audit

V2+ space audit after SETAT (2026-12-04):

| Profile | Code | Tables | Code + tables | Workspace | Total | Code/table headroom |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| English | 16,012 | 80 | 16,092 / 16,384 | 4,769 | 20,861 / 21,504 | 292 |
| Spanish | 16,228 | 80 | 16,308 / 16,384 | 4,771 | 21,079 / 21,504 | 76 |
| Historical skeleton (English) | 16,012 | 80 | 16,092 / 16,384 | 4,769 | 20,861 / 21,504 | 292 |

These are the final build-map totals. Later measurements in this document
describe earlier implementation stages, not additional available space.
The post-SETAT baseline was 16,156 / 16,372 code/table bytes and
4,776 / 4,778 workspace bytes in English / Spanish. The final audit saves
**64 code bytes and seven workspace bytes per profile**, or 71 resident bytes.
Spanish remains the limiting profile, now with 76 code/table bytes available
and 425 bytes below the resident ceiling; English has 643 resident bytes free.

Measured shared-code reductions:

| Change | Code bytes saved per profile |
| --- | ---: |
| Return the attribute flag index in X; reuse the existing graphics bit-mask table in reverse order | 17 |
| Share glyph-reader success/error cleanup, preserving carry | 16 |
| Tail-call MOS key input after flushing pending text | 1 |
| Share next-entry cursor copying and remove a redundant dispatch jump | 15 |
| Share cached verb/noun refresh after LOAD, RAMLOAD and extension callbacks | 15 |
| **Total** | **64** |

The workspace audit removes only seven unreferenced one-byte scratch
allocations: three in parser workspace and four in graphics/I/O workspace.
The seven-byte text-context copy, BDG directory layout, window arrays and
other live indexed layouts remain intact. Static tables remain at 80 bytes;
the attribute helper reuses a table already needed by shaded graphics.
The main source and all four includes were checked for shared code, tables,
unused workspace and short-branch opportunities. No blanket branch conversion
or speculative scratch-buffer overlap was applied.

Every supported CondAct, error check and capacity remains in place, including
the 127-character input limit, eight windows, eight extents, ten nested
PROCESS calls, ten graphics-call frames, 512 fill-span records and 512-byte
RAM snapshot. The 4 KiB growth reserve at `&6200–&71FF`, 1.5 KiB loader reserve
at `&7200–&77FF`, and 2 KiB font slot at `&7800–&7FFF` remain protected.
Neither linker limits nor budget-checker limits were raised.

Reproduce the final builds and per-map budget checks with:

```sh
make -C src/master128 profiles skeleton
for profile in english spanish skeleton; do
  python3 src/master128/check_master128_budget.py \
    generated-artifacts/master128_interpreter_${profile}.map
done
env -u DAAD_FULL_FILLED_GRAPHICS_TESTS \
  uv run --extra test python -m unittest discover -s tests -v
```

Exhaustive filled-art checks remain opt-in via
`DAAD_FULL_FILLED_GRAPHICS_TESTS=1`; the default suite retains representative
real scenes and synthetic rendering/error-boundary tests.
Final verification: all three targets built and passed the budget checker;
the full default suite ran **774 tests in 524.375 seconds**, with **OK
(skipped=1)**. The single skipped test was the opt-in exhaustive filled-art
matrix. The historical skeleton image also matches English byte-for-byte.
These measurements do not establish physical-Master rendering speed or
hardware compatibility for every path.

**V2+ feature development is closed.** SETAT remains its final added CondAct.
This space audit adds no features; V3 is a separate future interpreter.

The prior extension work adds only seven code/table bytes and five workspace
bytes per profile overall. A single tagged CondAct table dispatches conditions
and actions, eliminating the second condition-dispatch table and redundant
status-classification scans. Object-attribute reads, graphics colour selection
and token/text reads share their existing implementations, while extent-map
length calculation uses bounded arithmetic.

Earlier reductions preserve picture/subroutine lookup, explicit bounded reads
and all drawing commands. The bundle identity is checked when its mandatory
font is loaded. Clipping uses the same native pixel bounds, emitted through one
indexed loop. Physical rendering speed has not been remeasured. Indexed
banked-pointer lookup, text-context copying, arithmetic storage and BDG
directory reads were shared to fit prior features without raising any budget.
Both profiles retain the full implemented CondAct set.

The BBC extension interface borrows six zero-page bytes only during a call,
restoring their previous values and the MOS ROM selection afterwards.
It executes code in place rather than allocating an extension-code buffer.
It does not release any of the protected growth, loader or font reservations.

## Confirmed resident memory

The Master reports `PAGE=&0E00` and `HIMEM=&8000` in MODE 132. The active BBC
font occupies the fixed 2 KiB slot at `&7800–&7FFF`.

| Main-RAM range | Size | Use |
| --- | ---: | --- |
| `&0E00–&77FF` | 27,136 bytes (`&6A00`) | Interpreter image, mutable game state, buffers, and runtime stacks |
| `&7800–&7FFF` | 2,048 bytes (`&0800`) | Active font |
| `&8000–&BFFF` | 16,384 bytes (`&4000`) visible at a time | Selected sideways-RAM bank |

The shadow screen (MODE 132 in the original probe, MODE 129 in the runtime)
is separate from the resident range. The final
interpreter replaces the bootstrap at `PAGE`, so the bootstrap's current
1,005-byte image is not a permanent deduction from the 27,136-byte ceiling.
The bootstrap's `&6613` “remaining pre-workspace” figure is what remains after
that temporary image; it is not the final interpreter's available-memory
figure.

The Master probe found four sideways-RAM banks in ROM slots 4–7. Their total
physical capacity is 65,536 bytes when all four are available, but the filing
system, language ROM, pseudo-data allocations, and other live software must
still be excluded at run time. Game data and pictures should remain there;
the resident interpreter should read them through the bank/extent map rather
than copy entire files into main RAM.

The loader's successful test placed a 2,557-byte DDB and a 2,112-byte BDG in
sideways RAM. The supplied MSX `PART1.DDB` is 13,966 bytes and still fits in
one 16 KiB bank by itself. The older Spectrum `.SDG` sample is not used as a
size proxy for the new BBC `.BDG` format.

## Reference interpreter sizes

These are total attached-file sizes, not normalized code-section sizes. Some
formats include a loader or disk header, so use them as a scale reference, not
as exact BBC code requirements.

| Platform files | File sizes |
| --- | ---: |
| Spectrum `DS48IE` / `DS48IS` | 8,064 / 8,142 bytes |
| MSX `DMSXI` / `MSXEDI` / `MSXSDI` | 8,367 / 8,400 / 8,551 bytes |
| Amstrad `DCPCIE` / `DCPCIS` | 7,523 / 7,621 bytes |
| Commodore `REDI` / `RSDI` | 12,417 / 12,417 bytes |

The Commodore files begin with a short BASIC `SYS` launcher, and the Amstrad
files begin with a `GILBERTSBIN` header. The largest reference artifact is
about 12.2 KiB. A provisional 16 KiB ceiling for BBC interpreter code and
dispatch tables therefore gives a few KiB of room for BBC-specific routines,
but the 6502 build map—not these file lengths—will decide whether it fits.

## Known game-state floor

The DAAD manual defines flags 0–255, requiring 256 bytes if represented as
one-byte values. Each object's mutable position is also one byte; the DDB
header's one-byte object count allows up to 255 objects. The base mutable
state is therefore:

| State | Maximum |
| --- | ---: |
| DAAD flags | 256 bytes |
| Mutable object positions | 255 bytes |
| **Known base state** | **511 bytes** |

For the supplied MSX `PART1.DDB` (9 objects), this part of the state is
265 bytes. Static vocabulary, text, process tables, initial object metadata,
and graphics remain in the banked files; do not duplicate them in resident
RAM unless a measured speed requirement justifies a cache.

The 1991 manual sets the `PROCESS` nesting limit at 10 active calls. Attempting
an eleventh nested call raises Game Error 3 (“Limit reached on PROCESS calls”).
It also specifies Game Error 4 for attempting to nest `DOALL`. The runtime must
keep those errors distinct and detect them before changing saved state.

### Process and loop frames

The host-side reference model defines this eight-byte logical process frame:

| Byte(s) | Saved value |
| --- | --- |
| 0 | Current process number |
| 1–2 | DDB file offset of the next condact after the calling `PROCESS` |
| 3 | Next `DOALL` object number, or `&FF` when no loop is active |
| 4 | Saved Noun 1, for restoring the logical sentence during `DOALL` |
| 5 | Saved Adjective 1 |
| 6 | Control bits: bit 0 = `DOALL` active, bit 1 = last sub-process result |
| 7 | Reserved; must be zero in this frame version |

The native stack reserves 11 eight-byte frames: Process 0 plus the manual's
maximum of 10 nested sub-processes, totaling 88 bytes. Its caller number and
CondAct continuation occupy bytes 0–2; it retains the remaining frame capacity
but does not encode the model's DOALL fields there. The caller's next-entry
cursors occupy a separate 22-byte array. Since a second active DOALL is
forbidden across the entire stack, one ten-byte context in parser workspace
holds the loop owner, continuation, original location operand and search state.
Flag 50 is the live object cursor. Child returns restore their caller's
continuations without advancing an ancestor's loop, and the next iteration
sets Noun 1/Adjective 1 from its object's names rather than restoring an old
sentence at every process return.

When a call would exceed 10 nested `PROCESS` calls, the runtime reports Game
Error 3 through its normal runtime-error path and aborts the current execution;
it does not overwrite a frame or continue in corrupted state. Attempting to
start a second active `DOALL` similarly reports Game Error 4. The host-side
reference model in `tools/daad_process_stack.py` exercises these rules and the
frame encoding.

## Provisional design envelope

The original envelope below is retained as a sizing reference. Native filled
graphics now allow **3,072 bytes** in the graphics/I/O segment, including a
2,560-byte shared span buffer. Actual total resident allocations must still
fit below `&6200`: neither the 4 KiB growth reserve nor the loader/font areas
has been released. Solid spans are recycled; shade spans are retained until
the fill ends. No framebuffer or visited-pixel bitmap is allocated.
The normalized-X lookup was replaced by the exact arithmetic identity
`x + floor((x+2)/4) = round(x*319/255)` for byte-valued X, saving 512 table bytes.

These are first implementation targets, not measured code sizes:

| Resident component | Initial budget |
| --- | ---: |
| 6502 interpreter code and dispatch tables | 16,384 bytes |
| Mutable DAAD state and parser state | 2,048 bytes |
| Input, banked-data, and graphics scratch buffers | 2,048 bytes |
| `PROCESS` / `DOALL` runtime stack reservation | 1,024 bytes |
| Growth and safety reserve | 4,096 bytes |
| **Planned subtotal** | **25,600 bytes** |
| **Unassigned below-font space** | **1,536 bytes** |

The 2 KiB state allowance includes the known 511-byte floor. The 1 KiB stack
reservation is a ceiling for future runtime needs; the defined frame layout
uses 88 bytes at the chosen nesting limit. The current BASIC loader's 256-byte
transfer chunks are a useful initial reference, not a requirement for the
final code.
The first working build should keep the 4 KiB growth reserve unallocated unless
the linker map shows that a documented feature requires it.

This envelope leaves the complete 27,136-byte resident region available to
the final runtime, including the code that replaces the bootstrap. It does
not count the fixed font slot, shadow screen, or sideways-RAM assets as
resident allocations.

## First native MYADVENT opening slice and MODE 129 renderer

The first runnable native command-loop slice and the current MODE 129 picture
renderer are built with `make -C src/master128 mode129` (also available through
the historical `interpreter` and `skeleton` targets). Its map separates
executable code, static tables, and runtime workspace. The build rejects code
and tables above 16 KiB or resident allocations above 21,504 bytes. The linker
region ends at `&61FF`; the 4 KiB growth reserve at `&6200–&71FF`, the
additional 1,536 bytes at `&7200–&77FF`, and the active-font slot at
`&7800–&7FFF` remain outside the allocation.

The short asset loader now uses that previously unassigned 1,536-byte band:
its inline launch code occupies at most `&7200–&72EF`, saved BRKV/stack bytes
use `&72F0–&72F2`, the combined extent map uses `&7300–&733C`, and original
PAGE/graphics arguments use `&7340–&7342`. The rest stays spare. BASIC uses
`HIMEM=&7200` so it cannot allocate over the handoff or map. The native runtime
still cannot claim any of this band; no resident/growth/font limits changed.

Measured renderer-enabled English image from
`master128_interpreter_english.map`, including scanline fills and shades:

| Segment | Bytes |
| --- | ---: |
| Interpreter code: graphics, parser/sentence conditions, object actions/references, process control, confirmations, RAM snapshots, random sampling, decimal output and MOS key/timer routines | 16,034 |
| Static dispatch, condact-parameter, decimal-place and default-palette tables | 73 |
| Flags | 256 |
| Object positions | 255 |
| Parser workspace, command buffer, extent map, graphics/text pen state, prompt/confirmation state, cache metadata, DOALL context and object-metadata pointers | 432 |
| I/O buffers, windows, span buffer, and MOS control blocks | 3,012 |
| Process stack (11 × 8-byte frames) | 88 |
| Process-entry continuation cursors | 22 |
| Runtime entry arguments and secondary-parser state | 87 |
| RAM snapshot: 256 flags, 255 object positions, one validity byte | 512 |
| **Code and tables** | **16,107 / 16,384** |
| **Runtime workspace** | **4,664** |
| **Total linked allocation** | **20,771 / 21,504** |

The Spanish profile uses **16,378 bytes** of code/tables and **21,044 bytes**
overall. Only six code/table bytes remain in that profile; further features
need code-size reductions rather than spending the protected reserves.

The separately assembled Spanish profile shares the CondAct engine but adds
259 code bytes and two parser-workspace bytes for noun/adjective pronoun
references, suffix detection and the vocabulary-driven HABLA exception:

| Spanish build measurement | Bytes |
| --- | ---: |
| Code | 15,644 |
| Tables | 681 |
| Code and tables | 16,325 / 16,384 |
| Runtime workspace | 3,561 |
| Total linked allocation | 19,886 / 21,504 |

The English/compatibility allocation above is unchanged by the Spanish
parser additions. The extra Spanish code and state are selected at assembly
time, not retained as a dormant bilingual runtime.

The English image leaves 318 bytes below the code-and-table limit and 1,879 bytes
below the resident allocation ceiling. Spanish leaves only 59 code/table bytes.
RANDOM/CHANCE reuse the prompt generator's private byte, add rejection sampling,
and share existing flag writes. Compact sparse-condition classification and
removal of unused prototype tables save a net 56 bytes in each binary without
changing workspace or dropping implemented features.

## Shared CondAct dispatch compaction

The baseline above was measured after the window work and before replacing the
action-comparison chain. The direct 128-entry action vector and packed two-bit
parameter counts keep the full CondAct dispatch within the fixed code/table
ceiling while preserving first-operand indirection, unsupported-opcode
handling, ISDONE rules, and process/DOALL continuations.

| Profile | Code | Tables | Code + tables | Workspace | Total | Code/table headroom |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| English | 16,026 | 73 | 16,099 / 16,384 | 4,689 | 20,788 / 21,504 | 285 |
| Spanish | 16,303 | 73 | 16,376 / 16,384 | 4,691 | 21,067 / 21,504 | 8 |

These figures include named persistent saves and scanline picture fills.
SAVE/LOAD retain the 18-byte MOS OSFILE control block and add 25 bytes for the
selected filename, expected catalogue metadata and temporary MOS error-handler
state. The modal line editor uses 128 of the
already reserved OSWORD scratch bytes, separate from the parser's command line.
SAVE writes the adjacent live flag/object tables. LOAD validates metadata,
length and MOS verification, then stages up to 511 bytes in the idle
graphics-fill span buffer before committing the whole state.
It neither allocates another snapshot nor overwrites the RAMSAVE slot.
The 512-byte normalized-X word table is replaced by the exact byte
identity `round(X*319/255) = X + floor((X+2)/4)`, CPU-tested through picture
commands for all 256 inputs. Shared literal-printing/error paths and catalogue
templates remove duplicate code. Explicit short branches replace long-branch
expansions only where both profiles assemble within the signed branch range.
Spanish remains the limiting profile, with 8 bytes of code/table headroom and
437 bytes below the resident ceiling.
The 4 KiB growth reserve, loader reserve and active-font area remain protected.

WHATO/PUTO/SETCO add no workspace: null-reference PUTO reuses the old SWAP
temporary, and snapshots share WEIGH's bounded stack recursion. SWAP's net
carried count is necessarily unchanged by exchanging two positions.
Timed PAUSE reuses the existing
10-byte MOS control block; it does not increase runtime workspace. PREP and
NOUN2 likewise reuse existing logical-sentence flags without extra workspace.
DPRINT reuses reader/condition scratch instead of allocating a numeric buffer. Parser
confirmation state is one byte, combining the expected response initial with
the modal-input indicator so replies bypass ordinary player-input timeouts.
Parser
workspace includes a 128-byte
command buffer (127 characters plus terminator), with a one-byte pending-clause
state using the existing input cursor to retain type-5-delimited clauses;
vocabulary remains banked.

RAMSAVE/RAMLOAD add 135 code bytes and a dedicated 512-byte `RAM_SNAPSHOT`
segment to each language profile. The snapshot is counted in both the total
workspace and the combined 2 KiB DAAD/parser-state budget. It is not part of
the startup-cleared parser region: warm game restarts retain the save, while
a fresh native entry clears its validity marker before reading any snapshot
bytes. Only actual object positions are copied, never a fictitious object
255 or adjacent parser/map bytes. DROPALL adds 42 code bytes and no workspace.
Protected growth, loader and font regions remain untouched.

This slice reads DDB bytes through OSWORD `&42`, expands compressed text on
demand, extracts vocabulary-driven multiword commands, and runs MYADVENT's real Process
0 opening path and successive `SAY BILL` responses. The opening path prints the
initial text, moves from location 0 to 1, prints the location-one description,
and lists the north exit. The response path checks flag 64 and the torch's
position; placing the torch updates its object state and carried-object count.
Native DOALL also runs the supplied Dawn Patrol GET ALL / DROP ALL path,
including both tack-room objects, typed bridle exclusions, and normal
process-return behavior.
The eight-byte process frames retain the documented 10-call limit; a separate
22-byte cursor array preserves each caller's next process-entry record. A
32-byte forward cache in the existing I/O buffer cuts the MYADVENT opening
from about 2,100 one-byte OSWORD reads to 159 bulk reads. Each fill is limited
by both its file extent and the 16 KiB sideways-RAM bank boundary, so the DDB
remains banked. The renderer reads graphics through the bank-aware cache and
draws clipped absolute points in MODE 129. The measured allocations remain
below the code/table and resident limits, leaving both the 4 KiB growth reserve
and 1,536-byte additional margin intact before the fixed active-font slot.

## Measurement checkpoints

1. **Done:** link the native runtime at `&0E00` and record its code, tables,
   and workspace sizes above.
2. **Done:** read banked DDB bytes without copying the database into main RAM;
   the 32-byte cache stays within extent and bank boundaries.
3. **Done:** allocate the 256-byte flag table and 255-byte object-position
   table, matching the 511-byte maximum base-state calculation.
4. **Done:** define and test the 10-call process limit, eight-byte frame,
   single-active-`DOALL` rule, and Game Error 3/4 overflow paths.
5. **Done:** add the initial MODE 129 four-colour picture renderer and verify
   that its measured code, data, buffers, and stacks stay within 21,504 bytes.
   The checker also reports and protects the 4 KiB growth reserve, the
   additional 1,536-byte loader reserve, and the fixed 2 KiB active-font slot.
6. **Done:** replace one-byte OSWORD reads with a bank-aware chunk cache and
   test reads that meet extent and sideways-RAM bank boundaries.

References: *DAAD Adventure Writer Technical Guide*, 1991, §4.0 (interpreter
flow), §4.1.0 (parameter ranges), and §4.1.3 (object and process actions);
the attached Spectrum, MSX, Amstrad, and Commodore interpreter binaries. Their
initial structural findings are in [`legacy-interpreter-binary-survey.md`](legacy-interpreter-binary-survey.md).
