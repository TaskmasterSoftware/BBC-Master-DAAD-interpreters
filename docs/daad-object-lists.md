# LISTOBJ / LISTAT formatting

## Contract and original evidence

The supplied **DAAD Manual 1991**, PDF page 37, says LISTOBJ prints SM1 and
objects at the current location, or nothing if empty. LISTAT prints objects
at its selected location without a heading, or SM53 if empty. Page 61
defines Flag 53 bit 7 as LISTED and bit 6 as continuous sentence formatting.
The supplied numbered system-message guide identifies SM46/47/48 as the
separator, final conjunction and ending respectively.

Tests execute **both supplied original Spectrum V2 images**, pinned by the
SHA-256 hashes in `tests/spectrum_original.py::TEXT_RENDERERS`. The original
listing, object-text selection, process dispatch and word-buffer instructions
all execute. Only screen drawing, paging/key waits, clear and the unavailable
Spectrum ROM row-address service are replaced. `original_listing` observes
text entry without replacing it, then records drawn glyphs and normalizes the
original lazy right-edge cursor to the MOS eager-wrap convention.

The independently mapped listing entry is `$6a1c` in English and `$6a20` in
Spanish. Each opcode table names LISTOBJ at `$6529` and LISTAT at `$654d`;
those call the language's own listing entry. The object-list continuous path
checks bit 6 at `$6a63/$6a6b`, selects SM46 (`$2e`), SM47 (`$2f`) and SM48
(`$30`), and calls the object's short-description routine at `$6cce/$6cfd`.
The latter skips leading ordinary spaces, lowercases the first character
(bit 5), retains its article and stops at the first literal period or text
terminator. These are listing rules, **not** substitution-style A/An/The
removal.

Explicit original landmarks, using custom messages instead of relying on
default English/Spanish wording:

| Objects | SM1=`H>`, SM46=`<46>`, SM47=`<47>`, SM48=`<48>` |
| ---: | --- |
| 0 | no output |
| 1 | `H>an orb<48>` |
| 2 | `H>an orb<47>a gem<48>` |
| 4 | `H>an orb<46>a gem<46>the box<47>some coins<48>` |

LISTAT omits `H>`. No automatic space, punctuation or newline is added in a
nonempty continuous list: messages supply them all. In vertical mode, SM1
and each complete description are followed by a newline; descriptions keep
their original capitalization, articles, periods and suffixes.

## Native behavior

`list_objects` first counts matching positions, then prints in ascending
object-number order. A remaining-count check selects the final conjunction
without mistaking intervening nonmatching objects for list members.

- Both modes clear LISTED on entry and set it only for a nonempty list;
  other Flag 53 bits are retained.
- Flag 51 is restored and Flags 54–59 are not recomputed. Objects do not move.
- LISTAT resolves first-argument indirection and HERE through the existing
  operand path. Special positions such as carried/worn remain valid targets.
- Empty LISTOBJ remains silent. With V3 databases, the separate V3 builds
  print empty LISTAT's **SM53 verbatim**, matching both Spectrum V3 originals.
  V1/V2 databases and the frozen V2+ builds retain the existing native
  SM53-plus-newline policy; this is not a new claim of V1/V2 equivalence.
  The [V3 close-out comparison](daad-v3-behaviour-comparison.md) covers both
  list modes, initial LISTED states, direct/HERE/indirect operands, special
  positions, output and referred-object preservation.
- Native continuous descriptions apply the short-description rules to
  **expanded token characters**. The historical encoded-token-index bit
  modification at the beginning of an original compressed description is
  not emulated. Native tests separately cover a token at description start
  and a period inside a token; these are not presented as original CondAct
  equivalence.
- Descriptions, headings, separators and endings all enter the shared
  whole-word output path. A token/message/description boundary does not flush
  a partial word, and glyph 127 stays inside its word. SM48 punctuation can
  therefore wrap with the last object word rather than becoming detached.
- Temporary list filtering is cleared before subsequent descriptions,
  substitutions or lists. Articles remain intact in listings and existing
  A/An/The removal for action-message substitutions is unchanged.

The pending-article matcher was compacted without changing its policy to keep
both builds within the unchanged **16 KiB code/table** and **&0E00..&61FF**
resident limits. No parser, carrying-limit or memory-map budget was changed.

## Verification scope

`tests/test_master128_list_objects.py` covers:

- Both profiles, native DDB V1/V2/V3, both modes, both actions and 0/1/2/4
  eligible objects, compared with each language's original V2 instructions.
- Custom separators/conjunction/endings (including empty strings), explicit
  newlines, LISTED transitions, Flag 51 and reference metadata restoration.
- Leading spaces, retained articles, capitalization, missing periods,
  suffix truncation and empty descriptions.
- HERE, indirect operands, special positions and interspersed nonmembers.
- Token expansion across a bank boundary, forced spaces, 10/40-column
  wrapping, a selected nonzero-origin window, Spanish accent glyphs and
  glyph/cursor comparisons.
- Repeated mode changes and a subsequent GET substitution, including
  incomplete/false article prefixes and forced-space article boundaries.
- Native token-start/token-period handling and bounded 0/255-object tables.

The V1/V3 cases in the older native list suite are regressions against the
observed V2 contract, not original-V1/V3 evidence. The separate
`test_master128_v3_compatibility.py` suite now adds direct comparisons against
both Spectrum V3 originals, as described above; it makes no V1 claim. These CPU tests
do not certify physical Master MOS behavior, actual paging interaction or a
full game's layout.
