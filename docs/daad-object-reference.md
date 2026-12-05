# WHATO, PUTO and shared object snapshots

## Evidence and scope

The 1991 manual's WHATO/SETCO/PUTO descriptions were compared with the
SHA-guarded original **English Spectrum V2** binary executed by
`tests/spectrum_original.py`. The same DDB runs on the original Z80 and native
6502 CPUs; the harness substitutes screen/keyboard services, not object logic.
`tests/test_master128_object_reference.py` retains these comparisons.
The native English and Spanish binaries run V1–V3 fixtures. This is not
independent evidence for original V1/V3, original Spanish, or physical hardware.

No additional hardware database is supplied. Existing selecting actions,
copy actions, DOALL, WEIGH and WEIGHT remain regression-tested.

## WHATO (100)

Search Noun 1 (Flag 34) and Adjective 1 (Flag 35) in this order:

1. Carried (254).
2. Worn (253).
3. HERE (Flag 38).
4. Anywhere in the definition table, including not-created (252), other rooms
   and contained objects.

The first/lowest index in each pass wins. Query adjective 255 matches any
object adjective; a specific adjective does **not** match an object's 255
adjective. Query noun 255 never matches unnamed objects. Unknown input that
leaves no noun and recognized words without a matching object select null:
Flag 51 becomes 255, Flags 54–59 become zero. These are silent selections,
not automatic-action failures. Unknown-word PARSE continuation policy remains
a separate parser issue; tests reach WHATO through either PARSE continuation.

The original confirms successful and unsuccessful selection both set ISDONE
and continue the current list/caller. Objects, carried count, sentence fields,
queued clauses and DOALL's owner/location/private cursor are not modified.
Lookup reads the public noun flag, including explicit game writes. SET, CLEAR,
PLUS, MINUS and LET also keep the cached verb/noun values used for later entry
matching synchronized with their public flag writes.

## Shared selection and SETCO (56)

| Flag | Snapshot |
| --- | --- |
| 51 | Selected object number |
| 54 | Live position at selection time |
| 55 | Recursive weight, maximum 255 |
| 56 | Container mask, 0 or 128 |
| 57 | Wearable mask, 0 or 128 |
| 58/59 | Low/high user-attribute bytes |

Object metadata stays in the banked DDB. V1 has no user-attribute pointer;
Flags 58/59 are zero. Missing optional tables supply zero metadata. Null
SETCO 255 clears all six metadata flags. Other out-of-range indices abort
with BAD DDB DATA without executing a following action.

**Weight semantics were confirmed before reusing WEIGH.** A weight-1 container
holding a weight-7 object snapshots 8. Nested siblings add recursively; any
zero-weight container suppresses its contents. Totals saturate at 255.
Nine container nodes contribute; a non-container leaf may contribute at
level ten, but a container there contributes zero. A self-contained weight-1
container consequently snapshots 9, not 1 and not an unbounded recursion.
The shared banked helper uses bounded hardware-stack recursion and existing
scratch, not a resident metadata copy.

GET/DROP/WEAR/REMOVE/PUTIN/TAKEOUT, CREATE/DESTROY/PLACE, automatic actions,
COPYOO/COPYFO and V2 DOALL inherit this corrected weight. Their selection
timing is unchanged: usually pre-action, but SWAP selects its second object
after the exchange. GET/TAKEOUT carrying-capacity checks remain separate and
are **not** completed by this change.

## PUTO (102): deliberately not PLACE

The original confirms:

- Its sole operand supports first-operand indirection. Position 255 resolves
  to current HERE. All other byte positions are accepted, including undefined
  room numbers, container IDs, not-created, worn and carried.
- It uses Flag 51 without selecting again. Flag 54 and **all** other snapshot
  bytes stay as they were, including manual overrides and repeated moves.
- Flag 1 is decremented if the **live** old position is carried and incremented
  if the new position is carried. The stored snapshot is not used for counts.
  Arithmetic is byte arithmetic, not capacity enforcement.
- There are no GET/WEAR limits or automatic-action messages. ISDONE is set and
  normal/nested continuation, queued clauses and DOALL ownership are retained.

### Null and invalid references

Original V2 has a sentinel byte following its object list. With Flag 51=255,
PUTO still writes the corresponding slot and updates the carried count:
null → carried increments once; carried → carried is net zero; carried → worn
decrements once. The six metadata bytes stay zero after SETCO 255.

Native code preserves these observed transitions using an isolated
`null_object_position`, initialized to 255 on startup. It reuses the former
SWAP temporary, so workspace does not grow. Real-object scans remain bounded
by the header count, including zero/255-object databases; native null movement
does not reproduce sentinel corruption's possible effects on unrelated
original list scans.

Other invalid non-null references are a deliberate native safety boundary:
BAD DDB DATA is reported before movement/count changes. The original V2
performs an unchecked write outside its actual object list (a one-object DDB
with Flag 51=4 and PUTO 254 continues and increments Flag 1). We record that
evidence rather than treating unrelated memory corruption as a compatibility
requirement. Undefined **destinations** are accepted; invalid **object indices**
are not the same case.

## Memory and regression coverage

The Spanish image initially had only 30 bytes below the protected 16 KiB
code/table limit. Small reductions retain all implemented behavior:
SWAP simply exchanges positions (its carried-count change is necessarily net
zero); selection clears six metadata bytes in a loop; dispatch and redundant
search branches are compacted. No copy/RESET handler is replaced and no
reserve is relaxed.

| Build | Code/tables | Workspace | Resident total |
| --- | ---: | ---: | ---: |
| English | 16,122 / 16,384 | 3,559 | 19,681 / 21,504 |
| Spanish | 16,381 / 16,384 | 3,561 | 19,942 / 21,504 |

The 4,096-byte growth reserve, 1,536-byte loader reserve and 2,048-byte font
slot remain protected. Spanish has only **3 code bytes** free; further feature
work still needs the separately planned code-space work.

Tests cover priorities/ties/wildcards, absent/unknown/unmatched words, contained
and not-created matches, null/invalid references, direct/indirect operands,
zero/255 objects and last index, counts before/after repeated movement,
snapshot overrides, attributes/V1 absence, recursive/zero/saturated/depth-limited
and cyclic weights, split-bank/extent name/attribute reads, truncated child
metadata, shared-selector callers, queued sentences and nested process/DOALL
continuation. CPU tests do not substitute for a physical-Master check.
