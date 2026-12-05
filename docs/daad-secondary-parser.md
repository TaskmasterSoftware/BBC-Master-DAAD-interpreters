# Quoted speech and PARSE 1

## Evidence and implementation policy

The supplied 1991 DAAD manual's `PARSE n` entry defines two levels: `0`
extracts the next main logical sentence (LS), prompting only when necessary;
`1` extracts a quoted phrase from the last main LS and replaces its sentence
fields. Failure continues with the next CondAct; success moves to the next
process entry. Neither path imposes a hardcoded dialogue or game loop.

The user-supplied [MSX2DAAD reference](https://github.com/nataliapc/msx2daad)
was inspected at commit `afdd6d21406107bd2fcb969cbf2f06f234717ecf`:

- `src/daad_condacts.c`, `do_PARSE`: inverse condition and not-done status.
- `src/daad/daad_parser_sentences.c`: separate main/literal streams,
  noun-only LS recognition, and sentence-field population.

The native implementation is independently written 6502 code; no C code
was copied. That repository has a custom licence, not an unrestricted MIT
licence. Its `useLiteralSentence()` copies literal tokens over the main stream,
so it is **not** sufficient evidence for original queue or consumption behavior.

`tests/test_master128_secondary_parser.py` also executes the **same fixture
DDB bytes** on the supplied original English Spectrum V2 interpreter through
`tests/spectrum_original.py`. That harness checks SHA-256
`077e2daf883498596721d48a7da11ce708dd7ce4eb4a34b96157840b4d9869a2`
and replaces keyboard/display services only: the original Z80 parser and
process execution run. It is independent evidence, not another parser model.

## Verified behavior

Native English and Spanish builds both implement PARSE 1:

- Main parsing excludes the quoted text, including its conjunctions, from
  the outer sentence. Quotes delimit words even without an intervening space.
- PARSE 1 never prompts, reads a key, or starts an input timer.
- A quoted name such as `"GED"` is a valid noun-only LS. A quoted verb is
  also valid; both forms are required by actual Maroland conversation scripts.
- Flags 33–36/43–45 and the cached verb/noun are replaced together. Spanish
  adjective-after-noun and referent/enclitic behavior still apply.
- No remaining quoted phrase means failure **without erasing** the current
  LS. Empty, unknown-only or adjective-only quotes fail after field extraction.
- A successful quoted LS is consumed. Repeating PARSE 1 does not replay it;
  conjunction-separated quoted clauses can be consumed by subsequent PARSE 1
  calls. Main clauses remain independent and are consumed only by PARSE 0.
- A conversion noun below 20 occupies both Verb and Noun 1 in either stream,
  as observed in original V2.
- Main parsing rejects an unclosed quote or multiple quoted phrases in the
  same main LS. The original V2 comparison checks those failures too.
- A later main LS does not inherit the preceding main LS's quoted reply.
  Fresh input, modal confirmations, RESTART and full replay invalidate the
  quote. Failed object actions retain their existing main-queue cancellation.
- The input limit remains 127 characters; longer input is drained and
  rejected. Both queues use offsets in one input buffer rather than
  reserving a second 128-byte input buffer.
- Every PARSE clears done status, including absent/invalid quoted speech.
  Success/failure retain the existing process-driven continuation rules.

Synthetic fixtures exercise V1/V2/V3 with both native language profiles.
Original V2 comparisons now include both language profiles, grammar fields,
punctuation-separated quoted clauses and inherited verbs. This is not evidence
of original V1/V3 or physical Master equivalence.

## NEWTEXT and ordinary parser compatibility

NEWTEXT discards pending main clauses, but the original V2 secondary parser
restores the saved outer queue when it consumes a quoted sentence. Native
parsing now follows that behavior too. A subsequent PARSE 0 without an
intervening secondary parse instead requests fresh input and does not inherit
the old verb. The C reference clears both streams and is not authoritative here.

Spanish adjective-only `"RED"` does not populate Adjective 1 because that
profile requires a preceding noun; English does populate it. Both reject an
adjective-only LS. English pronouns/compound nouns, V3 parser status and the
INPUT window, recall and inter-character timeout behavior are described in
[the main parser evidence](daad-parse-input.md).

## Real Maroland gameplay

Both supplied databases are used unmodified, across sideways-RAM extents:

- Part 1: startup, `E`, `DI ANYA "HOLA"`, `DI ANYA "GED"`. Anya greets the
  player, then recognizes Ogin's apprentice. The test checks the distinct
  output and that the quoted verb/name, not Anya, fills the active LS.
- Part 2: startup with the decoded access word **typed**, `N`, `DI GED`
  (the game's usage response), then `DI SOLREA "GED"`. The welcome and
  six scripted key pauses lead to the guest room. `DORMIR` and three more
  scripted key pauses lead to the boat; `COGE TUNICA` really moves its object
  from location 5 to carried. No access word was earned in a full playthrough.

The replay regression uses this Part 2 route and checks that replay returns
the changed object table and all flags to the first-command baseline.
See [the replay checks](daad-maroland-end-quit.md) for the unchanged END-policy
and hardware limitations.

## Reproduce

```sh
python -m unittest tests.test_master128_secondary_parser \
  tests.test_master128_spanish_parser \
  tests.test_master128_maroland_dialogue \
  tests.test_master128_maroland_end_quit -v
make -C src/master128 profiles
```
