# BBC Master DAAD CondAct implementation status

This is the maintained CondAct checklist for the **native 6502 Master 128
interpreter**, not the Python inspection tools or the BASIC loader.

**Last audited: 2026-12-05.** The inventory covers all **128 opcode slots
(0–127)** in the 1991 manual, including the three formerly internal slots
used by native V3 CondActs. Optional compiler/extension commands are listed
separately below.

The finalized release is **V2+**, with SETAT as its last added CondAct.
The final shared-code/workspace compaction changes no implementation status
or version policy; see the [measured memory budget](master128-interpreter-memory-budget.md).
V2+ feature development is closed; separate V3 text/raster builds are available.
The earlier user-approved V3 compatibility corrections also apply when V2+
loads a V3 database. The later V3-only close-out below leaves the frozen V2+
binaries unchanged. Neither set changes the established V1/V2 database paths.

### V3 compatibility overlay

Opcode coverage is not full V3 behavioural compatibility. The
[original-binary V3 comparison](daad-v3-behaviour-comparison.md) records the
initial 74-fixture audit and the expanded correction suite across both
languages and all three native build families. DOALL, carrying checks,
AUTO reference selection/responses, QUIT/END/OK and PARSE status now match
the observed Spectrum V3 cases. This is not full V3 certification:
RESET retains its documented native policy, XMES is now covered separately in
the V3 builds, and the
reference harness does not execute the original input editor or machine ROM.

The V3-only close-out adds 279 fixtures / 1,116 original-native comparisons
for lists, parser/status/queued input, special-flag writes and additional
DOALL positions. It corrects empty LISTAT's newline, deferred conversion-noun
verb selection/UNRECWRD, and English duplicate pre-noun adjectives. These
corrections apply only to V3 databases in the separate V3 text/raster builds;
the frozen V2+ hashes are unchanged. See the linked comparison for coverage
limits and explicit older-database controls.

## How to read this table

| Status | Meaning |
| --- | --- |
| Fully implemented | The CondAct's own behavior is implemented for the supported BBC target, with no identified missing behavior in this audit. This is not a claim that every edge case has a test or hardware confirmation. |
| Partially implemented | There is working native behavior, but a known limitation, incorrect case, missing side effect, or version difference remains. Notes name the gap. |
| Unimplemented | There is no working implementation of the specified behavior. Consuming an opcode without its required effect is still unimplemented; a verified original platform-specific no-op is identified explicitly. |

**Version labels:** `Core` identifies the standard manual's opcode assignment,
not a guarantee that every historical compiler/interpreter used an identical
dialect. `V3` identifies a documented native V3 addition; its slot was internal
in the older table. The current loader/runtime accepting a V1, V2, or V3 header
does **not** mean that version's entire feature set is implemented.

**Verification is separate from implementation status.** Existing automated
checks execute the assembled 6502 runtime with MOS stubs, not a full BBC/MSX/
Spectrum emulator. The user has reported successful tests of recent builds,
but that is not exhaustive hardware verification of every row.

## Opcodes 0–31

| Opcode | CondAct | Version | Status | Notes |
| ---: | --- | --- | --- | --- |
| 0 | AT | Core | Fully implemented | Compares the player's location (Flag 38) with the argument. |
| 1 | NOTAT | Core | Fully implemented | Inverse location-equality test. |
| 2 | ATGT | Core | Fully implemented | Strict unsigned location-greater-than comparison. |
| 3 | ATLT | Core | Fully implemented | Strict unsigned location-less-than comparison. |
| 4 | PRESENT | Core | Fully implemented | True only when the object is here, carried or worn; position 255 is not present. This is an intentional native difference: original English V2 reports position 255 as PRESENT due to its object-list sentinel behavior. Native regressions cover all three supported versions, including 255, room changes, special states and first-argument indirection; the original V2 comparison pins its separate result. |
| 5 | ABSENT | Core | Fully implemented | True for a valid object which is neither here, carried nor worn, including objects elsewhere, not created, or at position 255. Original English V2 reports position 255 as PRESENT (and therefore not ABSENT); the native regression compares that reference quirk explicitly without relaxing other condition checks. |
| 6 | WORN | Core | Fully implemented | Tests the object's worn state (253). |
| 7 | NOTWORN | Core | Fully implemented | Tests that the object is not worn. |
| 8 | CARRIED | Core | Fully implemented | Tests the object's carried state (254). |
| 9 | NOTCARR | Core | Fully implemented | Tests that the object is not carried. |
| 10 | CHANCE | Core | Fully implemented | Succeeds when an unbiased 1–100 draw is at most the direct/indirect unsigned operand; failure skips only the entry. Preserves prior ISDONE on either branch. Thus 0 fails, 1/99 include equality, and 100–255 succeed, confirmed against original English Spectrum V2. Shares the prompt/RANDOM private stream; deterministic full-cycle native tests cover both profiles/V1–V3. See [evidence and generator lifetime](daad-random-chance.md). |
| 11 | ZERO | Core | Fully implemented | Tests whether the specified flag is zero. |
| 12 | NOTZERO | Core | Fully implemented | Tests whether the specified flag is nonzero. |
| 13 | EQ | Core | Fully implemented | Compares a flag with an immediate value. |
| 14 | GT | Core | Fully implemented | Strict unsigned flag-greater-than-value comparison. |
| 15 | LT | Core | Fully implemented | Strict unsigned flag-less-than-value comparison. |
| 16 | ADJECT1 | Core | Fully implemented | Compares Flag **35** with the argument. PARSE 0 extracts the first vocabulary adjective into this flag. |
| 17 | ADVERB | Core | Fully implemented | Compares Flag **36** with the argument. PARSE 0 extracts the first vocabulary adverb into this flag. |
| 18 | SFX | Core | Fully implemented | V2 replaceable native hook from header word 36; direct/indirect first value and second value passed with original inline-cursor continuation. Default BBC SFX submits SOUND or ENVELOPE flag blocks through MOS services 7/8, with whole-block flag bounds checks. No SID/AY emulation. Both profiles CPU-tested; new sound/hook hardware confirmation outstanding. See [BBC extension contract](daad-native-extensions.md). |
| 19 | DESC | Core | Fully implemented | Prints the specified literal location's plain or tokenized description to the current text window, preserves embedded CR/LF, and adds no automatic trailing newline. Rejects out-of-range locations; shared word buffering preserves concatenation with MES and decimal output. Uses the default BDG 8×8 font, accents, nonbreaking glyph 127, alternate glyphs and embedded clear/key-wait controls. See [word wrapping](daad-text-wrapping.md). |
| 20 | QUIT | Core | Fully implemented | SM12/SM30 confirmation continues/skips the entry, preserves DOALL and discards queued clauses without implicitly calling END. Spectrum V2/V3 success sets ISDONE, leading spaces are significant, and the database initial is not uppercased. Empty V2 CR waits in the same prompt; the V3 reference editor was stubbed, so its empty-input policy is not certified. V1 retains prior behavior. BBC editing/ESCAPE and overflow safety remain native adaptations. See [V2 evidence](daad-end-quit-original-v2.md) and [V3 comparisons](daad-v3-behaviour-comparison.md). |
| 21 | END | Core | Fully implemented | SM13/SM31 confirmation exits to BASIC on the negative initial; other replies unwind execution and replay Process 0. Spectrum V2/V3 clear HERE only while preserving other flags and object positions; loaded assets, windows and RAMSAVE remain intact. V1 retains cold replay. Empty V2 replies wait without reprinting the prompt. EXIT remains a separate cold restart. See [V2 evidence](daad-end-quit-original-v2.md) and [V3 comparisons](daad-v3-behaviour-comparison.md). |
| 22 | DONE | Core | Fully implemented | Continues the current process's active DOALL, or returns with live done status set when no iteration remains. Child returns do not advance a caller's loop. |
| 23 | OK | Core | Fully implemented | Prints SM15 and performs DONE, including owning DOALL continuation and nested return. Spectrum V2/V3 add no newline: only SM15's own line breaks are emitted. V2 was verified with original text renderers; V3 captures the original text-entry output. V1 retains its previous newline policy. See [V2 evidence](daad-end-quit-original-v2.md) and [V3 comparisons](daad-v3-behaviour-comparison.md). |
| 24 | ANYKEY | Core | Fully implemented | Prints database system message 16 without resetting the current More count. If Flag 49 bit 2 is set and Flag 48 is nonzero, waits for a key or that many seconds; otherwise waits indefinitely. Expiry continues normally but does not set Flag 49 bit 7; on either outcome ANYKEY preserves that status bit, unlike timed PARSE. Original English/Spanish V2 execution covers input, timeout, and preserved Flag 49 values. |
| 25 | SAVE | Core | Fully implemented | Prompts for a 1–7-letter/digit leaf filename in the current MOS filing-system directory; uppercases lowercase and defaults an empty reply to legacy `DAADSAV`. Writes all flags and actual object positions with unchanged format/profile metadata; replaces the selected file. Invalid names, Escape and trapped filing-system errors skip the entry without changing live flags/objects. Modal input preserves queued clauses on success and ignores PARSE timeouts. Both profiles/V1–V3 CPU-tested; hardware media/error recovery unverified. |
| 26 | LOAD | Core | Fully implemented | Same validated filename prompt and legacy default as SAVE. Checks presence, format/profile metadata and exact length, verifies with MOS, then stages the whole file before committing flags/objects. Missing, invalid, unverifiable or failed/partial reads report failure and skip the entry without partially restoring state. Clears queued input; does not restore process stack, video or RAMSAVE. Both profiles/V1–V3 CPU-tested; hardware media/error recovery unverified. |
| 27 | DPRINT | Core | Fully implemented | Prints the unsigned little-endian value Flags[n] + 256×Flags[n+1], including 0 and 65535, without padding or an added newline. Supports operand indirection and sets ISDONE. Uses existing scratch only. Pair starts 0–254 are defined; the manual leaves 255 undefined. Tested in both profiles/V1–V3 and Dawn Patrol's turn-count ending. |
| 28 | DISPLAY | Core | Fully implemented | V2 location display installs/homes the current stream's picture window and clears it to the entry paper; zero then draws, nonzero only clears. Buffered subroutines draw from the previous endpoint using the live stream's window/pens, for any operand. Flag 29 pictures-off and post-location wait behavior match both original V2 builds; BBC palette deferral is supported, border control is ignored. Preserves text pens, uses BDG v2 and never reselects the screen mode. Bounded FILL/SHADE workspace limits remain explicit. See [graphics and timing evidence](daad-display-picture-time.md). |
| 29 | CLS | Core | Fully implemented | MOS VDU 12 clears and homes only the selected window, using its paper pen. Text and pixel guards outside the rectangle are retained. |
| 30 | DROPALL | Core | Fully implemented | Silently moves every carried (254) or worn (253) object to Flag 38 and sets Flag 1 to zero, even with an empty inventory. Leaves other positions, contained contents, referred-object metadata and queued input unchanged; sets ISDONE and continues without cancelling processes/DOALL. Does not run per-object DROP/REMOVE checks or responses. Original English Spectrum V2 comparisons cover these behaviours; distinct from a DOALL-based DROP ALL command. |
| 31 | AUTOG | Core | Fully implemented | Searches here, carried, worn, then anywhere. Local matches delegate to GET; a final remote/destroyed match becomes the reference and prints SM26 without moving. No noun uses SM26; a known noun/adjective with no matching object uses SM8. Both clear unmatched references. Failures perform NEWTEXT/DONE and preserve the owning DOALL. GET's V2 weight/count order and recursive weight rules also apply. Both original V2 language builds and native V1–V3/both profiles are tested. |

