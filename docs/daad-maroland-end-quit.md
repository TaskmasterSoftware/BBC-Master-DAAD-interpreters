# Native Maroland quit and replay regression checks

## Scope

`tests/test_master128_maroland_end_quit.py` executes the assembled Spanish
6502 interpreter against these **unmodified** supplied Spectrum V2 databases:

- `attached_assets/maroland1_1796229359877`
- `attached_assets/maroland2_1796229359879`

No process, vocabulary, system message, initial object position or live game
state is patched. All actions use keyboard input. The databases are split at
`0x3F00` over sideways-RAM extents, as in the existing Maroland startup test.
The emulator stubs MOS services; these are not physical Master 128 results.

These checks describe **current BBC behavior**, not proof of original V2
compatibility. In particular, the BBC currently does a full fresh startup on
affirmative END. The original English Spectrum V2 comparison found different
state-preservation behavior; see
[the separate evidence](daad-end-quit-original-v2.md). The secondary-parser
work does not resolve those existing END/QUIT discrepancies.

## Database evidence and input

Both games decode to:

| System message | Decoded bytes |
| --- | --- |
| 12, quit confirmation | `12 Seguro? 0D` (hex control bytes) |
| 13, play again | `12 Quieres intentarlo de nuevo? 0D` |
| 30, affirmative initial | `S` |
| 31, negative initial | `N` |

`DdbContentReader` expands the games' own token-compressed messages and
vocabulary. Assertions derive the displayed prompts from those messages,
mapping the leading Spanish inverted-question-mark code to the runtime's
current `?` substitution and CR to MOS newlines. Font/accent correctness is
not asserted.

Commands are checked against each game's vocabulary, not assigned guessed
verb IDs. The tests resolve `FIN` and inspect its actual Process 5 entries:

- Part 1 has **two consecutive `QUIT; END` entries**, followed by DONE.
  A negative reply to the first QUIT therefore reaches the second one.
  Both must be declined before normal play resumes.
- Part 2 has one `NOTAT 43; QUIT; END` entry. At location 43, FIN is an
  incorrect access word, not a way to quit.

Part 1's introduction uses ten key inputs for its PAUSE/ANYKEY steps before
the first command. Part 2 uses one startup key, the access word, and one key
after acceptance. The Part 2 access word is resolved from the entry guarded
by `AT` at the access-code location and then from that entry's vocabulary
selector. It currently resolves to `NUKA`. This is a genuine typed access
word, **not** a claim to have earned it by completing Part 1.

## Assertions

- Declining all applicable QUIT checks resumes normal input. A typed MIRAR
  produces the current location description before another FIN.
- Confirming QUIT reaches END through the actual game script; END is not
  automatically called by the interpreter's QUIT handler.
- Affirmative END restarts the title/introduction and game. A queued
  `FIN Y MIRAR` clause is discarded rather than executing MIRAR after replay.
- Read-only snapshots at successful MOS key reads compare **all 256 flags**
  and the object state at equivalent first-command boundaries before and
  after replay. Snapshots never modify memory.
- Part 1 types `DEJA PERGAMINO`, actually moving the initially carried scroll
  to the current room, then `EXAMINA CUBO VACIO` to establish both noun and
  adjective referents. Replay restores the scroll's initial carried position,
  all other object positions and the initial flags.
- Part 2 goes north, types `DI SOLREA "GED"` to answer the council, consumes
  six scripted key pauses plus one native More key, types `DORMIR`, consumes three overnight key pauses,
  and types `COGE TUNICA` on the boat. It then types `EXAMINA TUNICA BLANDO`
  to set both saved referents. The tunic genuinely moves from room 5 to carried
  (254), and real turns change flags, including the elf's progression flag.
  Replay restores **all** initial flags and object positions, including that
  changed tunic. The route uses only vocabulary-checked keyboard input.
- After replay, `DEJALO` has no noun/adjective to inherit. Both parsed noun
  and adjective and both saved referents are `FF`.
- A negative END returns to the caller with the original processor status
  (including decimal mode) and stack. No Escape fallback is supplied.
  Every consumed key is recorded: the deliberately appended
  `SHOULD NOT BE READ` input remains entirely unread.
- No unsupported CondAct, bad-DDB or game-error diagnostic appears anywhere
  on these quit/replay paths.
- A separate access-gate regression confirms that typing FIN before the
  correct Part 2 access word is rejected and does not show either modal prompt.

## Speech regression and explicit coverage limits

The historical `UNSUPPORTED CONDACT 49` at `DI GED` was hexadecimal opcode
73, **PARSE**, operand 1, not decimal opcode 49 (PLUS). Secondary parsing is
now implemented rather than bypassed: bare `DI GED` follows the game's usage
response, while `DI SOLREA "GED"` supplies the name through the quoted LS.
`tests/test_master128_maroland_dialogue.py` separately verifies that recovery,
the council's welcome, and taking the tunic. It also goes east in Part 1 and
types `DI ANYA "HOLA"` and `DI ANYA "GED"`, asserting distinct genuine replies
and parsed fields. Neither DDB nor live game state is modified.

See [quoted-speech evidence](daad-secondary-parser.md) for the original V2
comparison, queue semantics, and compatibility limits. Changed-object replay
is now demonstrated in **both** parts, but this is not a complete playthrough,
an earned Part 2 access word, victory/death ending coverage, an original
Spanish interpreter comparison, or a physical Master confirmation. No font
changes are included.

## Reproduce

For physical-machine preparation and an unfilled observation sheet, see
[the Master keyboard checklist](master128-maroland-hardware-check.md).
That sheet is not evidence of a completed hardware run.

```sh
python -m unittest tests.test_master128_maroland_end_quit -v
python -m unittest tests.test_master128_maroland_dialogue \
  tests.test_master128_secondary_parser -v
python -m unittest tests.test_master128_end_quit \
  tests.test_master128_spanish_parser tests.test_master128_text_colours \
  tests.test_master128_interpreter -v
```
