# Game fonts: physical Master verification

## Overall result

**OPERATOR-REPORTED PASS**, confirmed on 2026-12-03. Both language font
fixtures passed, followed by the separate T1 picture/scroll diagnostic.
The latter substitutes for an existing picture game: the operator had none
available, and the supplied Maroland database contains no picture commands.
This does not certify a complete picture game's integration.

## Operator-reported results

On 2026-12-03 the operator reported:

> Spanish and English interpreters using the supplied Fontdb and Fontgr,
> all font tests passed. Works exactly as expected.

This was in response to the physical Master font checklist covering:

- Ordinary 8×8 game-font text in 40 columns.
- DAAD glyphs 16–31 and the alternate character set.
- Command entry using `GZ`, DELETE, `O`, Return to enter `GO`.
- Game-font command echo and the native flashing cursor.
- Restoration of the standard BBC font on returning to BASIC.

**Font fixture result: OPERATOR-REPORTED PASS for English and Spanish.**
These are operator observations, not hardware measurements performed by
the development environment.

## Picture and scrolling check

The supplied FONTDB/FONTGR fixture alone does not establish picture and
scrolling behavior. The additional verification used the unchanged T1
graphics and an explicit diagnostic database, as described below.

The operator clarified that they have no existing BBC picture game to test
and requested Maroland 1 paired with T1 graphics as `maro1db`/`maro1gr`.
The [combined test package instructions](master128-maro1-t1-test.md) describe
that substitute, including its shared-font size accommodation. Hardware
results for the combined pair confirmed that its font works perfectly and
text renders at a decent speed. The operator supplied a title-screen photo.
No pictures appeared. Inspection of the database's process-entry CondActs
found no PICTURE or DISPLAY commands, consistent with the operator's
explanation that this version of Maroland had no pictures.

**This is not a graphics failure or a picture/scrolling pass.** The
[explicit T1 picture/scroll diagnostic](master128-t1-font-scroll-test.md)
provides a separate DB/GR pair to exercise the missing test path without
changing Maroland.

The operator then ran the T1 diagnostic and reported:

> Works perfectly

Two supplied photographs show the two T1 scenes above lower-window text
lines 12–24, followed by `SCROLL DONE - picture still intact?` and the
next-picture/exit prompt. Both upper pictures remain intact after scrolling;
the lower text uses the game font. The screenshots also show the More prompt.
This directly supports picture display and lower-window scrolling on the
operator's setup.

**T1 diagnostic result: OPERATOR-REPORTED PASS**, with photographic support
for both pictures and scrolling. The response confirms the requested run,
including return/font restoration; the photographs themselves do not show
BASIC. Font restoration was also included in the earlier both-language
font-test confirmation.

Development checks passed for the diagnostic: the exact previously supplied
Spanish runtime executed picture 21 and the 24 scrolling lines with simulated
MOS services. The final upper-picture pixels matched the BDG reference,
the lower window contained the completion marker, and font restoration was
observed. Package checks confirmed byte-identical runtime and T1 graphics
relative to the combined Maroland package. These are independent development
checks, not the source of the physical-machine pass.

## Package identity and limits

The original package is `generated-artifacts/BBC-game-font-test.zip`.
The existing corrected package is
`generated-artifacts/BBC-game-font-test-fixed-loader.zip`; it puts the
English DAADRUN at the archive root and corrects BASIC IV loader error
handling. Both archives contain byte-identical English and Spanish
runtimes, FONTDB, and FONTGR. Archive integrity of the corrected package
was checked successfully.

The operator did not identify which archive was used, the precise
Master/MOS/BASIC versions, or provide a font-fixture screen transcript.
The later Maroland title-screen photograph confirms visible text only.
Do not infer these details or extend this confirmation to later runtime
changes. CPU tests in `tests/test_master128_text_font.py` remain separate
from this physical-machine evidence.
