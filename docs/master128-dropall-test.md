# Direct DROPALL hardware test

The generated `DROPALL.DDB` calls the **DROPALL CondAct (opcode 30)** directly.
It does not implement the command through DOALL or individual DROP actions.
The Master loader needs a matching graphics file; use the minimal no-picture
font bundle for this test.

## Run it on the Master

1. Use the latest `generated-artifacts/master128_interpreter_english.bin`
   on your test disc as **DAADRUN**.
2. Copy `generated-artifacts/DROPALL.DDB` onto the disc as **DROPDB**.
3. Copy `generated-artifacts/master128-test.BDG` onto the disc as **DROPGR**.
   This small no-picture bundle supplies the required font.
4. Run the usual asset loader and enter **DROP**.
   It opens `DROPDB` and `DROPGR` automatically.
5. Read each page, then press **Space** to advance. The third press returns
   to BASIC.

## What you should see

| Page | Expected result |
| --- | --- |
| BEFORE | Sack and torch carried; coat worn; carried count 2 |
| AFTER DROPALL | Sack, torch and coat in room 1; carried count 0 |
| EMPTY INVENTORY RETEST | A second DROPALL leaves everything unchanged |

On every page:

- The coin stays inside the sack.
- The stone stays in room 1.
- The ticket stays in room 2.
- The absent object remains uncreated.
- The page ends with **ALL CHECKS PASSED**.

The final page must also show **OVERALL PASS**. PASS and FAIL are calculated
from actual object positions and Flag 1, rather than printed unconditionally.
Any failure is retained in the overall result even if a later page passes.
If you see a FAIL line, record that screen before advancing.

An older interpreter without DROPALL may stop with **UNSUPPORTED CONDACT 1E**
after the first page. Replace DAADRUN with the current build in that case.

## Rebuild and verification

```sh
python3 tools/master128_dropall_test.py
python3 -m unittest tests.test_master128_dropall_database -v
```

The dependency-free generator creates a complete uncompressed Spectrum-format
V3 DDB. Tests validate the file's tables, run all three pages in both native
language builds, and deliberately disable DROPALL to verify that the fixture
reports failures. CPU-test success is not a substitute for checking the file
on the physical Master.
