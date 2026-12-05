# BBC V3 behaviour comparison against supplied originals

## Initial audit result

The 2026-12-05 audit ran **74 database fixtures in both languages**:
148 original Spectrum V3 runs and 148 BBC V3 text-only runs.

- **29 fixtures matched** every selected observation.
- **45 fixtures differed** in at least one selected observation.
- Those are fixture counts, not counts of missing CondActs. Several fixtures
  exercise one CondAct; some differences are existing, intentional BBC policies.
- English and Spanish agreed on the observed flag/object differences. Their
  object-description text can differ according to language-specific article rules.

**XMES was the last missing intended opcode, but opcode coverage alone is not
full V3 compatibility.** The initial audit changed no gameplay runtime code.
The user then approved correcting the existing V3 paths in both V2+ and the
separate V3 builds, without changing V1/V2 database behaviour.

## Corrections and expanded regression suite

The mismatches from the initial audit, other than the explicitly retained
RESET policy, were corrected in the shared V3-database paths before the
V2+ freeze. Those corrections reach all six binaries: English/Spanish V2+,
V3 text-only and V3 raster.
V1/V2 database paths retain their established behaviour. This correction suite
did not change graphics/storage formats. Subsequently,
[native XMES](daad-v3-xmessages.md) was added to the separate V3 builds with
its own original-binary comparisons; V2+ does not acquire the new opcode.

The suite includes the initial 74 fixtures plus carrying-limit loops in
direct/nested processes, REMOVE cancellation, recursive candidate/carried
weights, carried/worn containers, DOALL body ISDONE, raw confirmation initials,
main/secondary PARSE completion, PUTIN response/special-position cases and
TAKEOUT literal/special container positions.
It compares selected flags, all object positions and applicable response text
against both Spectrum V3 language originals for each native build.
There are now **124 fixtures per native build/language combination**:
122 must match and two pin the unchanged RESET differences. Across all six
binaries this gives **744 original/native fixture comparisons**.

Additional TAKEOUT evidence: V3 uses the literal container-position operand,
including 255, rather than substituting HERE as the old native path did.
A non-object container position contributes no object-description text.
The V3 checks now cover these cases without altering V1/V2 bounds/resolution.

The original RESET differences are pinned explicitly, not accepted by a
general "known failures" allowance. All other suite fixtures require equality.

## Remaining V3 checks: close-out

`tests/test_master128_v3_compatibility.py` adds **279 fixtures**, compared
against both Spectrum V3 language originals in the separate V3 text and
raster builds: **1,116 additional original/native comparisons**.
These checks deliberately do not extend or alter the frozen V2+ binaries.

| Area | Fixtures | Observations |
| --- | ---: | --- |
| Object lists | 68 | Empty/one/two/four objects, vertical/continuous modes, LISTED initially clear/set, direct/HERE/indirect LISTAT, special positions, text and referred-object preservation. |
| Parser | 85 | Preservation of unrelated Flag 53 bits, PREPFIRST/UNRECWRD, conversion nouns, later explicit verbs, adjectives/adverbs, pronouns, Spanish enclitics, queued clauses and quoted secondary parsing. |
| Flag writes | 118 | SET/CLEAR/PLUS/MINUS/LET, direct/indirect first operands, eleven selected ordinary/system destinations, and immediate next-entry verb/noun matching. Invalid HERE writes are not included. |
| DOALL | 8 | Carried/worn/not-created positions and indirect selection, in direct/nested processes, including status and referred-object snapshots. Supplements the broader DOALL cases in the existing suite. |

Three demonstrated mismatches were corrected **only for V3 databases in
the separate V3 builds**:

1. Empty LISTAT prints SM53 verbatim, without adding a newline.
2. Conversion nouns become implicit verbs only after the whole clause has
   been scanned. A later explicit verb wins; unknown words encountered before
   that explicit verb do not incorrectly set UNRECWRD.
3. English ignores a second adjective before Noun 1, rather than assigning
   it to Adjective 2.

Explicit original-result assertions require the queued-clause snapshots and
next-entry markers to execute; agreement between unused zero markers cannot
pass as evidence. Fixtures use valid response rows and vocabulary classes
0–6, not the originals' unchecked out-of-range dispatch.

