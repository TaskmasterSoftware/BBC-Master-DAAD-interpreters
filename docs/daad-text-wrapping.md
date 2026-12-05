# Native text word wrapping

Ordinary DDB text retains the selected game's BDG font, native 8×8 cells and
40×32 MOS text grid. Wrapping uses the active window's clipped width and
window-relative MOS cursor, not picture coordinates or a six-pixel font.
The no-BDG fallback uses the same word decisions.

## Rules

- Ordinary spaces (glyph 32, or 160 in the alternate character set) flush
  the pending word. Glyph **127 is not a delimiter**: it retains its font
  rows and stays within its word. Alternate 127 remains glyph 255.
- A word that does not fit the remaining columns starts on the next row,
  unless the cursor is already at the left edge. Overlong words stream
  safely in fixed **40-glyph chunks**, even in narrower windows. MOS handles
  unavoidable cell wrapping and bounded scrolling.
- Words that exactly fill the remaining columns before relocation suppress
  following ordinary spaces. This check uses the original lazy cursor, not
  simply the post-output MOS column: a full-width word moved from a partial
  row, or following another full-width chunk, does not qualify. Repeated spaces
  otherwise retain their cells, including when a space itself fills a line.
  An explicit newline after a right-edge fill does not create a second,
  empty row merely because MOS wrapped eagerly.
- Tokens, MES/DESC boundaries, object-description insertion and decimal
  PRINT/DPRINT digits do not themselves divide words. A final word stays
  pending until a separator, explicit flush or interpreter return.
- MESSAGE's added newline uses the same path as an embedded newline;
  MES and DESC still add none. CR and the existing native LF control remain
  line breaks. Character-set switches affect subsequent buffered glyph IDs
  without splitting a word. Clear/key-wait controls drain pending output
  before clearing or waiting.
- Actions that change windows, cursor, pens or display, or request input,
  drain pending output before affecting MOS. Host diagnostics/prompts and
  both normal and error returns also drain it before font restoration.

The buffer is separate from the input line, queued quoted speech, compressed
token cursors, banked DDB cache and object-substitution context. It adds 42
bytes of parser state; no memory-map allocation or budget was increased.
The action-vector high bit tags pre-action flushes, relying on the existing
resident-code bound below `&6200`. Both language builds remain subject to
the unchanged 16 KiB code/table and `&0E00..&61FF` resident limits.

## Original evidence and tests

`tests/spectrum_original.py::original_text_glyphs` selects and SHA-256 checks
each supplied Spectrum V2 image independently. It defaults to English;
`profile="spanish"` executes the Spanish image, not the English renderer
with Spanish input. `run_original`'s process/parser harness remains English
only. The original token expander and word-buffer instructions execute;
only low-level screen drawing, paging, clear and key-wait services are
replaced. The comparisons restrict the original window to the same column
count as the Master. Its cursor advances lazily at the right edge, so final
cursor comparisons normalize to MOS's eager wrapping.

### Pinned renderer maps

Both files are loaded at `$6000`, without a file header:

| Image | Bytes | SHA-256 |
| --- | ---: | --- |
| `attached_assets/ds48ie_1796074674328.p3f` | 8064 | `077e2daf883498596721d48a7da11ce708dd7ce4eb4a34b96157840b4d9869a2` |
| `attached_assets/ds48is_1796074674328.p3f` | 8142 | `848c611baca1fe8459eace68a29ab0302e4119cba3dc75358c2574c5ae5f8ecd` |

| Service or state | English | Spanish |
| --- | --- | --- |
| Buffered text entry | `$742a` | `$74ef` |
| Token table load (`LD HL,($8408)`) | `$743b` | `$7500` |
| Word flush | `$7572` | `$7637` |
| Unbuffered screen character, replaced | `$75c0` | `$7685` |
| Paging accounting/wait, replaced | `$74ef` | `$75b4` |
| Clear window, replaced | `$73a8` | `$746d` |
| Key wait, replaced | `$7301` | `$73c6` |
| IX / flags | `$7e55` | `$7f1c` |
| Live 16-byte window | `$7e3c` | `$7f03` |
| Default 16-byte window | `$7d9b` | `$7e62` |
| 40-glyph word buffer | `$7d60` | `$7e25` |
| Word length | `$7d5f` | `$7e24` |
| Next word-buffer pointer | `$7d88` | `$7e4d` |

These Spanish addresses were mapped from its own Z80 instructions: the jump
table at `$601c/$601f` names text/flush, the text entry loads IX with `$7f1c`,
the token path loads `($8408)` at `$7500`, and flush reads `$7e24`, walks
`$7e25`, and resets the pointer at `$7e4d`. Its text/control/flush paths call
the screen services listed above. Startup at `$60f8/$60fd` copies window
defaults from `$7e62` to `$7e72`; live cursor references at `$7f10/$7f11`
locate the active record. In particular, code/buffers have moved by `$c5`
but window records/flags by `$c7`: a single English-to-Spanish offset would
silently disable buffering. Explicit Spanish glyph-position landmarks
guard against this, separately from comparisons with the native runtime.

`tests/test_master128_text_font.py` compares actual glyph IDs and positions
for word relocation, exact fits, repeated spaces, forced spaces, alternate
characters, controls, token edges and 39/40/41/81-glyph words. The same
expectations run on both native language profiles and DDB versions 1–3.
Further cases cover concatenated MES/DESC/PRINT, MESSAGE newline differences,
tokenized object insertion and period handling, nonzero-origin windows,
pen/cursor changes, a bank-split token, fallback output and a 1,000-glyph word.
Existing window expectations now move all of `MARK.` rather than splitting
its period from its word.

### Independently confirmed Spanish behavior

The Spanish native profile now takes the expectations for the shared
word/control and token matrices from the **original Spanish V2** image.
Those comparisons independently confirm:

- Relocation of whole words, including a forced-space glyph **127**, rather
  than splitting at its visually blank cell; alternate 127 remains **255**.
- Accent font-slot IDs **16–31** and alternate IDs **144–159** survive
  buffering; charset switches inside words do not split them. This confirms
  IDs/positions, not original font bitmaps or Unicode character assignments.
- Ordinary and alternate spaces delimit words; repeated spaces remain cells
  except for the original exact-fit suppression.
- An exact-fit word followed by CR does not introduce a second blank row;
  two CRs still produce two line advances. Relocated full-width words and
  subsequent full 40-glyph chunks retain the original distinct space rule.
- Token/literal and adjacent input-chunk boundaries do not break words,
  including forced-space, accent and charset-control tokens. An explicit
  flush does. Long words retain the original **40-glyph** chunk bound, even
  in narrow windows (including one column); 39/40/41/81-glyph cases are covered.
- Clear and key-wait controls drain words through the original control path;
  their actual screen/keyboard services are replaced.

The concatenated MES/DESC/decimal-output and object-substitution tests also
use Spanish-renderer expectations for the already-expanded character stream.
They do **not** execute the original Spanish CondActs or object substitution.
The MESSAGE opcode's appended-newline integration test remains compared with
the English original only; the Spanish raw CR path is independently tested.

Native DDB **V1/V3** cases are regression coverage against each language's V2
renderer, not evidence from original V1/V3 binaries. None of these tests certify
physical Master MOS timing, actual paging interaction, original raster drawing,
or a full game's screen layout. No native runtime, buffer allocation or fixed
memory limit was changed. Continuous object-list formatting now uses this same
path; its native/original comparisons and remaining evidence limits are in
[object-list evidence](daad-object-lists.md). Broader substitution and timeout
gaps remain listed separately in the CondAct status document.