## Opcodes 32–63

| Opcode | CondAct | Version | Status | Notes |
| ---: | --- | --- | --- | --- |
| 32 | AUTOD | Core | Fully implemented | Searches carried, worn, here, then anywhere. Local matches delegate to DROP; remote/destroyed matches become the reference and print SM28 without moving. No noun uses SM28; a known noun/adjective with no matching object uses SM8. Unmatched references are cleared. Failures perform NEWTEXT/DONE, discard queued clauses and preserve owning DOALL. Both original V2 language builds and native V1–V3/both profiles are tested. |
| 33 | AUTOW | Core | Fully implemented | V2/V3 search carried, worn, here, then anywhere. Local matches delegate to WEAR; a remote/destroyed match is selected and reports SM28 without moving. No noun reports SM28; a known noun/adjective with no matching object reports SM8. Unmatched references are cleared, and adjective matching uses Flag 35. V1 retains its prior local search. Both original Spectrum V3 languages now confirm remote/unknown/absent-noun snapshots and responses; native V1–V3 and original V2 tests remain. |
| 34 | AUTOR | Core | Fully implemented | V2/V3 search worn, carried, here, then anywhere. Local matches delegate to REMOVE; a remote/destroyed match is selected and reports SM23 without moving. No noun reports SM23; a known noun/adjective with no matching object reports SM8. Unmatched references are cleared. V1 retains its prior local search and fallback. Both original Spectrum V3 languages now confirm remote/unknown/absent-noun snapshots and responses; native V1–V3 and original V2 tests remain. |
| 35 | PAUSE | Core | Fully implemented | V1/V2 and nonzero V3 values wait for that many MOS centiseconds; V1/V2 zero waits 256 centiseconds. V3 PAUSE 0 waits for a key, stores its code in Flag 60 and clears Flag 61, matching the native V3 reference behavior ([MSX2DAAD](https://github.com/nataliapc/msx2daad/blob/master/src/daad_condacts.c)). Uses bounded OSWORD scratch and handles low-clock wraparound. |
| 36 | SYNONYM | Core | Fully implemented | Replaces the live sentence's verb and first noun, updating both Flags 33/34 and entry matching; 255 leaves that field unchanged. V1/V2 set ISDONE even when both fields are unchanged; V3 preserves prior ISDONE. The first operand supports standard indirection. Both original V2 language builds and native V1–V3/both profiles are tested. |
| 37 | GOTO | Core | Fully implemented | Assigns a valid numbered destination to Flag 38; argument 255 leaves the current location unchanged. Room/graphics presentation is left to the game's processes, not performed automatically. |
| 38 | MESSAGE | Core | Fully implemented | Prints plain/tokenized user text, expands referred-object placeholders and adds one logical newline, avoiding a duplicate line after an eager MOS wrap. Shares the BDG font, whole-word wrapping and embedded controls with MES. Object formatting and newlines compared with both original V2 language builds; native V1–V3 tested. See [output semantics and verification limits](daad-output-modes.md). |
| 39 | REMOVE | Core | Fully implemented | Worn-to-carried transition, wearable check, count limit and pre-action snapshot match V2. SM42 count-limit failure cancels DOALL in V2/V3; ordinary failures continue it. Uses SM50 for carried/here, SM23 elsewhere and SM41 for non-wearable objects. V1 retains its prior count-failure path. Both original Spectrum V3 languages confirm direct and nested count-limit loops; native V1–V3 and original V2 tests remain. |
| 40 | GET | Core | Fully implemented | V2/V3 check recursive carried/worn root and candidate weight before count. Simultaneous-limit SM43 continues DOALL; count SM27 cancels it. V3 direct/nested loops, exact limits and recursive-container cases match both Spectrum V3 languages. Reuses WEIGH's depth, saturation and zero-weight-container rules. V1 retains its flat-weight/count-first path. Native V1–V3 and original V2 tests remain. |
| 41 | DROP | Core | Fully implemented | Carried-to-room transition and Flag 1 decrement; selects the object and retains its pre-action snapshot. Uses SM39 on success, SM24 if worn, SM49 if already here and SM28 if elsewhere/not-created. Failures discard queued clauses before DONE and continue DOALL. New original English Spectrum V2 comparisons cover all position branches directly and via AUTOD. |
| 42 | WEAR | Core | Fully implemented | Carried-to-worn transition, wearable check, Flag 1 and pre-action snapshot match V2. Uses SM37 on success, SM29 if already worn, SM40 if not wearable, SM49 if here and SM28 if elsewhere. Failures discard queued clauses before DONE and continue DOALL. Both original V2 language builds and native V1–V3/both profiles are tested. |
| 43 | DESTROY | Core | Fully implemented | Selects the object before setting not-created state and adjusting Flag 1. Flags 54–59 retain the pre-action snapshot. |
| 44 | CREATE | Core | Fully implemented | Selects the object before placing it here and adjusting Flag 1. Flags 54–59 retain the pre-action snapshot. |
| 45 | SWAP | Core | Fully implemented | Exchanges positions, preserves the net carried count, then selects the second object with its post-swap location and full metadata. |
| 46 | PLACE | Core | Fully implemented | Selects the object before moving it, resolves HERE and maintains Flag 1. Flag 54 retains the old location. |
| 47 | SET | Core | Fully implemented | Writes 255 to a direct or first-operand-indirected flag and synchronizes cached verb/noun words. Original English and Spanish V2 allow SET 38 to store 255 without a room-range error. Sets ISDONE. |
| 48 | CLEAR | Core | Fully implemented | Writes zero to a direct or first-operand-indirected flag, synchronizes cached verb/noun words and sets ISDONE. |
| 49 | PLUS | Core | Fully implemented | Adds the literal value to a direct or first-operand-indirected flag, saturating at 255. An invalid result in HERE (Flag 38) raises GAME ERROR 1 before the write. Both original V2 language builds confirm saturation, HERE validation, cache synchronization and ISDONE. |
| 50 | MINUS | Core | Fully implemented | Subtracts the literal value from a direct or first-operand-indirected flag, saturating at zero. An invalid result in HERE (Flag 38) raises GAME ERROR 1 before the write. Both original V2 language builds confirm saturation, HERE validation, cache synchronization and ISDONE. |
| 51 | LET | Core | Fully implemented | Writes an immediate byte to a direct or first-operand-indirected flag and synchronizes cached verb/noun words. HERE (Flag 38) accepts only a valid room value; otherwise GAME ERROR 1 occurs before the write. No flag is read-only. Both original V2 language builds confirm these behaviors and ISDONE. |
| 52 | NEWLINE | Core | Fully implemented | Emits the MOS newline sequence. Multi-window stream selection is tracked with the window/input CondActs. |
| 53 | PRINT | Core | Fully implemented | Prints one unsigned flag (0–255) as decimal, with no padding or added newline. Supports indirection and all flag indices including 255, leaves flags unchanged, sets ISDONE and continues without cancelling processes/DOALL. Shares DPRINT's decimal converter with a zero high byte; adds no workspace. Every byte value is tested direct/indirect in both profiles/V1–V3; every flag index is tested in both native profiles (V3). Flag 37 and valid Flag 38 cases also match both supplied original Spectrum V2 language builds. |
| 54 | SYSMESS | Core | Fully implemented | Prints plain/tokenized system text without an automatic newline. Supports generic Flag-51 underscore substitution and Spanish @ capitalization, preserving the referred-object snapshot and the outer token decoder. Concatenates with MES/MESSAGE. Both original V2 language builds compared; native V1–V3 tested. Implicit action-message wrappers retain their separately documented policies. See [output semantics](daad-output-modes.md). |
| 55 | ISAT | Core | Fully implemented | Tests an object's position against the supplied location, including HERE. |
| 56 | SETCO | Core | Fully implemented | Selects a direct/indirected object into Flag 51; Flags 54–59 snapshot its live location, recursive saturated weight, container/wearable masks and user attributes. Shares WEIGH's zero-weight-container suppression and bounded depth, verified against original English V2. SETCO 255 clears all six metadata flags; V1 has no user-attribute table and clears Flags 58/59. Does not move objects or alter sentence/DOALL fields; sets ISDONE and continues. |
| 57 | SPACE | Core | Fully implemented | Emits a space through MOS; multi-window routing remains a separate missing subsystem. |
| 58 | HASAT | Core | Fully implemented | Tests current-object attributes 0–15 and the manual's system-bit aliases, plus the full 8-bit flag-bit range. V3 selects alternate Flags 60–91 only when the DDB is V3 and Flag 53 bit 1 is set. |
| 59 | HASNAT | Core | Fully implemented | Inverse of HASAT for current-object attributes, documented system aliases and the full 8-bit flag-bit range; V3 alternate-bank selection is version-gated. |
| 60 | LISTOBJ | Core | Fully implemented | Lists current-room descriptions in object order. Flag 53 bit 6 selects continuous formatting: raw SM1 heading, SM46 separators, SM47 before the last object and SM48 ending; otherwise heading/objects have newlines. Retains articles, restores Flag 51 and maintains bit 7 LISTED without changing other bits. Empty room prints nothing. Both profiles/V1–V3 have native tests; original English/Spanish V2 comparisons confirm listing and whole-word wrapping. See [object-list evidence and scope](daad-object-lists.md). |
| 61 | EXTERN | Core | Fully implemented | V2 native hook from header word 34, installed on cold load; zero is a continuing no-op. Passes both operand bytes, supports first-value indirection and inline-data consumption, restores caller zero page/bank, and sets ISDONE. Executes BBC code from its mapped DDB extent; foreign machine code is not translated. V3's changed EXTERN convention remains separate. See [evidence and calling convention](daad-native-extensions.md). |
| 62 | RAMSAVE | Core | Fully implemented | Replaces one volatile snapshot of all 256 flags and actual object locations; sets ISDONE and continues. Fixed 512-byte resident allocation includes a validity byte. Snapshot survives warm RESTART/END/nonzero EXIT but is invalidated by a fresh native CALL. Does not copy the database, video, input buffer or process stack. |
| 63 | RAMLOAD | Core | Fully implemented | Restores flags 0 through the operand inclusively, plus all actual object locations; higher flags are unchanged. Supports first-operand indirection, synchronizes cached verb/noun, sets ISDONE on success and continues without automatic RESTART/redraw. Without a snapshot, clears queued input and skips this entry while preserving ISDONE, matching original English Spectrum V2; the same fallback is selected for V1/V3 but lacks independent original-version evidence. |

## Opcodes 64–95

| Opcode | CondAct | Version | Status | Notes |
| ---: | --- | --- | --- | --- |
| 64 | BEEP | Core | Fully implemented | Generates a fixed-volume tone on BBC channel 1 using OSWORD 7. Accepts direct or flag-indirected duration in 1/50 seconds, waits synchronously, and maps half-semitone pitch to the BBC scale. Zero duration is silent; pitches outside the BBC range clamp to its endpoints. Audible length is rounded up to MOS 1/20-second units. The user confirmed the supplied BEEP sample works in both language builds on their Master test setup. SFX remains separate. See [BBC BEEP mapping and verification limits](daad-beep.md). |
| 65 | PAPER | Core | Fully implemented | Selects the current window's text background pen modulo four, including flag indirection. Retained independently across eight windows; CLS uses it. Does not alter the shared picture palette or vector paper. |
| 66 | INK | Core | Fully implemented | Selects the current window's text foreground pen modulo four, including flag indirection. Retained independently across eight windows and picture palette changes; independent of vector ink. |
| 67 | BORDER | Core | Unimplemented | No defined BBC target behavior. |
| 68 | PREP | Core | Fully implemented | Compares the operand with the logical sentence's preposition in Flag 43; supports first-operand indirection and preserves ISDONE. Tested in both language profiles, V1–V3, and the complete Dawn Patrol's POKE TORCH IN FIRE command. |
| 69 | NOUN2 | Core | Fully implemented | Compares the operand with the second noun in Flag 44; supports first-operand indirection and preserves ISDONE. Matches/failures, absent-word byte 255 and complete Dawn Patrol gameplay are covered; does not confuse Noun 1 with Noun 2. |
| 70 | ADJECT2 | Core | Fully implemented | Compares the operand with Flag 45 (second noun's adjective), including 255 for no adjective. Supports indirection, preserves ISDONE and sentence flags, and skips the rest of the entry on mismatch. Tested across V1–V3/both profiles with real language-appropriate parser input and original English Spectrum V2 comparisons. |
| 71 | ADD | Core | Fully implemented | Adds Flag first to Flag second, saturating at 255 as observed in both original V2 language builds. Supports indirect source flag ID, identical operands and writable destination flags. HERE accepts only a valid room result and otherwise raises GAME ERROR 1. Both profiles/V1–V3 tested; no flag is read-only. See [arithmetic evidence](daad-output-modes.md). |
| 72 | SUB | Core | Fully implemented | Subtracts Flag first from Flag second, saturating at zero as observed in both original V2 language builds. Indirection, identical operands, writable system flags and action status share ADD's behavior. HERE retains its valid-room range check. Both profiles/V1–V3 tested. See [arithmetic evidence](daad-output-modes.md). |
| 73 | PARSE | Core | Fully implemented | PARSE 0 extracts main logical sentences; any nonzero operand consumes quoted secondary sentences without prompting. Five-character vocabulary, punctuation/conjunction queues, clause-local implied verbs, pronouns and language-specific adjectives work. Each PARSE clears ISDONE initially; successful V3 main/secondary parsing sets it again, matching both Spectrum V3 originals, while V1/V2 retain their prior status behavior. Uses inverse-condition continuation. BBC editing, bounded overflow, DDB prompts, INPUT windows, TIME first/inter-character waits and timeout recall remain. V3 maintains Flag 53 PREPFIRST/UNRECWRD and suffix-suppression state; sampled grammar/status comparisons are not full V3 parser certification. Original V2 real-editor tests remain; the V3 editor is stubbed. See [parser evidence](daad-parse-input.md), [quoted speech](daad-secondary-parser.md) and [V3 comparisons](daad-v3-behaviour-comparison.md). |
| 74 | LISTAT | Core | Fully implemented | Shares LISTOBJ's vertical/continuous formatting without its heading; supports literal/indirect locations and HERE (255), including special object positions. Empty lists clear LISTED. Separate V3 builds with V3 databases print SM53 verbatim, matching the Spectrum V3 originals; older databases and frozen V2+ retain the existing added newline. Restores Flag 51 and preserves referred-object metadata. See [object-list evidence and scope](daad-object-lists.md). |
| 75 | PROCESS | Core | Fully implemented | Variable process numbers, ten nested calls, caller cursors and live completion status work. An active DOALL survives child calls; only its owning process advances it. |
| 76 | SAME | Core | Fully implemented | Compares two flag values for equality. |
| 77 | MES | Core | Fully implemented | Prints plain/tokenized user text without an automatic newline. Shares generic object substitutions, BDG glyphs, controls and whole-word buffering with MESSAGE/SYSMESS; message/token boundaries do not split words. Both original V2 language builds compared; native V1–V3 tested. See [output semantics](daad-output-modes.md). |
| 78 | WINDOW | Core | Fully implemented | Eight independent MOS text windows retain geometry, live cursor, pens and SAVEAT checkpoints. Sets report Flag 63; writing that flag never selects a window. Native out-of-range indices wrap modulo eight for safe addressing. |
| 79 | NOTEQ | Core | Fully implemented | Tests a flag against an immediate value for inequality. |
| 80 | NOTSAME | Core | Fully implemented | Tests two flags for inequality. |
| 81 | MODE | Core | Fully implemented | Per-window bit 0 selects upper BDG glyphs and bit 1 suppresses real paging; embedded 14/15 share the charset state. MODE does not flush a pending word or change BBC shadow MODE 1 / 8×8 / 40 columns. Unsuppressed paging prints database SM32, waits for a key or configured TIME expiry and erases it; narrow prompts are clipped safely to one row. See [output semantics](daad-output-modes.md). |
| 82 | WINAT | Core | Fully implemented | Sets line/column origin on the native 40x32 grid, clips existing dimensions and homes the cursor. Out-of-range origin coordinates individually become zero. Only the first operand supports indirection. |
| 83 | TIME | Core | Fully implemented | Writes whole-second duration to Flag 48 and replaces only Flag 49 bits 0–2. Bit 0 selects first-character-only versus inter-character inactivity timing for PARSE; bit 1 enables More expiry; bit 2 enables ANYKEY expiry. Zero duration disables all three timeouts. More/ANYKEY preserve PARSE's timeout-result bits on a key or expiry, as in both original V2 builds. MOS centisecond subtraction covers clock wraparound and 255 seconds. See [timing evidence](daad-display-picture-time.md) and [editor behavior](daad-parse-input.md). |
| 84 | PICTURE | Core | Fully implemented | A BDG location succeeds; an absent ID or subroutine skips the entry. Does not change ISDONE, windows or palette. Missing IDs retain the previous selection; a subroutine is buffered despite returning false and can be drawn by a later DISPLAY, as in both original V2 builds. First-operand indirection works. BBC BDG v2 replaces legacy machine graphics formats by design. See [graphics evidence](daad-display-picture-time.md). |
| 85 | DOALL | Core | Fully implemented | Ascending iteration, exact Noun-2/Adjective-2 exclusion, Noun-1/Adjective-1 updates, DONE/NOTDONE/table-end continuation and Game Error 4 for nested loops are implemented. V2/V3 keep the search location in Flag 50, select the referred object and set ISDONE before the body, resolve HERE/indirection once and retain a private iteration cursor. V3 additionally maintains Flag 53 bit 0. Both Spectrum V3 languages confirm location changes, empty searches, exclusions, nested calls and body status; V2 original comparisons remain. Initially empty searches return NOTDONE. This correction leaves the legacy V1 path unchanged. |
| 86 | MOUSE | Core | Unimplemented | No mouse condition/action or defined BBC extension behavior. |
| 87 | GFX | Core | Fully implemented | Verified V2 no-op in both supplied Spectrum builds and the supplied Commodore build: consumes both operands, resolves first-operand indirection, sets ISDONE and continues. No invented BBC extension vector or legacy screen-switching effects. Normal BBC graphics use PICTURE/DISPLAY and BDG. See [original evidence](daad-native-extensions.md). |
| 88 | ISNOTAT | Core | Fully implemented | Tests whether a valid object's position differs from the literal second operand; HERE (255) resolves through Flag 38. First-operand indirection is supported. Preserves ISDONE, flags, object positions and referred-object metadata; mismatch skips the entry. Invalid object references fail as for ISAT. Both profiles/V1–V3 tested; original English Spectrum V2 comparisons cover room, container, carried, worn, not-created and HERE cases. |
| 89 | WEIGH | Core | Fully implemented | Computes true object weight into the literal destination flag: low-six-bit base weight plus recursive container contents, saturated at 255. Zero-weight containers suppress their contents. Matches original English V2's cutoff: nine container nodes count; a non-container leaf can count at level ten, but a container there contributes zero. First-operand indirection, Flag 255 destinations, ISDONE and logical-word cache coherence are covered. The shared copy/weight writer permits valid room values in destination 38 and reports GAME ERROR 1 only for out-of-range values. Uses banked attributes/existing scratch and bounded CPU-stack recursion, also used by SETCO snapshots and V2 GET/TAKEOUT capacity checks. |
| 90 | PUTIN | Core | Fully implemented | Selects the moved object and stores its destination exactly as supplied: ordinary container IDs are checked against object count (not room count), while special positions 252–255 remain verbatim. A carried source decrements Flag 1; worn/here/elsewhere failures use SM24/49/28. Success composes SM44 + container description + SM51, skipping the description for special positions and preserving the pre-move object snapshot. Spanish output retains the container article; terminal punctuation is not duplicated. Failures discard queued clauses before DONE and continue DOALL. Direct success, sentinel destinations, failures and low room-count/high container-ID cases match both original V2 languages; native V1–V3 use the same path. |
| 91 | TAKEOUT | Core | Fully implemented | V2/V3 apply recursive weight-before-count checks, except when the requested source container itself is carried/worn. A container-location match takes precedence over HERE. V3 uses the literal position byte, including 255, and omits descriptions for non-object IDs; V1/V2 retain native HERE resolution and bounds. Count failure cancels DOALL; other failures continue it. SM45/52 append a short V3 container description and SM51 without changing the action snapshot. Both Spectrum V3 languages confirm direct/nested loops, weight checks, carried containers and special position operands. V1's prior order and original V2 regression coverage remain. |
| 92 | NEWTEXT | Core | Fully implemented | Discards pending main clauses so PARSE 0 requests fresh input without inheriting the old verb. Preserves the current LS, quoted text and saved outer-clause cursor: a later secondary PARSE restores that saved queue, matching original V2 rather than the C reference's combined-stream clear. Sets ISDONE and continues normally. See [parser evidence](daad-parse-input.md) and [quoted speech](daad-secondary-parser.md). |
| 93 | ABILITY | Core | Fully implemented | Sets the carrying-count limit (Flag 37) and weight/strength limit (Flag 52). First operand supports indirection; the second remains literal. Does not clamp limits, alter inventory or adjust Flag 1 when limits are lowered. Shared by both language builds and tested across V1–V3, including the complete Dawn Patrol's ABILITY 10 10 startup. |
| 94 | WEIGHT | Core | Fully implemented | Writes the true carried/worn total to a direct/indirected flag, counting each top-level root once and including recursive container contents. Shares WEIGH's zero-weight-container suppression, original V2 nesting cutoff and saturation at 255. Empty inventory/zero objects produce zero. Preserves objects, selected-object metadata and other flags except an explicitly aliased destination; sets ISDONE and continues nested processes/DOALL. Supports Flag 255 and keeps logical-word caches coherent. The shared writer permits valid room values in Flag 38 and rejects only out-of-range values with GAME ERROR 1. Both profiles/native V1–V3 and same-DDB original English V2 comparisons tested. Uses existing scratch only; GET/TAKEOUT apply their separate V2 action-specific order and source-container rules. |
| 95 | RANDOM | Core | Fully implemented | Writes an unbiased inclusive 1–100 draw to a direct/first-operand-indirected flag, including 0/255 and pointer aliases. Sets ISDONE, synchronizes sentence-word caches and continues processes/DOALL. HERE accepts only valid room values, otherwise GAME ERROR 1, as in original English Spectrum V2. Shares the prompt/CHANCE private byte; safe one-time clock seeding and rejection sampling need no new workspace. Both profiles/native V1–V3 CPU-tested; see [evidence and limits](daad-random-chance.md). |

## Opcodes 96–127

| Opcode | CondAct | Version | Status | Notes |
| ---: | --- | --- | --- | --- |
| 96 | INPUT | Core | Fully implemented | Consumes both operands, including first-operand indirection. Stores the raw stream in Flag 41; at input time, modulo eight selects a window and zero means the current print window. Replaces Flag 49 bits 3–5 while preserving TIME/result bits. Option 1 clears the input window after completion; option 2 reprints the line in the restored print window, including when both windows coincide; option 4 recalls and redraws partial text after a timeout. Queued and secondary parsing do not read or clear an input window. Original English/Spanish V2 flag and real-editor comparisons plus native window/recall regressions are covered in [parser evidence](daad-parse-input.md). |
| 97 | SAVEAT | Core | Fully implemented | Saves an explicit absolute text-cell checkpoint per window, independently of live cursor retention during WINDOW. Original V2 semantics verified. |
| 98 | BACKAT | Core | Fully implemented | Repeatedly restores the current window's explicit checkpoint. Before SAVEAT, or if geometry changes invalidate it, returns to top-left. Original V2 comparisons include switching, shrinking and moving windows. |
| 99 | PRINTAT | Core | Fully implemented | Positions at window-relative line/column. If either coordinate is invalid, both become zero. First operand may be indirect; second is literal. Native V1-V3/both profiles and original V2 tested. |
| 100 | WHATO | Core | Fully implemented | Searches carried, worn, HERE, then every defined object including not-created/contained objects; lowest index wins within each priority. Reads Noun 1/Adjective 1 flags; absent query adjective is a wildcard, absent noun never selects an unnamed object. Selects full metadata or clears the reference to 255 without moving objects, changing the logical sentence, printing automatic-action failures or cancelling DOALL/queued input. Sets ISDONE and continues nested processes. Both profiles/native V1–V3 and original English V2 CPU comparisons; see [reference evidence](daad-object-reference.md). |
| 101 | CALL | Core | Fully implemented | Reads the little-endian native address (including low-byte indirection), executes BBC code and resumes with the routine-updated inline cursor, already positioned after the address on entry. Logical DDB addresses are translated to their mapped bank; other addresses are direct CPU calls. Restores zero page/bank and invalidates data caches; native code must obey the documented stack/placement contract. Both profiles CPU-tested. See [BBC CALL](daad-native-extensions.md). |
| 102 | PUTO | Core | Fully implemented | Moves Flag 51's object to a direct/indirected position; 255 resolves HERE, other bytes include undefined rooms and special/container positions. Adjusts carried count from live positions, without selecting again, capacity checks or responses. Preserves even manually overridden metadata; sets ISDONE and continues processes/DOALL. Null 255 uses an isolated sentinel-position byte, preserving original V2 count transitions without overwriting native state. Invalid non-null references report BAD DDB DATA rather than original V2's unchecked memory write. See [evidence and safety limits](daad-object-reference.md). |
| 103 | NOTDONE | Core | Fully implemented | Continues an active DOALL without prematurely clearing live status; once the loop ends, clears live status and returns through nested calls. |
| 104 | AUTOP | Core | Fully implemented | V2/V3 search carried, worn, here, then anywhere. Local matches delegate to PUTIN using the direct/indirected container operand and select the moved object. A remote/destroyed match becomes the reference and reports SM28 without moving; no noun reports SM28, while a known noun/adjective with no object reports SM8. Unmatched references are cleared. V1 retains its prior local search. Both Spectrum V3 languages now confirm remote/unknown/absent-noun snapshots and responses; original V2/native regression coverage remains. |
| 105 | AUTOT | Core | Fully implemented | V2/V3 search the requested container, carried, worn and here, then anywhere. Local matches delegate to TAKEOUT; a remote match is selected and delegates to SM52 + requested-container description + SM51. No noun reports SM52 with container text; a known noun/adjective with no object reports SM8 and clears the reference. Direct/indirected container operands work. V1 retains its prior four-pass search. Both Spectrum V3 languages confirm remote/unknown/absent-noun cases and short container text without a forced newline; original V2/native regression coverage remains. |
| 106 | MOVE | Core | Fully implemented | Looks up Flag 33 in the source location's connections, updates the nominated flag on success, and skips the entry on failure. Failed MOVE still sets done status. Tested with Dawn Patrol's east/west round trip and missing north exit. Command recognition is a separate PARSE dependency, not proof of a complete parser. |
| 107 | WINSIZE | Core | Fully implemented | Sets height/width, clips to the available 40x32 cells, and homes the cursor. Zero dimensions safely become one cell. First operand may be indirect; second is literal. |
| 108 | REDO | Core | Fully implemented | Restarts the current table without clearing live done status or cancelling its active DOALL; tested with nested calls and object iteration. |
| 109 | CENTRE | Core | Fully implemented | Centres the window horizontally using 20 - floor(width/2), retains its top line, and homes the cursor. This moves the window, not the text within it; follows the original midpoint convention on the native grid. |
| 110 | EXIT | Core | Fully implemented | Matches standard Spectrum V2: zero returns to BASIC, while any nonzero operand performs cold startup of the same game. Supports first-operand indirection and drops all nested processes/DOALL/native return frames. Nonzero resets flags, objects, input, every window and startup video, rebuilds retained asset maps and preserves the existing RAMSAVE session; it is not END's warm replay. Returns with the caller's font restored. Both original V2 language builds confirm EXIT's operand-dependent startup-caller branch; native V1–V3 tests cover resets and repeated nested restarts. PCW-only multipart AUTOLOAD is deliberately excluded, as requested. See [EXIT evidence](daad-exit.md). |
| 111 | INKEY | Core | Fully implemented | Polls OSBYTE &81 for up to one centisecond (X=1, Y=0); reads MOS key/status results from X/Y, not A. Succeeds only when a key is available, stores its BBC key code in Flag 60 and clears Flag 61 for the supported 8-bit target. |
| 112 | BIGGER | Core | Fully implemented | Strict unsigned first-flag-greater-than-second comparison. |
| 113 | SMALLER | Core | Fully implemented | Strict unsigned first-flag-less-than-second comparison. |
| 114 | ISDONE | Core | Fully implemented | Tests live done status; actions, nested returns, PARSE clearing, REDO/SKIP preservation and failed MOVE have regression checks. |
| 115 | ISNDONE | Core | Fully implemented | Inverse live-status condition; explicit NOTDONE and empty/condition-only child returns are covered. |
| 116 | SKIP | Core | Fully implemented | Signed relative entry adjustment; zero advances to the next entry. Preserves done status; compiler resolves labels before execution. |
| 117 | RESTART | Core | Fully implemented | Cancels the active DOALL, discards nested calls and restarts Process 0 while preserving game flags and setting done status. |
| 118 | TAB | Core | Fully implemented | Sets the selected window's current-line column; out-of-range columns home the cursor, matching PRINTAT's native bounds rule. Direct and indirect operands work in both language builds. |
| 119 | COPYOF | Core | Fully implemented | Copies one object's position byte to the literal destination flag without selecting/moving the object. Supports first-operand indirection, the last object, flags 0/255 and aliases. Updates cached logical words and validates a HERE destination's value against the room count (GAME ERROR 1 on failure). Sets ISDONE and preserves process/DOALL continuation. Native V1–V3/both profiles and original English Spectrum V2 comparisons tested. |
| 120 | XMES | V3; older internal slot | Fully implemented | Separate V3 builds only: Spectrum low/high offset, first-byte indirection, dictionary/object text, no added newline and ISDONE. Both V3 loaders load matching RAM-resident XM files with shared asset-budget checks. V2+ remains unsupported; distinct from Maluva. See [native XMES](daad-v3-xmessages.md). |
| 121 | COPYOO | Core | Fully implemented | Position copying, first-operand indirection, carried counts, self-copy, explicit object bounds and continuation are implemented. Selects the destination object BEFORE moving it, preserving its old-position and recursive-weight snapshot. Copies the source byte literally, including 255; does not resolve HERE or reject undefined room/container numbers. Original English V2 comparisons verify these rules, including nonempty containers. |
| 122 | INDIR | V3; older internal slot | Fully implemented | Resolves its flag operand (including ordinary first-operand indirection), then persistently patches the next two-operand CondAct's second byte in the mapped DDB. The V3 text and raster builds write through OSWORD &42 and update the read cache; V1/V2 databases retain the prior unsupported-slot behavior. Based on the original V3 handler trace; native CPU tests cover both language profiles and direct/indirect operands. |
| 123 | COPYFO | Core | Fully implemented | Copies the source flag's value to the literal destination object, reading it BEFORE selection/count changes (including aliases of Flags 1/51/54–59). Source value 255 reports GAME ERROR 2 before selection/movement; other byte positions need not be defined rooms. Maintains carried counts and selects the destination's PRE-move snapshot, including recursive weight; supports indirection, bounds and continuation. Original English V2 comparisons and native V1–V3/both profiles covered. |
| 124 | SETAT | V3; older internal slot | Fully implemented | V2+ extension enabled for every database version as requested. Modifies one bit in Flags 28–59, counting downward from Flag 59, eight bits per flag. Operation 0 clears, 1 sets, and 2 toggles; changes flags only, not object attribute records. First-operand indirection works; second operand is literal. See [SETAT](daad-setat.md). |
| 125 | COPYFF | Core | Fully implemented | Copies exactly one byte from first/source flag to second/destination flag. First operand alone supports indirection. Handles all byte values, flag indices 0/255, self-copy and aliases; synchronizes logical-word caches and validates HERE values. Writing Flag 63 only writes the report byte, not window selection. Sets ISDONE and preserves process/DOALL continuation. Native V1–V3/both profiles and original English V2 tested. |
| 126 | COPYBF | Core | Fully implemented | Reverses COPYFF: first operand is destination, second is source. Indirection resolves the destination only; the source stays literal. Shares COPYFF's exact-byte copying, boundary/self/alias handling, coherent logical-word writes, HERE range validation and silent process/DOALL continuation. Both profiles/native V1–V3 and same-DDB original English V2 comparisons tested. |
| 127 | RESET | Core | Fully implemented | Restores actual object positions from the banked start table and recomputes carried Flag 1, including zero/255 objects and repeated calls. Preserves other flags, HERE, referred-object metadata, queued input and RAMSAVE; sets ISDONE and continues nested processes/DOALL without restarting. Adds no workspace. Original English V2 and both Spectrum V3 languages accumulate the existing count and exit early with zero objects; native intentionally recomputes/continues. Those V3 differences remain explicitly pinned rather than silently accepted failures. Original V1 and hardware remain unverified. See [RESET evidence](daad-reset.md) and [V3 comparisons](daad-v3-behaviour-comparison.md). |

## Cross-cutting limitations

These are dependencies, not additional opcode slots:

- **System flags:** the array exists, but section 4.5 behavior is incomplete.
  Flags 35/36 have the corrected adjective/adverb mapping; 37/52 default to
  4/10 before database initialization. Flags 51/54–59 now hold current-object
  snapshots for SETCO and implemented selecting object actions. The Spanish
  and English parsers maintain the non-proper noun/adjective reference in
  Flags 46/47, with selected pronoun cases now compared against both V3
  originals. Implement the
  remaining system-flag semantics with the features that read or maintain them.
- **Arithmetic and flag writes:** both supplied original Spectrum V2 language
  builds confirm PLUS/ADD saturation at 255, MINUS/SUB saturation at zero,
  valid-room checks for arithmetic and LET writes to HERE, and SET's special
  acceptance of 255 in HERE. SET, CLEAR, PLUS, MINUS and LET synchronize cached
  sentence words. The V3 close-out compares selected ordinary/system
  destinations and first-argument indirection against both V3 originals;
  this does not cover every special flag. V1 evidence remains separate.
- **Logical-sentence coherence:** entry matching uses
  cached verb/noun variables as well as public flags. Automatic lookup/WHATO
  read the public noun/adjective flags. SET, CLEAR, PLUS, MINUS, LET and the
  copy/weight actions keep those caches coherent; checked writes to HERE remain
  specific to the CondActs whose original V2 behavior requires them.
  MOVE itself reads Flag 33 directly. A direction can still fail before MOVE
  if PARSE does not recognize it: conversion-noun promotion and an unknown
  first word are now covered, but general multiword parsing is incomplete.
- **Text:** BDG-font glyph output, token expansion, DAAD line breaks,
  clear/key-wait/alternate-character controls and object-action description
  insertion work. Shared bounded whole-word buffering includes nonbreaking
  glyph 127 and words spanning compressed tokens, MES/DESC and substitutions.
  Glyph IDs preserve language-specific characters without hardcoded accent
  substitutions. Generic underscore insertion and Spanish article/@ handling
  now work across MESSAGE/MES/SYSMESS, with original V2 newline comparisons.
  MODE and real per-window paging use SM32, including TIME-controlled expiry.
  Implicit object-action message policies are not all certified
  merely by completing generic text output.
- **Objects:** count/state transitions and native DOALL context are tested.
  Referenced-object snapshots and V2/V3 GET/TAKEOUT carry-limit checks include
  recursive weight; V1 retains its previous flat native weight policy.
  Other parser features remain incomplete. Quoted PARSE 1 is
  supported (see daad-secondary-parser.md). WHATO, PUTO and object-copy actions
  work; see [reference evidence](daad-object-reference.md).
  PARSE now supplies Noun 2/Adjective 2 for
  typed exclusions; DOALL honors their exact noun/adjective pair. PARSE 0
  retains clauses after vocabulary type-5 conjunctions for subsequent DDB
  PARSE calls; NEWTEXT and RESTART cancel the remaining clauses. Each PARSE
  clears Noun 2/Adjective 2, so an exclusion does not leak into the next clause.
  A state transition alone is not full object-CondAct compliance.
- **Graphics:** native BBC BDG rendering is a separate command vocabulary.
  DISPLAY/PICTURE control flow, windows and applicable graphics controls follow
  original V2 evidence; see [details](daad-display-picture-time.md).
  Legacy machine-specific graphics require conversion.
- **Versions:** native V3 flags and EXTERN semantics still need
  version-sensitive implementations; the native extension interface currently
  follows V2. Parsing all three header versions is
  only the beginning of backwards compatibility.

### Current-object compatibility and verification

`SETCO`, GET/DROP/WEAR/REMOVE/PUTIN/TAKEOUT and their six automatic forms
populate Flag 51 and snapshot Flags 54–59 before checking or moving the
selected object. CREATE, DESTROY and PLACE also select before moving;
SWAP selects its second object **after** exchanging positions. Consequently
Flag 54 is not automatically refreshed when the object's location changes:
another selection reads its new location. Failed actions with a resolved
object still select it. Every AUTO form clears an unmatched reference;
remote matches are selected for the action-specific fallback without moving.
Container actions select the moved object, not the container.
V2/V3 DOALL selects the referred object before executing its body, independently
verified against the Spectrum originals before any action overwrites the
snapshot. V1 retains the older native iteration-flags/names-only path; its
behaviour was not changed or established by the V3 correction.

Flag 55 includes recursive container contents, saturated at 255, with WEIGH's
zero-weight-container suppression and nine-container/level-ten-leaf cutoff.
This also bounds malformed cyclic object graphs. PUTO deliberately retains
the existing snapshot rather than selecting again.
Flags 56/57 are masks (0 or 128), not booleans. V2/V3 user attributes are
stored high-byte first in the DDB and exposed low/high in Flags 58/59.
V1 has no user-attribute pointer (header byte 30 is its end pointer);
Flags 58/59 are zero. Absent metadata tables give zero metadata, not stale
values or reads from file offset zero. SETCO 255 sets Flag 51 to 255 and
clears Flags 54–59, following the reference runtime's null-object handling;
other invalid object numbers report BAD DDB DATA.

HASAT/HASNAT map an attribute value to Flag `59 - (value >> 3)` and test bit
`value & 7`. Values 0–15 test the current object's two attribute bytes; the
full 8-bit argument range continues through system and user flags. The 1991
manual's documented aliases are WEARABLE (23), CONTAINER (31), LISTED (55),
TIMEOUT (87), MOUSE (240) and GMODE (247). This preserves the existing TIMEOUT
behavior. Native V3 selects alternate Flags 60–91 only when the DDB is V3 and
Flag 53 bit 1 is set; V1/V2 always use the standard Flag 28–59 range, even if
that bit is set. Every byte-sized attribute value is valid; non-null current
object numbers outside the DDB remain invalid.

Sources: the supplied 1991 manual §§4.1.3/4.5 and
[MSX2DAAD](https://github.com/nataliapc/msx2daad), specifically its
`daad_objects.c` selection helper, object initialization and action handlers,
and its `do_HASAT` helper. The native 6502 implementation is independently
written; the C source was consulted for behavior, not transplanted. That repository's custom
[licence](https://github.com/nataliapc/msx2daad/blob/master/LICENSE) is not
standard MIT: substantial reuse requires retained notices/attribution and
sales have an additional product-copy condition.

AUTOT searches the **requested** container first, then carried, worn and HERE.
Its final anywhere pass identifies a matching remote/destroyed object for the
SM52 + requested-container description + SM51 response; it does not take an
object from a different container. A recognized noun with no matching object
anywhere instead uses SM8 and clears the reference. Both original V2 language
builds confirm these fallback and null-reference distinctions on synthetic
same-DDB CPU tests; physical BBC verification remains separate.

`tests/test_master128_current_object.py` runs the assembled runtime across real
V1/V2/V3 header layouts, direct/indirected selection, all six direct/automatic
paths, resolved and unresolved failures, pre/post-move reselection, null/missing
metadata, large object indices, truncated metadata, and metadata crossing a
bank/extent boundary. DOALL tests cover snapshots across iterations, child
calls, failure continuation and count-limit cancellation. Existing MYADVENT
and Dawn Patrol regressions retain real-game object descriptions and commands.

### DOALL compatibility and verification

`tests/test_master128_doall.py` executes the assembled runtime, including the
uploaded Dawn Patrol database: `GET ALL` collects both saddle and bridle,
inventory lists them, and `DROP ALL` returns both to the tack room. Additional
fixtures cover V1/V2/V3 headers, special object positions, indirect/HERE
re-evaluation, exact-pair exclusions, duplicate nouns, 255-object bounds,
child calls, live completion status, restart, and carry-limit cancellation.

The supplied Dawn Patrol vocabulary defines `EXCEP` as type 4, value 13,
`ALL` as noun 20, and `BRIDL` as noun 106. Assembled 6502 tests type
`GET ALL EXCEPT BRIDLE` and `DROP ALL EXCEPT BRIDLE`, leaving the bridle
in the room or inventory respectively. A subsequent unqualified command
clears the exclusion. Synthetic V1/V2/V3 vocabularies use a non-English
preposition with a different value and exercise both adjective slots;
no English spelling or preposition ID is built into the parser.

Nouns and adjectives independently fill their first and second slots in
encounter order, following the MSX2DAAD reference. A single adjective in
`GET ALL EXCEPT OLD BRIDLE` therefore fills Adjective 1, not Adjective 2;
the parser does not infer adjective ownership from English grammar.
DOALL still compares the exact Flags 44/45 pair. Input is limited to
127 characters; longer lines are drained and rejected rather than allowing
a truncated exclusion to turn into an unintended `GET ALL`. Vocabulary
type-5 conjunctions retain later clauses for subsequent DDB `PARSE 0` calls.
Each call clears the noun/adjective exclusion flags; `NEWTEXT` and `RESTART`
discard the remaining clauses. This follows the MSX2DAAD
`nextLogicalSentence()` behavior without copying its parser implementation.

An initially empty search returns NOTDONE; exhausting a nonempty loop
preserves its normal DONE/NOTDONE/fall-through result. V2 retains the resolved
search location in Flag 50 even when empty, without replacing the previous
referred-object snapshot. V3 also retains the resolved search location,
matching the supplied Spectrum V3 binaries, rather than the earlier
provisional 255. V1 retains Flag 50 = 255 for an initial empty search,
provisionally following the MSX2DAAD reference rather than the 1991 manual's
initial-empty DONE sentence. The V3 no-object indicator is Flag 53
bit 0; other bits and V1/V2 Flag 53 remain untouched. Original V2 fixtures
confirm NOTDONE on initial empty searches (including zero objects), and the
normal live status on exhaustion after DONE, NOTDONE or table-end bodies.
These CPU tests are not a new hardware confirmation.

### Same-DDB original-interpreter failure comparison

On 2026-12-02, `tests/test_master128_original_object_failures.py` compared the
assembled **English 6502 runtime** with the supplied original **English
Spectrum DAAD V2.0** interpreter,
`attached_assets/ds48ie_1796074674328.p3f` (8,064 bytes, loaded at `$6000`;
embedded identifier `DAADV2.0`). Its SHA-256 is
`077e2daf883498596721d48a7da11ce708dd7ce4eb4a34b96157840b4d9869a2`.
This executes the original Z80 code, not the MSX2DAAD C reference or a Python
model of its CondActs.

Each pair receives the **identical generated DDB bytes**: uncompressed,
English Spectrum **DDB V2**, base `$8400`, three objects, valid weight and
user-attribute tables, and a controlled vocabulary/system-message table.
The generator is `failure_ddb` in the test above; this is a purpose-built
fixture, not a modified or recompiled Dawn Patrol database. All system
messages have unique markers except the deliberately empty input prompts.
Input is `GET ORB THEN DROP GEM`, followed by a fresh line `LOOK GEM`.

| Action | Direct failure | DOALL failure, for each of two objects |
| --- | --- | --- |
| GET | Object elsewhere: SM26 | Objects in room 1 while player is in room 0: SM26 |
| WEAR | Object elsewhere/not carried: SM28 | Objects here/not carried: SM49 |
| REMOVE | Object elsewhere/not worn: SM23 | Objects here/not worn: SM50 |
| PUTIN | Object elsewhere/not carried: SM28 | Objects here/not carried: SM49 |
| TAKEOUT | Object elsewhere, not in container 2: SM52, container description, SM51 | Objects here, not in container 2: SM45, container description, SM51 |

**Result: the requested action-failure behavior agrees.** All five actions:

- Emit the same system-message IDs in the same order, then return to the
  caller without executing the remaining CondActs in the failed entry.
- Discard `THEN DROP GEM`; a later PARSE reads `LOOK GEM`. The queued handler
  remains unexecuted and the fresh handler runs once.
- Continue an active DOALL through both matching objects, producing the
  expected failure-message sequence twice without moving either object.
- Match when the action process is itself called through another PROCESS,
  both with and without DOALL.

That is **20 matched ordinary-failure scenarios**, plus a **plain-DONE control**.
The control substitutes DONE for the failing action and *does* execute the
queued DROP clause without reading the second input line. This distinguishes
the failure's NEWTEXT-before-DONE semantics from ordinary DONE; it is not
an assumption that all process returns discard queued text. Tests compare
message-marker order, attempted-object and continuation counters, carried
count, current-object flags/metadata and object locations.

**Resolved V2 difference:** the original comparison found location-in-Flag-50
on Spectrum but object-in-Flag-50 natively. Both CPUs now retain the search
location (0 in the room-0 loops, 1 in GET's room-1 loop), and the failure
comparison asserts equality instead of preserving a known mismatch.
The unchanged failure fixtures dispatch on nouns with literal action operands,
so their DDB hashes below remain valid.

Follow-up tests compare direct GET, WEAR and REMOVE success/failure messages,
state snapshots and carry counts against both original V2 language binaries.
The REMOVE full-inventory DOALL cancellation and GET/TAKEOUT simultaneous
weight/count cases also have matching English/Spanish V2 comparisons.

`tests/test_master128_original_doall.py` separately isolates the state before
any action. Each fixture seeds a different current object and copies Flags
50/51, 54–59 and 34/35 into per-object trace slots using original COPYFF
CondActs. Object IDs 1/2 are distinct from search location 7; attributes,
weights and noun/adjective pairs are distinct too. The same hash-guarded
original runner and identical DDB bytes establish:

- Literal, HERE, indirect and indirect-HERE searches resolve once into
  Flag 50. Later GOTO or writes to the operand's source flag do not retarget
  the loop; explicitly writing Flag 50 does retarget the next search.
- Each accepted object becomes Flag 51 with its pre-action location and
  metadata in Flags 54–59, as well as Noun/Adjective 1. Excluded objects do
  not replace the reference. Initial-empty searches preserve the seeded one.
  Successful selection also sets live ISDONE before any body action, including
  on a bare table-end loop; initial-empty searches instead return NOTDONE.
- PROCESS callers and child calls preserve the private ascending cursor:
  a child's SETCO changes the reference without rewinding or advancing it.
- DESTROY and GET indirected through Flag 50 act on the **location-numbered
  object**, whereas indirection through Flag 51 acts on each iterated object.
  The resulting object positions, pre-action traces and final references
  match on both CPUs. These fixtures use non-container objects to isolate
  reference compatibility; recursive snapshots are independently covered by
  the [object-reference comparisons](daad-object-reference.md).

This original comparison established DDB V2 only. The subsequent
[Spectrum V3 comparison](daad-v3-behaviour-comparison.md) confirmed the same
location/reference rules for V3, whose native path is now corrected while
retaining its no-object bit. V1 is unchanged. Native bounds tests exercise
object 254 without wrapping in all three versions.

Primary DDB SHA-256 identifiers (the generator also supplies nested variants):

| Action | Direct DDB SHA-256 | DOALL DDB SHA-256 |
| --- | --- | --- |
| GET | `83ce33fb23506a0bfbfb5882fe7da6ae912abb59605c342380cad05a62893ddc` | `520b4b4b101ad303926c65c37b3cf381532abaa95c3e1e5152a3123d76906551` |
| WEAR | `92d071312e7d97977ea8171192a60474f80fa7d8bfedd42118314e1ce8c2a3a7` | `d179339e1b3ebef80e9a6b01b475e5727f6fd8e21e0cd2570010aa00a8e7b6f8` |
| REMOVE | `13c30ced2b854607e4808c96a0309bb2831aa22ef96d99ecf115fa767c57e7c8` | `c7c9c7a43f86bcd9f89d51e059926438dcffeafd8529276de3c68f6219ba4517` |
| PUTIN | `68444c0a050092904deef5e8169122698a72b2429413f080661a470d660b3ba2` | `ac9b1b4f5913d3ed84121209b2e9302bf5ce86a0795b23626268a06b44e2dc88` |
| TAKEOUT | `7f3e609c9d7330ed43932dfdb72c716375a07d744b1588212ebb711e2ce152a5` | `f92bb9d4cb42bc32f097b88e0cb8aa510869beb56f16a8dbc3fe1ed00c0b62e4` |

**Scope:** `tests/spectrum_original.py` uses the pinned `z80` CPU emulator.
It checks the original binary hash before using its mapped addresses. It
enters the original Process-0 executor at `$612d` with cleared startup flags
and the DDB's initial object locations, bypassing BASIC/ROM initialization.
Only line editing and screen character/newline/flush services are replaced;
the original parser, message selection, process dispatcher, object checks,
NEWTEXT and DOALL execute unchanged. Both runners have execution limits.
The native side runs under the existing MOS stubs. Output comparison ignores
platform cursor, wrapping and newline rendering; it does not certify exact
screen layout or article/control-code rendering.

#### Carry-count cancellation versus weight continuation

On 2026-12-02, the same test module added `carry_limit_ddb`, passing
identical uncompressed English V2 bytes to both CPUs through the unchanged
hash-guarded original runner. Each DDB has three eligible objects (IDs 0–2)
and an uncarried container (ID 3, at location 252). GET searches room 0;
TAKEOUT searches container location 3 and retrieves from container 3 using
literal operands selected by each iterated noun. The header declares four
locations so container location 3 is valid. These fixtures deliberately do
not exercise recursive weight or retrieval from a carried container.

The input and queued/fresh-clause handlers are the same as above. Every
successful action emits SM36 followed by a `[SUCCESS]` marker; failures
must skip that marker. Flags 12/13 count attempted/successful actions,
and Flags 10/11 count queued/fresh handlers.

**Result: no runtime discrepancy was found.** GET and TAKEOUT agree in all
of the following cases, both with the action process called directly and
with an additional PROCESS caller:

| Limits / weights | Ordered action messages | Attempts / successes | Final target locations | Loop behavior |
| --- | --- | --- | --- | --- |
| Count limit 0; all weights 1 | SM27 | 1 / 0 | All at original location | Cancels immediately; no repeated failure |
| Count limit 1; all weights 1 | SM36, SM27 | 2 / 1 | Object 0 carried (254); objects 1/2 unchanged | Cancels at second object; third never attempted |
| Weight limit 2; weights 63, 1, 1 | SM43, SM36, SM36 | 3 / 2 | Heavy object unchanged; light objects 1/2 carried (254) | Continues after heavy first object; reaches exact weight limit |

Each failure scenario emits `[RETURN]`, then `[FRESH]`, never `[QUEUED]`:
the pending `THEN DROP GEM` is discarded and the second input line is
actually read. Carried count, search location (Flag 50), final selected
object (Flag 51), current-object metadata (Flags 54–59), all four object
positions, and the counters agree between CPUs. The container stays at 252.
There are **12 matched limit-failure scenarios** (two actions × three
cases × two call depths).

Two additional successful-loop controls (one per action, count/weight
limits 10, all weights 1) attempt and carry all three targets, retain the
queued DROP clause, and read only the first input line. Thus queue discard
is demonstrated as a failure effect, not an artifact of the loop fixture.

Primary non-nested DDB SHA-256 identifiers:

| Action | Case | DDB SHA-256 |
| --- | --- | --- |
| GET | Count 0 | `b77a9c25031e5e59316165cb809a81747ff5f1f03b501ff816b1329a0b074920` |
| GET | Count 1 | `6ec068708a5084c1653fbfb79a511bce05320863c73c105f27e864ac3cd8b57f` |
| GET | Heavy first | `6e05a3afe4bc4b80a6a63cdf9f8811c6b413ff79363de61da294be218fe89e0e` |
| GET | Success control | `1259f22a0d9d89bee4cb100aaca78a7ac5899c5c20acfb157ecca04f009e5ebc` |
| TAKEOUT | Count 0 | `9e1aab0ea076c2d5a2368d6b64e5ba5c1c697aeacf2300521a7d8138931ab779` |
| TAKEOUT | Count 1 | `0b7008a2de9d19a0ee71074a3c157a661383b75fd3ee31547fd356e2dffad910` |
| TAKEOUT | Heavy first | `0f3a1e32ef2920df8c97ccd733e1e08c0330017fb7299750b03aa68a655e8083` |
| TAKEOUT | Success control | `31c098e4efb68e82cc1b5975b009efea28d7c456a04a15f0b34b53d89e92ebdf` |

This first comparison established only these simple limits for the emulated
English V2 binary/DDB. Later tests below add recursive weights, source-container
retrieval and both original V2 language builds. It still does not establish
V1/V3 original-binary behavior, physical hardware or full gameplay.

#### V2 count/weight precedence and recursive carrying weight

The 2026-12-02 comparison found that original V2 checks weight before count.
The native V2 handlers now use that order for GET and TAKEOUT, so a weight
failure emits SM43 and continues DOALL; a count failure emits SM27 and cancels
it. Subsequent Spectrum V3 comparisons confirmed that ordering and recursive
weight policy for V3 as well; V1 retains its previous count-first/flat path.

The V2 capacity helper now counts carried and worn roots recursively using
WEIGH's zero-weight-container rule, nine-container cutoff and saturation.
GET includes the candidate's own contained weight. TAKEOUT from a source
container already carried/worn skips the extra-weight check because the
contents are already part of carried weight; when the requested object
position equals HERE, the container match is checked first. These details
were compared against both original language binaries.

Targets 0–2 start at L (GET: L=0; TAKEOUT: L=3). Container 3 stays uncarried
at 252. Initial carried count/weight are zero; all target weights are 1
except the explicitly heavy object below. `C/W` are the ABILITY count and
weight limits. Positions below list targets 0–2; container 3 always remains
252. Success messages are each followed by `[SUCCESS]`.

| Scenario | Original and native V2 messages | Attempts / successes; final positions |
| --- | --- | --- |
| DOALL, C/W=0/0: both limits fail immediately | SM43, SM43, SM43 | 3 / 0; L,L,L |
| DOALL, C/W=1/1: first pickup reaches both exact limits, then both fail | SM36, SM43, SM43 | 3 / 1; 254,L,L |
| DOALL, C/W=0/1, weights 2,1,1: weight then count failure | SM43, SM27 | 2 / 0; L,L,L |
| Direct object 0, C/W=0/0 | SM43 | 1 / 0; L,L,L |
| Direct object 0, C/W=1/1: exact-limit success control | SM36 | 1 / 1; 254,L,L |
| DOALL, C/W=3/3: exact-limit success control | SM36, SM36, SM36 | 3 / 3; 254,254,254 |

The mixed-weight row proves cancellation follows the **selected error**:
both V2 implementations continue past SM43 on object 0, then cancel at SM27
on object 1, leaving object 2 unattempted. The all-heavy rows exhaust all
three attempts after SM43 instead. Direct actions confirm the message
precedence does not depend on DOALL. Direct and nested PROCESS call depths
have the same outcomes.

Every failure row asserts the full event order `[BEGIN]`, action messages
and success markers, `[RETURN]`, `[FRESH]`; `[QUEUED]` is absent. Thus both
CPUs discard `THEN DROP GEM`, including through the additional caller.
The original reads two actual input lines. Exact-limit controls instead
end with `[RETURN]`, `[QUEUED]`, execute no fresh handler and read only one
line. Tests assert Flags 10–13 (queue/fresh/attempt/success counters),
Flag 1, Flag 50 (L for DOALL, zero without it), Flag 51 and Flags 54–59,
plus all four final positions. Original versus native last-selected
objects and pre-action metadata match.

Verification: `python -m unittest tests.test_master128_original_object_failures -v`.

Recursive-weight cases compare the same DDB against original English and
Spanish V2, including a carried container with contents, a container candidate
with contents, and TAKEOUT from a directly carried source. These are emulated
CPU comparisons, not V1/V3 original-binary or physical BBC tests.

#### Automatic object-action fallback comparisons

`tests/test_master128_auto_get_drop.py` runs all six AUTO handlers against
both original V2 language binaries. It checks local success for GET, DROP,
WEAR, REMOVE, PUTIN and TAKEOUT, plus remote matches, known nouns with no
matching object and missing nouns. Comparisons include message order, final
object locations, carried count, current-object snapshot and process status.
The final anywhere pass selects a remote match for the action's V2 fallback;
known nouns with no match anywhere use SM8 and clear the reference. AUTOR's
remote/missing-noun response is SM23, while AUTOT retains the requested
container description for its SM52 fallback and distinguishes an unknown
object with SM8. Native V1–V3 tests continue to cover the supported profiles,
but those versions are not claimed to match unavailable original binaries.

#### REMOVE with a full inventory (V2 only)

On 2026-12-02, `remove_capacity_ddb` in
`tests/test_master128_original_object_failures.py` supplied identical
uncompressed English V2 DDB bytes to the assembled English native runtime
and `tests/spectrum_original.py`, using the same hash-guarded original
Spectrum binary described above. These are synthetic process/parser CPU
comparisons, not real-hardware tests.

Objects 0–2 start worn (253), each with the wearable bit and weight 1;
object 3 starts carried (254), weight 1. Process 0 explicitly initializes
Flag 1 to 1 to match that inventory because the original harness bypasses
startup, then sets ABILITY to the chosen count limit and strength 10.
Thus neither non-wearability nor weight can explain the failure. DOALL
searches worn location 253; noun-dispatched entries use literal REMOVE
operands. The command vocabulary and input remain `GET ORB THEN DROP GEM`
and `LOOK GEM`: GET dispatches the fixture's REMOVE body, while the DROP
and LOOK handlers only record queued/fresh-clause execution.

**Observed difference and correction:** a full-inventory REMOVE emits
**SM42 and cancels DOALL** in the original V2. Previously the native
runtime continued, repeating SM42 for each remaining worn target. The
native count-limit branch cleared the active loop for DDB V2 only at that
stage. Subsequent direct/nested Spectrum V3 comparisons confirmed cancellation
for V3 too, and its native path is now corrected. Ordinary failures and V1
behaviour remain unchanged.

Every row below is tested both directly through PROCESS 1 and through an
additional PROCESS 2 caller, for **10 matched scenarios**:

| Action body / count limit | Ordered action messages | Attempts / successes | Final objects 0–3 | Final Flag 1 | Queue and loop behavior |
| --- | --- | --- | --- | --- | --- |
| Direct REMOVE 0 / 1 | SM42 | 1 / 0 | 253, 253, 253, 254 | 1 | Discards queued clause; reads fresh line |
| Direct REMOVE 0 / 2 (passing control) | SM38 | 1 / 1 | 254, 253, 253, 254 | 2 | Retains queued clause; no fresh line |
| DOALL 253 / 1 | SM42 | 1 / 0 | 253, 253, 253, 254 | 1 | Cancels on object 0; objects 1/2 never attempted |
| DOALL 253 / 2 | SM38, SM42 | 2 / 1 | 254, 253, 253, 254 | 2 | Cancels on object 1; object 2 never attempted |
| DOALL 253 / 4 (passing control) | SM38, SM38, SM38 | 3 / 3 | 254, 254, 254, 254 | 4 | Exhausts all targets; retains queued clause |

All failures end with `[RETURN]`, `[FRESH]` and never `[QUEUED]`;
Flags 10/11 are 0/1 and the original reads two input lines. All passing
controls end with `[RETURN]`, `[QUEUED]`, Flags 10/11 are 1/0, and only
one line is read. Each SM38 is immediately followed by `[SUCCESS]`;
SM42 skips the remaining entry CondActs. Flags 12/13 assert the exact
attempt/success counts above. Both CPUs also agree on the carried count,
all object positions, search location (Flag 50), final selected object
(Flag 51), and its pre-action metadata (Flags 54–59). Explicit assertions
retain location 253, weight 1 and the wearable bit in that snapshot even
after a successful worn-to-carried transition. The already-carried object
3 is never moved or attempted.

Primary non-nested DDB SHA-256 identifiers (the generator also supplies
the nested variants):

| Body / count limit | DDB SHA-256 |
| --- | --- |
| Direct / 1 | `56a630f88cc643b3879cf6cb9c3d6ac6d11c3144527045d817084789c2a3811b` |
| Direct / 2 | `66aad1ee62df26b7693920d9e5d54241cb5f41500662ee877c23a15e60d228c2` |
| DOALL / 1 | `ed221f3a80f9e1a8254871f9a8acd3a1c560dcfcef40957e2eb6e8c54b299e10` |
| DOALL / 2 | `fffcec5612178580c1df130641952757805f96a62ac71a2095d6dd0e0218fa0c` |
| DOALL / 4 | `cb24d4d410fdc8a651ab1bc7df1abc17548e5d5af377005347c086282e70914d` |

This section's initial evidence covered the English Spectrum **V2**
count-limit path. Follow-up tests now verify the same direct/DOALL count
limits against both English and Spanish V2 originals and both native profiles.
No V1/V3 original-binary, screen-layout or physical-hardware equivalence is
claimed.

Reproduce with the test extra installed (`uv sync --extra test`) and cc65:

```sh
uv run --extra test python -m unittest tests.test_master128_original_object_failures -v
uv run --extra test python -m unittest tests.test_master128_original_doall tests.test_master128_doall -v
```

## BBC V3 raster build

The frozen V2+ rows above retain their V2 meaning. In the separate English
and Spanish V3 raster builds, `PICTURE`/`DISPLAY` support B3R1 MODE 1 and
MODE 2 pictures and `GFX 2 15` selects the fixed 96-row MODE 2 band.
`GFX 0 15` restores full MODE 1. Palette selection and Window 0 clipping
are mode-aware; all 96 picture rows precede a separate blank cell row,
with text starting at row 13. These are BBC-native hardware mappings,
not changes inferred from the Spectrum's GFX no-op.
**MODE 2 is accepted with a known boundary limitation:** rendered-frame checks
still show palette bleed into scrolling text near the split. The user accepted
closing the implementation with that issue documented; clean-frame verification
has not passed.
See [the raster format](daad-v3-bbc-raster-format-v1.md) and
[operation and testing](master128-v3-mode2.md).

## Optional compiler/extension commands

These are **not extra native slots to append to 0–127**. Their encoding and
meaning depend on the compiler, interpreter and extension protocol.

| Command family | Status | Notes |
| --- | --- | --- |
| Maluva XMES/XMESSAGE | Unimplemented | External-text protocol; do not confuse with native V3 opcode 120. |
| Maluva XPICTURE | Unimplemented | No disk-picture extension protocol. BBC BDG selection is separate. |
| Maluva XSAVE/XLOAD | Unimplemented | No extension-based saved-game protocol. |
| Maluva XPLAY | Unimplemented | No music/MML extension protocol. |
| BBC native EXTERN/SFX/CALL interface | Fully implemented | V2 dispatch and documented BBC sound/native-code contract; this is not automatic support for other platforms' machine code or extension protocols. See [details](daad-native-extensions.md). |
| Other target-specific EXTERN/GFX/SFX/CALL protocols | Unimplemented | Port each protocol and its hardware assumptions explicitly; implementing the native call mechanism does not implement arbitrary extensions. |
| Compiler `#INT` callback | Unimplemented | The V2 interrupt-vector word is not installed or called at 50 Hz. Separate from the four explicit CondActs above. |

## Evidence and source references

- Input timeout checks in
  [`test_master128_system_messages.py`](../tests/test_master128_system_messages.py)
  use deterministic MOS clock/key services with the native 6502 engine: expiry,
  disabled timers, 1–255-second conversion, first-key cancellation, delayed keys,
  queued clauses, empty input, ESCAPE and low-word/full-clock wraparound.
  A nested game loop checks that Process 2 runs again and both callers return.
  The same V2 DDB is checked against the original English Spectrum binary with
  a simulated line-editor timeout return: PARSE continues at the next CondAct,
  rather than jumping to a fixed process number. This compares process flow,
  not the Spectrum clock or keyboard implementation. Native timing has not
  been verified on physical Master hardware.
- Native dispatch, helpers, flag initialization and parameter counts:
  [`master128_interpreter.s`](../src/master128/master128_interpreter.s).
- Native process/status/default-limit regression checks:
  [`test_master128_process_loop.py`](../tests/test_master128_process_loop.py).
- Native object/text/graphics sample checks:
  [`test_master128_interpreter.py`](../tests/test_master128_interpreter.py).
- Current header/flag/process notes:
  [`daad-ddb-reader.md`](daad-ddb-reader.md).
- Supplied [1991 DAAD manual](../attached_assets/DAAD_Manual_1991_1796109070007.pdf):
  CondAct descriptions, numeric opcode table, and section 4.5 flags.
- [MSX2DAAD project](https://github.com/nataliapc/msx2daad),
  including its CondAct and parser sources:
  useful cross-checks, not unquestioned authority or proof of BBC behavior.

## Maintenance rule

Whenever a CondAct or a shared helper changes:

1. Update its row and **every affected dependent row** in this same change.
   For example, a weight/helper correction can change GET, TAKEOUT and their
   automatic variants.
2. Record remaining limitations explicitly. A recognized opcode, a passing
   opening screen, or a silent compatibility no-op is not “fully implemented.”
3. Check all claimed version-specific behavior and system-flag side effects.
   Do not silently generalize a V2 result to V1/V3.
4. Add/update focused regression checks and state whether evidence is source
   inspection, 6502 emulation, or actual Master/Spectrum comparison.
5. Update the audit date when re-auditing the inventory, and keep the
   completeness test passing. Do not change runtime behavior merely to make
   the checklist look more complete.
