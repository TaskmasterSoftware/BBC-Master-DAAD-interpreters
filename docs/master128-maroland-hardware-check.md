# Maroland quit/replay: physical Master checklist

## Status and evidence boundary

**Physical run: OPERATOR-REPORTED PASS.** The operator reports Run A, Run B,
and Run C confirmed on a physical machine. Run A specifically confirmed that
`MIRAR` resumes play and that quitting returns to BASIC, where
`PRINT "BASIC OK"` prints `BASIC OK`. Run B and Run C were reported confirmed.
The model, MOS/BASIC versions, build and database hashes, detailed screen
transcript, and photo/video evidence were not supplied. Do not infer those
details from the emulator results.

Preparation is based on `tests/test_master128_maroland_end_quit.py` and
[its coverage notes](daad-maroland-end-quit.md). The development rerun of
`python -m unittest tests.test_master128_maroland_end_quit -v` passed all
three tests. It executes native 6502 code with simulated MOS services:
it does not verify the physical keyboard, real MOS, filing system, or
loader-to-BASIC return.

These instructions check the **current BBC implementation**, including
fresh-start replay. They do not establish original Spanish/V2 compatibility
or complete either game. See [original V2 evidence](daad-end-quit-original-v2.md)
for known differences. Accent/font fixes and other CondActs are out of scope.

## Prepare and identify the test disc

Build from the repository root:

```sh
make -C src/master128 spanish
git rev-parse HEAD
git status --short
sha256sum generated-artifacts/master128_interpreter_spanish.bin \
  src/master128/master128_asset_loader.bas \
  attached_assets/maroland1_1796229359877 \
  attached_assets/maroland2_1796229359879
```

Keep that output with the hardware observations; record local changes as
well as the revision. Copy the Spanish binary to the disc as **DAADRUN**,
and copy the supplied databases byte-for-byte as **MARO1DB** and **MARO2DB**.
Copy their matching no-picture graphics/font files as **MARO1GR** and
**MARO2GR**. The `GR` files are required even though this checklist exercises
text-only play.
Their reference SHA-256 values are:

| Disc file | Supplied file | SHA-256 |
| --- | --- | --- |
| MARO1DB | `attached_assets/maroland1_1796229359877` | `09542a033b2115acdb7db9ae4c554d95fb0b8eb88820e394f99b38196ab26a1f` |
| MARO2DB | `attached_assets/maroland2_1796229359879` | `5b88092ad2c3197d51db3dd91bd9d885e6fc69b73ccf9ead25cea517b0c6b419` |

