# SETAT compatibility

Opcode 124 is the V3 `SETAT attrno, operation` CondAct.

- V2+ supports SETAT for every database version, as requested. Existing V1/V2
  games normally do not use this opcode.
- The attribute number selects one bit in Flags 28–59. Groups of eight count
  downwards from Flag 59: attributes 0–7 use Flag 59; 8–15 use Flag 58; the
  final group, 248–255, uses Flag 28.
- Operation 0 clears the selected bit, 1 sets it, and 2 toggles it.
  As in the V3 reference, the selector uses the low two bits; 3 also toggles.
- SETAT changes the selected flag bit only. It does not update the DDB's object
  attribute records or otherwise change an object's attributes.
- The first operand supports DAAD's usual flag indirection; the second is a
  literal operation value.
- The standard bank is always used, even if Flag 53 bit 1 enables the separate
  V3 alternate bank for HASAT/HASNAT. This is the requested V2+ extension
  contract, not a claim of full V3 compatibility.

The flag mapping and three defined operations follow the [DAAD Ready CondAct
reference](https://www.ngpaws.com/daadready/doc_en.html#condacts). The
operation masking follows the
[MSX2DAAD SETAT reference](https://github.com/nataliapc/msx2daad/blob/master/src/daad_condacts.c).
