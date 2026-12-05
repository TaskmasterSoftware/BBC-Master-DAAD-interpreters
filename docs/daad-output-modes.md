# Arithmetic, MODE and shared message output

## ADD and SUB

`ADD source destination` writes `min(destination + source, 255)`.
`SUB source destination` writes `max(destination - source, 0)`.
Only the first operand is indirectable through the standard decoder. The
source is sampled before any write, including identical operands. Arithmetic
does not make any flag read-only. Flag 38 (HERE) accepts only a valid room
number for ADD/SUB/PLUS/MINUS and LET; an out-of-range result or assignment
raises Game Error 1 before the write. SET is a special case: the original V2
binaries allow it to write 255 to HERE. CLEAR writes zero.

The supplied English and Spanish Spectrum V2 binaries confirm operand
direction, indirection and saturation at both byte bounds. The Master runtime
follows those observed binary semantics. SET, CLEAR, PLUS, MINUS and LET also
synchronize cached sentence words, support first-operand indirection, set
ISDONE and match the original V2 behavior in both language profiles.

PRINT can read every flag index, including the system flags. Tests that assign
values before printing must still preserve Flag 38's HERE room constraint:
Flag 37 accepts 173 and prints it unchanged, while Flag 38 must contain a valid
room value. Both supplied V2 language binaries confirm these cases.

## MODE and pagination

MODE changes DAAD window flags, never BBC `VDU 22`:

| Value | Glyph selection | More prompt |
| ---: | --- | --- |
| 0 | normal | enabled |
| 1 | upper half of the game's font | enabled |
| 2 | normal | suppressed |
| 3 | upper half | suppressed |

The selected window retains its charset and paging mode across WINDOW.
Embedded controls 14/15 set/reset the same live charset state; MODE sets it
again explicitly. Upper glyph selection ORs 128 into each printable glyph,
including alternate space. Typed command echo continues to use raw font IDs,
not the output-only charset setting. MODE itself does not flush an unfinished
word, matching the original renderer across a MODE boundary.

Each window counts actual newlines/wraps, not message count or cursor row
differences. As in the original V2 paging routine, a page spans `height - 1`
lines, reserving the last row for SM32. A one-row native window uses one line.
Geometry/home and CLS/embedded clear reset the selected counter. Starting
player input resets the window counters. ANYKEY leaves the count intact; its
system message still passes through normal output and paging. Suppression still
renews the counter at page boundaries.

An unsuppressed page:

1. Saves the pending word and token/object/decimal renderer context.
2. Prints the database's **system message 32**, including token expansion,
   in the normal charset.
3. Waits for a MOS key or enabled TIME expiry, erases the prompt and resumes
   the interrupted output.

The prompt is clipped to `window width - 1` cells on its row, so an unusually
long custom SM32 cannot scroll away the text or recursively page. Embedded
prompt line breaks do not advance the display. On a one-column window this
means a key wait without a visible prompt. These are explicit BBC safety
adaptations, not assertions about the Spectrum's handling of oversized prompts.
No fixed English/Spanish prompt is substituted for a missing SM32: a genuinely
missing entry reports BAD DDB DATA.

TIME option bit 1 enables expiry at More when Flag 48 is nonzero. Each page
starts a fresh inactivity timer; neither a key nor expiry changes PARSE's
timeout-result bits. See [V2 timing evidence](daad-display-picture-time.md).
MOS destructive-delete rendering and actual key behavior still need physical
Master confirmation.

## MESSAGE, MES and SYSMESS

- MESSAGE prints a user message and adds one logical newline.
- MES prints a user message without an automatic newline.
- SYSMESS prints a system message without an automatic newline.

Explicit newlines inside any message remain effective. Whole-word buffering
crosses token/message/substitution/decimal boundaries. The MOS's eager wrap
is normalized against DAAD's lazy edge advance, as described in
[word wrapping](daad-text-wrapping.md).

Generic `_` inserts the short description of Flag 51's object. English skips
the description's first word; Spanish preserves its text and converts initial
Un/Una/Unos/Unas to el/la/los/las. Spanish `@` instead capitalizes that article
(El/La/Los/Las). `@` is literal in English. Leading ordinary spaces and the
first literal period delimit the original short-description formatting.
Descriptions without a first word separator therefore insert no English
body. A nonexistent referenced object inserts nothing, without changing its
reference. Placeholders inside the inserted description are literal, not
recursive.

The outer text/token decoder and Flags 51/54–59 are preserved. Native formatting
uses **expanded glyphs**, including a placeholder or period inside a token,
rather than reproducing encoded-token corruption in the historical
short-description routine. See [object-list evidence](daad-object-lists.md).
Existing automatic object-action message wrappers retain their established
A/An/The/punctuation behavior; this does not certify every implicit action's
newline policy. In particular OK and the remaining partial object actions
have not been promoted merely because generic SYSMESS is complete.

## Evidence and regression coverage

`tests/spectrum_original.py` pins both supplied V2 images independently.
Its process/text comparison initializes the cached `_` null character that
normal startup sets; omitting this incorrectly makes underscores look
literal. The optional paging path executes the real original paging/SM32/
erasure code, replacing only the keyboard and low-level drawing/ROM services.
The new native tests cover both profiles and all three supported DDB headers.
V1/V3 native tests are **not** original V1/V3 equivalence evidence.

- `test_master128_arithmetic.py`: source/destination order, direct/indirect,
  same-flag operations, both boundaries and all 256 writable destinations.
- `test_master128_output_modes.py`: all modes, embedded controls, per-window
  state/counters, real and suppressed paging, long words, explicit breaks,
  prompt tokenization/clipping, interrupted object insertion and package flow.
- `test_master128_message_substitution.py`: all three CondActs, both languages,
  newlines/concatenation, Spanish articles/capitalization, invalid references,
  token-contained placeholders and native token-start descriptions.

Code compaction shares indexed banked-pointer lookup, text-context copies,
arithmetic storage and BDG metadata reads. No code/table or resident budget
was enlarged, and the protected loader/font/growth areas remain unchanged.
The exhaustive real-art filled-graphics suite remains opt-in.

## Reproduce the hardware packages

From the project root:

```
python -m tools.master128_output_test
```

This builds both budget-checked profiles and writes separate flat archives
under `generated-artifacts/output-test/`. Each contains extensionless
`DAADRUN` at the ZIP root, `OUTDB`, `OUTGR`, DFS `.inf` metadata and a checklist.
Choose **OUT** in the paired asset loader. The included `LOADER.bas` is an
ASCII listing; use the already working loader or import/tokenize it normally.

The package verifies arithmetic numbers, message concatenation/substitutions,
font switching, real More prompts, suppressed/window-specific output and a
short BEEP. These are reproducible hardware tests, **not a claim they have
already passed on a physical Master**.
