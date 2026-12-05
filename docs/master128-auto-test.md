# AUTOG/AUTOD hardware test

`AUTOACT.DDB` is a self-checking, five-page test for the native Master
interpreter. It executes the actual AUTOG (31) and AUTOD (32) CondActs,
using real PARSE input rather than writing the logical-sentence flags.
The Master loader also needs a matching graphics file; use the minimal
no-picture font bundle for this text-only fixture.

## Run it

1. Copy `generated-artifacts/AUTOACT.DDB` to your disc as **AUTOADB**.
2. Copy `generated-artifacts/master128-test.BDG` to your disc as **AUTOAGR**.
3. Use the latest English interpreter on the disc as **DAADRUN**.
4. Start the usual asset loader and enter **AUTOA**. It opens `AUTOADB` and
   `AUTOAGR` automatically.
5. Type each command displayed after **Type:**, then press **Return**.
6. After both cases on a page, read the results and press **Space**.
   The fifth Space press returns to BASIC.

Unlike the DROPALL test, this one asks you to type commands as well as
press Space. Type them exactly as shown. If you mistype a command, the
state checks can fail; reload the database and repeat the test.

## Commands and expected responses

| Page | First command / response | Second command / response |
| --- | --- | --- |
| 1 | `GET RED ORB RED` / SM36 | `DROP ORB RED` / SM39 |
| 2 | `GET REMOTE` / SM26 | `DROP REMOTE` / SM28 |
| 3 | `GET IDEA` / SM08 | `DROP IDEA` / SM08 |
| 4 | `GET` / SM26 | `DROP` / SM28 |
| 5 | `GET ABSENT` / SM26 | `DROP ABSENT` / SM28 |

The first page tests adjective matching and source priority. A blue orb
precedes the red orb in the room's object order, while other red orbs are
already carried and worn. GET must choose the red orb here; DROP must
prefer the carried red orb over the worn one.

The remaining pages distinguish an object in another room, a known noun
with no matching object, no noun despite an unnamed object being present,
and an object marked not-created.

## Reading the results

The actual response line starts with **SMxx:**. Compare it with the
**Expect response:** line above the prompt.

Each case also checks actual object positions, carried count, the
referred-object snapshot, ISDONE, and whether execution correctly continued
or stopped after the action. These checks should print:

- **PASS state/ref/control** after each command.
- **PAGE STATE CHECKS PASSED** on every page.
- **OVERALL STATE PASS** on the final page.

The database's state checks cannot inspect text already printed on the
screen, so the final state PASS does **not** replace comparing the SM lines.
Automated CPU tests separately check that the actual response sequence is
36, 39, 26, 28, 08, 08, 26, 28, 26, 28.

Each case resets the objects independently. Earlier failures remain in the
overall result even if later cases pass. Record any FAIL screen before
advancing.

## Rebuild and verification

```sh
python3 tools/master128_auto_test.py
python3 -m unittest tests.test_master128_auto_database -v
```

The generated file is a complete, uncompressed V3 DDB. It runs in either
native language build; the shared ASCII vocabulary deliberately accepts
the same commands in both. Automated tests validate its tables, execute
all five pages, check the final visible screen, and disable AUTOG/AUTOD
in copies to prove that the checks detect missing actions.
This is not physical-Master confirmation or a test of GET's remaining
weight-handling limitations.
