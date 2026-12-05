# Direct RAMSAVE / RAMLOAD hardware test

`RAMTEST.DDB` is a separate, self-checking Spectrum-format V3 database.
It executes **RAMSAVE (opcode 62)** and **RAMLOAD (opcode 63)**, rather
than simulating a restore with PLACE or LET. The Master loader needs a
matching graphics file; use the minimal no-picture font bundle for this test.
It does not change interpreter behavior or the no-save/version policy.

## Build and run on the Master

```sh
python3 tools/master128_ram_test.py
python3 -m tools.daad_ddb generated-artifacts/RAMTEST.DDB \
  --objects --location 1 --system-message 16
python3 -m unittest tests.test_master128_ram_database -v
```

1. Put the latest `generated-artifacts/master128_interpreter_english.bin`
   on your test disc as **DAADRUN**. The Spanish native build can also run
   this fixture; the test's own messages are English.
2. Copy `generated-artifacts/RAMTEST.DDB` to the disc as **RAMTDB**.
3. Copy `generated-artifacts/master128-test.BDG` to the disc as **RAMTGR**.
   This small no-picture bundle supplies the required font.
4. Run the usual asset loader and enter **RAMT**. It opens `RAMTDB` and
   `RAMTGR` automatically.
5. Read each page before pressing **Space**. There are nine pages and nine
   key presses; the last returns to BASIC. There is no typed game command.

A ready-built copy is retained at `tests/fixtures/RAMTEST.DDB`, so the
hardware-test file is available after merging as well. The automated tests
require that copy to match the generator byte for byte. If changing the
fixture, regenerate it with:

```sh
python3 tools/master128_ram_test.py --output tests/fixtures/RAMTEST.DDB
```

## Expected states

| Object / flag | State A | State B |
| --- | --- | --- |
| Sack | Carried (254) | Room 1 |
| Torch | Carried (254) | Worn (253) |
| Coat | Worn (253) | Carried (254) |
| Coin | Inside sack (0) | Room 2 |
| Stone | Room 1 | Not created (252) |
| Ticket | Room 2 | Inside sack (0) |
| Absent object | Not created (252) | Room 1 |
| Flag 1: carried count | 2 | 1 |
| Flag 90 | 10 | 20 |
| Flag 254 | 14 | 24 |
| Flag 255 | 15 | 25 |

PLACE/LET establish the two different starting states. Only RAMLOAD is
allowed to produce the restored state before its checks run.

| Page | What it verifies |
| --- | --- |
| 1 SAVE A | State A is saved with RAMSAVE. |
| 2 CHANGED B | Live objects and flags differ from the saved A state. |
| 3 RAMLOAD 255 | All objects, Flag 1 and the sampled flags return to A, including Flag 255. |
| 4 CHANGED B | Live state is B again before the partial restore. |
| 5 RAMLOAD 254 | All objects and Flag 1 return to A; Flag 254 is restored to 14, but Flag 255 stays 25. |
| 6 OVERWRITE | RAMSAVE replaces the original snapshot with B. |
| 7 CHANGED A | Live state differs from the replacement snapshot. |
| 8 REPLACED BY B | RAMLOAD 255 restores B, not the original A snapshot. |
| 9 LOAD AGAIN | After another mutation to A, RAMLOAD 255 restores B a second time. |

Every page has eleven checks derived from live object positions (SETCO /
Flag 54) and flags (EQ/NOTEQ). Every page must end with **ALL CHECKS PASSED**.
The last must also say **OVERALL PASS**. A FAIL line names the expected value
that was not observed; record the page before advancing.

The test retains an overall failure even if later pages pass. Since RAMLOAD
also restores the test's own flag counters, a small PROCESS wrapper retains
the previous failure in its return path, then reinstates the failure latch.
RAMSAVE wrappers store a zero latch without forgetting earlier failures.
The page counter is separately reset before every page's checks.

## Verification limits

Automated tests decode the DDB with `tools/daad_ddb.py`, exercise all nine
pages in both native language builds under a 6502 CPU emulator, inspect
flags/objects at every key pause, and check that the pages fit the 40-column,
32-row screen. Deliberate failures disable saving/loading, omit overwrite
or the repeated load, change the inclusive flag limit, and inject an early
failure that must survive later saves and loads.

These are **automated CPU results, not physical-hardware confirmation**.
The physical Master run remains to be performed. Record the native build,
language, all nine page results, and the final overall result when doing so.
This fixture does not test loading before any save, original-interpreter
version differences, or snapshot survival through a restart.