Use the normal tokenized **LOADER** from
`src/master128/master128_asset_loader.bas`; renaming the ASCII listing
does not tokenize BBC BASIC. See the
[loader instructions](../src/master128/README.md#minimal-asset-loader).
**The loader overwrites eligible sideways RAM.** Protect any banks used by
live software with its `liveMask%` setting before running it. Do not change
bank assignments just to force a test to launch.

For each independent run below, use `CHAIN "LOADER"` and enter **MARO1** or
**MARO2**. The loader selects the matching `DB` and `GR` files. Do not use the
English runtime or modify either DDB. After normal exit the loader program has
been replaced; use `CHAIN "LOADER"` again, not `RUN`.

## Keyboard notation and startup

- Every command/reply listed below ends with **Return**, including `S`
  and `N`. Type uppercase, without the backticks.
- **Space** means a single press and release at a pause, without Return.
  Wait for the display to settle before the next action. Do not hold keys,
  paste the whole sequence, or type ahead into another prompt.
- Test input uses NUL bytes to satisfy simulated key reads. On the real
  machine use Space instead; the pause counts below are emulator-derived
  checkpoints, **not hardware observations**. Record any timing/count
  differences. If a timed pause advances by itself, do not send its key
  to the subsequent command prompt.
- Record any additional pagination prompts and keys separately. If it is
  unclear whether a screen is a pause or command prompt, stop and capture
  it rather than blindly sending the next input.
- Do not use Escape, BREAK, or reset for a successful exit. If recovery
  requires one, record the run as failed or blocked.

**Start Part 1:** advance the introduction with Space at each pause.
The emulator consumes **ten** startup keys before the first command.

**Start Part 2:** one startup Space, then `NUKA` at the access-word prompt,
then one Space after acceptance. `NUKA` is decoded from this database;
typing it does **not** mean Part 1 has been completed.

On replay repeat the same startup procedure for the selected part.

Both databases supply system messages 12/13 containing `Seguro?` and
`Quieres intentarlo de nuevo?`, and reply initials 30/31 containing
**S/N**, not Y/N. The leading inverted question mark may currently appear
as `?`; record wording but do not fail this check solely for known
accent/font rendering. A successful S/N path is consistent with the
database values; visual hardware observations alone cannot prove the
internal message lookup mechanism.

## Run A — decline, resume, then return to BASIC

Run separately for each part from a fresh load.

| Step | Part 1 keyboard input | Part 2 keyboard input | Expected checkpoint |
| --- | --- | --- | --- |
| 1 | Part 1 startup | Part 2 startup | Normal game command prompt |
| 2 | `FIN` | `FIN` | `Seguro?` |
| 3 | `N` | `N` | Part 1: a **second** `Seguro?`; Part 2: normal game prompt |
| 4 | `N` | No input | Part 1 now resumes normal game input |
| 5 | `MIRAR` | `MIRAR` | Current location description, then normal command prompt; no replay question |
| 6 | `FIN` | `FIN` | `Seguro?` |
| 7 | `S` | `S` | `Quieres intentarlo de nuevo?` |
| 8 | `N` | `N` | Return to BASIC without Escape |

Part 1's double question is intentional: the unchanged game has two
successive `QUIT; END` entries. Do not interpret the second as a failed
negative reply. Affirming the first question proceeds to END and does not
require a second `S` at another quit question.

After step 8, **type nothing for five seconds**. Record any unexpected
commands, errors, reappearing game text, or automatic input. Then type
`PRINT "BASIC OK"` and Return; expect `BASIC OK` and a clean BASIC prompt.
This is a visible return/keyboard check, not a measurement of CPU status
or stack preservation.

## Run B — change state, replay, and discard a queued command

Run separately for each part from a fresh load. Capture the first command
screen as a baseline, then follow the applicable column.

| Step | Part 1 keyboard input | Part 2 keyboard input |
| --- | --- | --- |
| 1 | Part 1 startup | Part 2 startup |
| 2 | `DEJA PERGAMINO` | `N` (north, at a normal game prompt) |
| 3 | `EXAMINA CUBO VACIO` | `DI SOLREA "GED"` (include the quotes) |
| 4 | No input | Advance six council pauses with Space as prompted |
| 5 | No input | `DORMIR` |
| 6 | No input | Advance three overnight pauses with Space as prompted |
| 7 | No input | `COGE TUNICA` |
| 8 | No input | `EXAMINA TUNICA BLANDO` |
| 9 | `FIN Y MIRAR` | `FIN Y MIRAR` |
| 10 | `S` at `Seguro?` | `S` at `Seguro?` |
| 11 | `S` at the replay question | `S` at the replay question |
| 12 | Repeat Part 1 startup | Repeat Part 2 startup, including `NUKA` |
| 13 | Wait at the first normal command prompt | Wait at the first normal command prompt |
| 14 | `DEJALO` | `DEJALO` |
| 15 | `FIN`, then `S`, then `N` at their respective prompts | `FIN`, then `S`, then `N` at their respective prompts |

Before step 9, record the actual drop/take and examine responses. Part 1
must really drop the initially carried scroll; Part 2 must really reach
the boat and take the tunic. If that route stops, record the exact command
and screen; do not patch objects, flags, locations or process tables.

At steps 11–13, expect the title/introduction and initial location again.
Compare against the baseline: the queued `MIRAR` must not produce an
additional automatic look/turn before any new command. Record or film this
transition, since normal startup itself describes the location.
`DEJALO` must not inherit the pre-replay CUBO/VACIO or TUNICA/BLANDO
referents. Record its exact response rather than guessing fixed wording.

Repeat the idle BASIC check from Run A after step 15. The queued `MIRAR`
must not reach BASIC either. Do not type the emulator sentinel
`SHOULD NOT BE READ`: it is an unread-input assertion in the host harness,
not a safe physical keyboard instruction. This manual check does not prove
that arbitrary typeahead remains unread.

The automated test compares all 256 flags and object positions and checks
processor status/stack. A screen-only run cannot make those assertions.
Record visible fresh startup and responses separately from those emulator
measurements; do not claim an all-memory hardware comparison.

## Run C — Part 2 rejects FIN at its access gate

Fresh-load MARO2. Press the first startup Space, then type `FIN` and Return
**instead of NUKA** at the access prompt. Expect `Clave incorrecta.` and no
`Seguro?` or replay question. Record any pause; advance it only when asked.
Then enter `NUKA` when the access prompt is available again, advance the
acceptance pause, and use `FIN`, `S`, `N` at the normal game/confirmation
prompts to leave normally. Repeat the idle BASIC check.

The automated gate regression stops with Escape after observing the rejection.
Continuing through NUKA here is an additional manual recovery check, not
an already-passed emulator assertion.

## Physical observations — operator to fill in

Do not enter expected text as though it was observed. Use PASS, FAIL,
BLOCKED, or NOT RUN and attach photographs/video or a verbatim transcript.
Record unsupported-action, bad-DDB, or game-error diagnostics as failures;
record cosmetic font issues separately without fixing them in this task.

| Identification | Actual value |
| --- | --- |
| Date and operator | User-reported; date and operator name not supplied |
| Master model / MOS / BASIC versions | Not supplied |
| Filing system, storage/transfer method, ROMs and eligible RAM banks | Not supplied |
| Source revision and local changes | Not supplied |
| Spanish DAADRUN hash and size | Not supplied |
| Loader hash, tokenization method, liveMask setting | Not supplied |
| MARO1 / MARO2 hashes verified after transfer | Not supplied |
| Evidence references | User reported results in chat; no photo/video or transcript supplied |

| Physical check | Part 1 | Part 2 | Actual observations / evidence |
| --- | --- | --- | --- |
| Startup and pause counts | CONFIRMED (Run A/B report) | CONFIRMED (Run A/B report) | Detailed counts not supplied |
| A: database wording and S/N replies | CONFIRMED (Run A report) | CONFIRMED (Run A report) | Exact wording not transcribed |
| A: two decline prompts / one decline prompt | CONFIRMED (Run A report) | CONFIRMED (Run A report) | Detailed prompt transcript not supplied |
| A: MIRAR resumes play | CONFIRMED (explicit report) | CONFIRMED (explicit report) | — |
| A: negative replay returns cleanly to BASIC | CONFIRMED (explicit report) | CONFIRMED (explicit report) | `PRINT "BASIC OK"` printed `BASIC OK` |
| B: real object change and examine response | CONFIRMED (Run B report) | CONFIRMED (Run B report) | Exact response not supplied |
| B: affirmative replay and fresh startup | CONFIRMED (Run B report) | CONFIRMED (Run B report) | — |
| B: no automatic queued MIRAR | CONFIRMED (Run B report) | CONFIRMED (Run B report) | — |
| B: DEJALO has no old referent | CONFIRMED (Run B report) | CONFIRMED (Run B report) | Exact response not supplied |
| B: final BASIC return and no leftover command | CONFIRMED (Run B report) | CONFIRMED (Run B report) | — |
| C: access-gate rejection, recovery and exit | Not applicable | CONFIRMED (Run C report) | Exact transcript not supplied |
| No unsupported/bad-DDB/game-error diagnostics | CONFIRMED (Run A/B report) | CONFIRMED (Run A/B/C report) | No diagnostic details supplied |

**Overall physical result: OPERATOR-REPORTED PASS for Runs A, B, and C.**
The task check is reported complete for both parts. Hardware identity and
supporting media/transcripts remain undocumented; the separate emulator
assertions about every flag, object byte, processor status, and stack are not
physical measurements.
