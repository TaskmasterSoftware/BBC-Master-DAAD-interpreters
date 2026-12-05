# RESET: banked restoration and original V2 evidence

## Contract

The supplied *DAAD Manual 1991*, RESET entry in the object actions section,
describes placing all objects at positions from the object-start table and
setting relevant flags such as the number carried. RESET is not RESTART.

Native opcode 127:

- Restores exactly the header's actual object count, from zero through 255.
  Room, carried (254), worn (253), not-created (252), and nested-container
  positions are restored byte-for-byte.
- Recomputes Flag 1 from positions equal to 254; worn objects and container
  contents do not contribute. Repeated calls cannot accumulate the count.
- Preserves all other flags, including HERE (38), DOALL's report flags and
  the referred object's Flags 51/54–59. In particular it does not select the
  last copied object or refresh a stale reference snapshot.
- Sets live ISDONE and continues with the next CondAct. Nested callers
  continue normally. An active DOALL keeps its owner and iteration cursor,
  but subsequent searches use the restored positions.
- Leaves queued input and existing RAMSAVE storage/validity unchanged. It
  neither creates a save nor replaces or invalidates one.
- Reads the existing banked table through the extent-aware reader. Startup
  shares the restoration helper only; no validation, flag initialization,
  process restart or video initialization is called by RESET.

There is no new resident table or workspace. The memory checker and all its
protected reserves remain unchanged.

Measured after implementation:

| Build | Code + tables (limit 16,384) | Workspace | Total resident (limit 21,504) |
| --- | ---: | ---: | ---: |
| English | 16,095 | 3,559 | 19,654 |
| Spanish | 16,354 | 3,561 | 19,915 |

The Spanish build has only 30 bytes of code/table headroom; the separate
code-space work remains important. The 4 KiB growth reserve, 1,536-byte
loader reserve and 2 KiB font slot are still protected.

## Original English Spectrum V2

`tests/test_master128_reset.py` runs identical V2 databases through the
assembled native runtime and `tests/spectrum_original.py`. The latter verifies
the supplied interpreter's SHA-256 and executes its original Z80 dispatcher,
RESET and process code; it does not replace RESET with a Python model.

The comparisons establish:

| Case | Original English V2 observation |
| --- | --- |
| Mixed positions, including nested containers | Initial position bytes restored |
| Existing reference or null reference | Flags 51/54–59 unchanged, including stale location metadata |
| Other flags and player's room | Preserved |
| Nonempty RESET followed by ISDONE | Condition succeeds and next action executes |
| Nested PROCESS | Child and caller continuations execute |
| Active DOALL | Cursor survives; newly restored later matches are visited, removed matches are skipped |
| Queued clauses | Next PARSE uses the queued clause without another input line |
| RAMSAVE, RESET, RAMLOAD | Original saved state remains restorable |
| RESET before RAMSAVE | Does not create a snapshot; RAMLOAD still takes its unavailable path |

### Deliberate native differences

The explicit native requirements take priority over two observed quirks:

1. **Count accumulation:** with one initially carried object, live Flag 1
   seeded to 77 becomes 78 after RESET and 79 after a second RESET.
   Native recomputes it as 1 after either call. Ordinary V2 state comparisons
   explicitly seed Flag 1 to zero before RESET to isolate the other semantics;
   the quirk itself has a separate regression test.
2. **Zero objects:** original RESET in a child process returns to the harness
   without executing the next CondAct, the child's next entry or the caller's
   continuation. Native instead sets Flag 1 to zero, sets ISDONE and continues.
   Tests record both observations rather than claiming original parity here.

## Coverage and limits

CPU tests cover both English and Spanish native builds and real V1/V2/V3
fixture headers, zero/255-object extremes (including 255 carried objects),
all flags, repeated RESET, nested containers, nested processes, live DOALL
changes, snapshot presence/absence, and table reads split at multiple cache,
extent and physical sideways-bank boundaries.

These are CPU executions with MOS services stubbed, not physical Master
confirmation. Original evidence is specifically **English Spectrum V2**:
native V1/V3 and Spanish share the implementation without an independent
original-version/language compatibility claim. No hardware test database is
introduced by this work.

Run the focused suite with:

```sh
python3 -m unittest tests.test_master128_reset -v
make -C src/master128 profiles
```