Additional controls preserve the existing V1/V2 empty-list output in both
V3 build families and compare the affected V2 parser paths against the
frozen native build. Both frozen V2+ binaries retain their recorded SHA-256
hashes.

Together with the existing suite, there are **1,860 original/native
comparisons**: 1,848 require equality and 12 pin the two documented RESET
policies across the six baseline build/language combinations. The new
V3-only suite has no expected differences.

## Method and evidence limits

`tests/spectrum_v3_original.py` executes the uploaded, SHA-256-pinned
`DS128KE3` and `DS128KS3` images as actual Z80 instructions. Each fixture's
unchanged V3 DDB bytes also run through the assembled BBC V2+, V3 text-only
and V3 raster engines as actual 6502 instructions.

The reference runner enters the originals' Process-0 startup call target
`&6499`, independently mapped from the `CALL` at `&6126`. It validates the
dispatch table and text entry against each pinned image. It initializes the
flag/object blocks, default window and empty parser line normally prepared
by startup. Fixtures set the limits and logical words they depend upon.

The runner replaces **screen output, flush/drawing services, main line input,
and modal confirmation input**. It does not replace CondAct handlers,
process dispatch, parsing, object searches, weight calculations, comparisons
or END's restart/exit branches. The confirmation service supplies uppercase
nonempty lines; this pass therefore verifies the caller's branches/status,
not the original editor, empty confirmations or its timing.

Observed original text is captured at its text entry, not from a rendered
screen. BBC VDU commands are stripped before comparing text; MOS LF/CR is
normalized to one logical CR. Where input/response text is compared, only
each exact supplied BBC editor prompt/echo transcript is removed: the original
editor is replaced by the reference runner. Extra action newlines are **not**
discarded.
Selected public flags, probe marker flags and all defined object positions
are compared; the audit does not claim that all internal state is identical.

Both CPUs run in test harnesses, **not full machine emulators**. This is not
a physical-machine, screen timing, original boot or full-gameplay test.
Raster binaries now run the same text/gameplay fixtures, without raster assets
or an active split. This does not verify rendered graphics or interrupt timing.

## Initial compatibility differences, now corrected

| Area | Original V3 observation | BBC V3 before correction |
| --- | --- | --- |
| DOALL | Flag 50 holds the search location. Selecting an iteration object updates Flag 51 and its attribute snapshot. HERE/indirection are resolved once; changing Flag 50 changes the next search location. An empty search retains the requested location in Flag 50. | The provisional V3 path reports object numbers in Flag 50, leaves the seeded referred-object snapshot in place, dynamically re-evaluates HERE/indirection, and reports 255 for the empty search. Nested calls and exclusions do not remove these differences. |
| GET and TAKEOUT | If count and weight both fail, SM43 (weight) wins. | SM27 (count) wins. Isolated count-only, weight-only and successful moves produce the same observed state in the direct fixtures, although BBC appends a newline. |
| AUTOW, AUTOR, AUTOP, AUTOT | A remote match becomes the referred object with its pre-action snapshot. No matching object clears Flag 51 to 255 and uses SM8; an absent noun uses the action-specific fallback. | The older V3 paths do not select/clear the same reference and can choose a different response. AUTOT also retains punctuation the original suppresses in the tested container description. |
| QUIT | An affirmative response sets done status, so following ISDONE succeeds. | The non-V2 path preserves the prior false status, so that ISDONE fails. Negative and space-prefixed responses match the selected branch observations. |
| END | Affirmative replay preserves the marker flag and object state, clears HERE and starts Process 0 again. | The V3 cold-replay path loses the marker and reaches the confirmation again. The second negative response in the fixture ends the run. |
| OK | Prints SM15 without automatically adding a newline. | Adds a newline. |
| PARSE | After the successful main parse in the nested fixture, ISDONE succeeds in the next response entry. | ISNDONE succeeds instead. The successful parse's status propagates into a following SYNONYM test and must not be mistaken for a defect in SYNONYM itself. |
| Automatic-action text | The tested responses have no forced trailing newline. | The shared BBC action output appends one, including otherwise matching AUTOG/AUTOD results. |

### RESET: known policy differences, not a new regression

With Flag 1 deliberately seeded to 7:

- Original V3 with zero objects retains 7 and ends the process before the
  following marker; BBC recomputes zero and continues.
