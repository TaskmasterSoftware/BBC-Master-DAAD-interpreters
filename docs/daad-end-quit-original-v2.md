# QUIT, END and OK: original Spectrum V2 compatibility

## Scope

The native English and Spanish interpreters now match the observed V2 control
flow, response matching, replay state and OK newline behavior. These changes
are selected by **DDB version 2**, not by language. Existing V1/V3 behavior is
unchanged; no original V1/V3 equivalence is claimed.

The fixtures execute the assembled 6502 interpreter and pinned original Z80
interpreters. They do not replace QUIT, END, OK, the dispatcher, ISDONE,
objects or the original replay instructions.

| Original image | SHA-256 |
| --- | --- |
| `attached_assets/ds48ie_1796074674328.p3f` | `077e2daf883498596721d48a7da11ce708dd7ce4eb4a34b96157840b4d9869a2` |
| `attached_assets/ds48is_1796074674328.p3f` | `848c611baca1fe8459eace68a29ab0302e4119cba3dc75358c2574c5ae5f8ecd` |

## Implemented behavior

| Behavior | Original V2 and native V2 |
| --- | --- |
| Affirmative QUIT | Continue following CondActs and set ISDONE. |
| Negative/unrecognized QUIT | Skip current entry and preserve prior ISDONE. |
| QUIT calls END implicitly | No: the game script chooses what follows. |
| Nested QUIT / active DOALL | Return normally to caller; keep iteration active. |
| Queued clauses after QUIT | Discard; the next PARSE requires a fresh line. |
| Lowercase typed response | Editor uppercases ASCII. |
| Leading spaces | Significant: compare the actual first character. |
| Response initial | Compare decoded SM30/31 without uppercasing that database byte. |
| Empty CR at either prompt | Ignore and wait inside the same prompt for a nonempty line. |
| Negative END | Abandon remaining CondActs, callers and queued input; return to BASIC without resetting flags/objects. |
| Other nonempty END reply | Reset HERE (Flag 38) to zero, unwind execution and re-enter Process 0; retain other game flags and object locations. |
| END assets/video | Keep loaded DDB/BDG maps, selected window, pens and RAM snapshot; do not rerun cold initialization. |
| Repeated END replay | Does not accumulate native or virtual process stack frames. |
| OK | Print SM15 with no added newline, then DONE, including owning DOALL continuation. Any newline in SM15 is preserved. |

END replay is not EXIT. Nonzero EXIT retains its existing cold-start path,
including flag/object and startup-video initialization. A game may deliberately
perform RESET or other initialization when Process 0 runs again; END does not
do that on the author's behalf.

## What the original harness replaces

`tests/spectrum_original.py` enters Process 0 at `$612d` in both images.
The real modal editor is `$709e` in English and `$70fe` in Spanish.
Blocking input supplies raw keys; the original editor performs insertion,
deletion, capacity checking, CR validation, ASCII uppercasing and input-pointer
replacement.

| Hardware service | English | Spanish |
| --- | --- | --- |
| Blocking keyboard | `$7310` | `$73d5` |
| Cursor drawing/removal | `$76e7` / `$76f7` | `$77ac` / `$77bc` |
| Unbuffered glyph rendering | `$75c0` | `$7685` |
| PARSE editor return service | `$7074` | `$70d4` |
| Text / newline observation | `$742a` / `$7428` | `$74ef` / `$74ed` |
| Word-buffer flush | `$7572` | `$7637` |

ROM key-click sound `$03b5` and bitmap-row lookup `$0e9e` are also stubbed.
Windows start with the actual default geometry. Modal fixtures supply SM0–33:
the original editor accesses SM33 even when it is empty. Omitting that table
entry caused the earlier apparent message-printing stall and is not fixed by
stubbing the message walker.

Replay/exit observations at `$628e` and `$6299` execute the original
instructions before re-arming the breakpoints. Replay clears Flag 38, resets
the original stack and jumps to `$6131`; it does not restore initial objects.

OK output additionally executes the real text renderer in both originals,
using the listing harness. Tests compare empty SM15, text with/without an
embedded CR, nested process return, action status and multi-object DOALL.

## Verification limits

These are CPU tests with hardware-service replacements, not physical Master
or Spectrum screen tests. Native confirmation input deliberately retains BBC
editing, ESCAPE exit and safe rejection of overlong lines. No claim is made
that BBC and Spectrum have identical editor capacities or cursor graphics.
Font wrapping, paging and generic substitutions retain their separately
documented platform adaptations.

V1/V3 retain the prior normalization, whitespace handling and END cold-replay
policy pending independent evidence. They are regression-tested, not certified
against original V1/V3 binaries.

The original V2 evidence takes precedence over the manual's ambiguous
“Initialise” wording for END. The MSX2DAAD QUIT-to-END shortcut is not used:
the supplied Spectrum binaries leave that control flow to the database.

## Reproduce

```sh
python -m unittest tests.test_master128_original_end_quit \
  tests.test_master128_v2_termination tests.test_master128_end_quit \
  tests.test_master128_maroland_end_quit -v
```
