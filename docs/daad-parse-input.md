# PARSE, NEWTEXT and INPUT

## Scope and evidence

Both native language builds share the complete CondActs. Language grammar
is selected at assembly time, not by carrying both parsers in each binary.
The implementation is independently written 6502 code.

The 1991 manual's parser, flags, INPUT and TIME sections are cross-checked
against the SHA-pinned original English and Spanish Spectrum V2 binaries.
`tests/test_master128_parse_input.py` executes the same DDBs on original Z80
and native 6502 code. Grammar comparisons supply lines to the original
parser. Editor comparisons additionally run the actual original editor,
substituting keyboard and display services rather than its decisions.

The real-editor checks matter: a timed-out partial line is **not** parsed;
the existing logical sentence remains unchanged. Flag 49 bit 7 reports
timeout and bit 6 exposes the edit buffer, including an empty one. INPUT option 4 decides
whether the next edit recalls that text. Merely substituting an empty input
frame cannot establish these details.

Native tests also exercise the shared implementation with V1/V3 databases.
There are no independently executed original V1/V3 binaries or physical
Master confirmations for this change. V3 Flag 53 bits 4/5 follow the
documented PREPFIRST/UNRECWRD extensions; bit 2 retains its separate Spanish
enclitic-suppression behavior.

## Sentence extraction

- PARSE 0 takes the next main sentence, prompting only when no clause remains.
  Every nonzero operand selects the quoted secondary stream, matching V2.
  The first operand supports the normal indirect-flag form.
- Every PARSE clears ISDONE. Failure continues the current CondAct entry;
  success advances to the next entry. Processing remains controlled by the DDB.
- Words are matched using their first five characters while consuming their
  whole spelling. Unknown words do not erase recognized fields or invalidate
  a sentence containing a recognized verb or noun.
- Nouns below 20 become both Verb and Noun 1 when no explicit verb precedes
  them. Noun-only sentences are valid without a fabricated verb.
- Conjunction vocabulary and punctuation separate clauses. Queued clauses
  may inherit their preceding verb; fresh input does not. Inherited-verb
  clauses do not replace the pronoun's original noun/adjective.
- English puts adjectives preceding Noun 1 in Adjective 1, and subsequent
  adjectives in Adjective 2. Repeated noun synonyms describe one compound
  noun, allowing `PAINT PARK BENCH WITH BRUSH` to retain BRUSH as Noun 2.
- Spanish attaches adjectives to preceding nouns and deliberately does not
  merge compound-noun synonyms. Vocabulary pronouns work in both languages;
  Spanish additionally handles the documented suffixes and HABLAR exception.
- Pronoun references use Flags 46/47, retain noun/adjective pairs and do not
  replace the reference for proper nouns below 50 or noun-only phrases.
  A pronoun can fill either noun slot; English suppresses a duplicate Noun 1.
- Quoted speech has its own clause/verb continuation. See
  [secondary parsing](daad-secondary-parser.md) for ownership and consumption.

## NEWTEXT

NEWTEXT cancels remaining main clauses but does not erase the current
sentence or its quoted text. A subsequent PARSE 0 requests fresh input.
A subsequent secondary PARSE restores the saved outer queue, including when
NEWTEXT was issued before it. This follows original V2 behavior, not the
C reference's combined-stream clearing policy.

## INPUT stream options

INPUT consumes **two** operands. Flag 41 stores the raw stream byte. When
input actually begins, its low three bits select a window; zero selects the
current print window rather than unconditionally selecting window zero.
The prior output window, cursor and colours are restored after input.
The BBC retains its existing DDB prompt, newline and `> ` marker convention.

Only options' low three bits are stored in Flag 49 bits 3–5:

| Option | Behavior |
| --- | --- |
| 1 | Clear the selected input window after a completed edit. |
| 2 | Reprint the completed line in the restored print window, even if it is also the input window. |
| 4 | Recall and redraw partial input on the next edit after a timeout. |

Options combine by addition. INPUT preserves TIME's low three bits and the
existing result/recall bits. It sets normal action status and does not read
input itself. Queued clauses and secondary parsing do not prompt, switch
input windows, clear windows or start keyboard timers.

## TIME and editing

Flag 48 is the timeout in whole seconds. Zero disables it. TIME option bit 0
limits timeout to waiting for the first accepted character; clearing that
bit enables an inactivity timeout between characters as well. Each accepted
character/edit restarts the latter timer. An empty DELETE does not cancel
the first-character wait.

On timeout, PARSE fails without modifying the prior sentence. It sets Flag
49 bits 7 and 6, even when the edit buffer is empty. With INPUT option 4, the
next edit redraws and continues that partial line; otherwise it starts
empty. A completed line clears both result/recall bits.

BBC DELETE and emulator backspace edit the line without erasing the input
marker. Input is bounded to 127 characters plus a terminator. Overflow is
drained and rejected even if subsequently edited, so a truncated exclusion
cannot accidentally execute `GET ALL`. Escape still returns to BASIC,
including from a redirected/timed input window.

## Memory and checks

Both profiles remain under the existing 16,384-byte code/table limit and
resident-allocation limit. Shared flag comparisons, object-name reads,
object selection and frame initialization were compacted without removing
features. The active font, loader reserve and growth reserve remain protected.
The full filled-artwork opt-in test is not required for parser regressions.

```sh
make -C src/master128 profiles
python -m unittest tests.test_master128_parse_input \
  tests.test_master128_secondary_parser tests.test_master128_process_loop \
  tests.test_master128_spanish_parser tests.test_master128_input_editing \
  tests.test_master128_system_messages -v
```