- With three objects, including one carried object, original V3 increments
  the seeded count to 8; BBC recomputes the actual count as 1.

This matches the already documented V2-original/native distinction. It is
reported separately so that original quirks are not silently classified as
new V3 requirements.

## Observations that already matched before correction

- RAMSAVE/RAMLOAD partial limits 0 and 90, full limit 255, object restoration,
  and the no-snapshot continuation/status fixture.
- ADD/SUB saturation at both ends in eight operand-pair fixtures.
- SET, CLEAR, PLUS, MINUS and LET in the five tested ordinary-flag fixtures.
- HASAT with and without the alternate attribute-bank selector.
- Four main-parser fixtures: preposition before noun, unknown word after
  verb, unknown word before noun, and ordinary verb/noun extraction.
  This only covers the listed inputs; it does not close the broader parser
  compatibility work.
- SYNONYM preserves both false and true done status when isolated from PARSE,
  including the 255/255 no-change form, and produces the same logical words.
- Negative and space-prefixed QUIT branch results.

AUTOG/AUTOD reference selection and response-message choices matched in their
six remote/unknown/absent-noun fixtures, but their text has the trailing
newline difference and therefore those complete observations were not counted
as initial matches. Their output now matches. Direct REMOVE count/success
decisions also matched apart from the newline; the expanded suite additionally
confirms count-failure cancellation in direct and nested DOALL loops.

## V2 control checks

Seven additional English-original controls changed only the DDB version byte
to 2 and used the existing V2 reference harness:

- DOALL literal, GET simultaneous limits, TAKEOUT simultaneous limits;
- affirmative QUIT, END warm replay, OK newline;
- successful PARSE done status.

V2 and V3 agreed on the selected flag observations. GET/TAKEOUT response
messages and OK text also agreed. Modal prompts are not compared between
these harnesses because the V3 runner replaces the modal editor/prompt
service while the V2 runner executes it.

These controls support extending the corresponding V2-compatible BBC paths
to V3, but do not justify applying every V2 rule to V3.
No V1 original was mapped or executed in this audit.

## Native regression verification

The close-out verified 110 test methods across the compatibility, baseline
behaviour, object-list, process-loop, V3 text, XMES, memory-budget, MODE 2
and split-diagnostic suites. All current assertions pass. This includes
the 1,116 new comparisons and the existing 744-comparison baseline.
Current linked sizes and protected reservations are recorded in the
[memory budget](master128-interpreter-memory-budget.md).

The unchanged English split IRQ moved with the parser code. Tracing both
the accepted package and the new image confirmed a one-cycle page-crossing
change in each IRQ path: VSYNC 738 → 737, timer 225 → 226. The strict
per-language CPU assertions now reflect those measured paths; timer values,
delay constants and split-screen logic were not retuned. This does not
reopen or claim to resolve the accepted rendered boundary-palette limitation.

## Coverage limits

The identified list/parser/flag/DOALL check areas now have original-binary
regressions. This is bounded compatibility evidence, not exhaustive proof
for every possible database or input.

- Every failure/DOALL combination for GET, REMOVE, TAKEOUT and AUTO actions.
- Every recursive depth/saturation edge. Representative recursive weights,
  exact limits and carried-container cases are now compared.
- Every possible parser sentence or system-flag interaction. Selected
  unknown-word, conversion-noun, adjective, pronoun and queued/quoted cases
  are covered above; original editor/keyboard timeout behaviour is not.
- Arithmetic writes to every special flag and all indirection aliases.
- CPC/C64 agreement on these non-graphics paths; the user selected Spectrum
  as the benchmark rather than requesting a cross-platform gameplay audit.
- Raster graphics, split-screen interrupts, disk services and XMES have
  separate test suites; their results are not inferred from this comparison.
  Complete-game playthroughs under a full-machine emulator are also separate.

The tests now require equality, except for the two explicit RESET policy
fixtures; they no longer treat the corrected discrepancies as expected failures.

## Reproduce

```sh
uv run --extra test python -m unittest \
  tests.test_master128_v3_behaviour tests.test_master128_v3_compatibility -v
```

The baseline checks all three native build families; the close-out checks
only the separate V3 families. Both compare against their corresponding
original language binary. A new flag, object or applicable response-text
difference fails the test. The seven selected V2-original controls are
retained separately.
