# PRINT hardware test

`PRNTEST.DDB` is a two-page test for the native Master interpreter.
No typed commands are needed. The Master loader also needs a matching
graphics file; use the minimal no-picture font bundle for this text-only test.

## Run it

1. Copy `generated-artifacts/PRNTEST.DDB` onto your disc as **PRNTEDB**.
2. Copy `generated-artifacts/master128-test.BDG` onto your disc as **PRNTEGR**.
3. Use the latest English interpreter on the disc as **DAADRUN**.
4. Run the usual asset loader and enter **PRNTE**. It opens both files.
5. Compare the displayed numbers, then press **Space** for page two.
6. Read page two and press **Space** again to return to BASIC.

## Expected results

The numbers inside each pair of brackets must match exactly. For example:

```text
Want [0] Got [0]
Want [255] Got [255]
```

There must be no extra spaces or zeroes inside the brackets, and `Got [...]`
must stay on the same line as its expected value.

Page one covers 0, 1, 9, 10, 99, 100, 127, 128, 254 and 255.
Page two covers Flags 0, 254 and 255, indirect PRINT, a self-referencing
pointer, and single-byte PRINT beside two-byte DPRINT:

```text
DPRINT [65535] Got [65535]
PRINT byte [255] Got [255]
```

It also combines MES, PRINT and MESSAGE to display:

```text
Want: You have 42 coins.
Got : You have 42 coins.
```

Every page should finish with **PAGE STATE CHECKS PASSED**; the final page
must also show **OVERALL STATE PASS**. The state checks verify that PRINT
sets ISDONE and does not change the source, neighbouring or pointer flags.
Failures are retained even if the following page passes.

**A state PASS cannot check the characters already printed.** Compare the
numbers and spacing yourself; record any wrong output or FAIL message
before advancing.

## Rebuild and automated checks

```sh
python3 tools/master128_print_test.py
python3 -m unittest tests.test_master128_print_database -v
```

The generator creates a complete, uncompressed V3 DDB containing actual
PRINT instructions and one DPRINT comparison. Tests validate its tables,
compare every output line in both native language builds, check that the
final page remains readable, and substitute faulty actions to verify the
status and flag-mutation failure checks. These are CPU tests, not physical
Master confirmation.
