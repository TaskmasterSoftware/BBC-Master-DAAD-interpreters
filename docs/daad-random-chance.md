# RANDOM and CHANCE compatibility

## Contract and original evidence

The 1991 manual's RANDOM section specifies an inclusive **1–100** flag
assignment. Its CHANCE paragraph reverses the comparison in its first
sentence, but its CHANCE 50 example says draws 1–50 succeed.

The supplied, SHA-pinned original English Spectrum V2 interpreter resolves
this contradiction: CHANCE succeeds exactly when **draw <= percentage**.
The actual instructions at `$6202` call the original random routine at
`$6D29`, compare the operand against the returned H register, and accept
carry clear, including equality. RANDOM at `$6644` calls the same routine
and passes H to the original checked flag writer.

`tests/test_master128_random.py` executes those original instructions, not a
replacement generator or comparison. The harness optionally controls only
the Spectrum SEED system variable at `$5C76`; default callers are unchanged.
Seeds 2, 250 and 253 produce first draws 1, 99 and 100 respectively. These
controlled draws test comparisons immediately below, at and above a draw,
as well as percentage operands 0, 1, 50, 99, 100, 101, 127, 128, 254 and 255.
Across all 256 seed low bytes, original RANDOM reaches exactly values 1–100.

Confirmed original V2 behaviour:

- CHANCE 0 always fails, CHANCE 1 succeeds only on draw 1, CHANCE 99 fails
  only on draw 100, and CHANCE 100–255 always succeeds. Large operands are
  unsigned percentages, not reduced modulo 100 or interpreted as signed.
- CHANCE preserves prior ISDONE on success **and** failure. Success executes
  the next CondAct; failure skips only the current entry.
- RANDOM supports first-operand indirection, including a pointer/destination
  alias, Flag 0 and Flag 255. It sets ISDONE and continues the entry.
- RANDOM into Flags 33/34 changes subsequent verb/noun entry matching.
- HERE (Flag 38) is **not read-only**: a draw below the location count is
  accepted. A draw at or above that count raises GAME ERROR 1 before writing
  the flag or executing later CondActs.
- Nested PROCESS/DOALL continuations survive both operations.

Native CPU tests cover both language builds and actual V1, V2 and V3 fixtures.
They do not establish independently observed original V1/V3 or original
Spanish behaviour. No physical BBC Master test or exact cross-platform
random-sequence equivalence is claimed.

## BBC generator and lifetime

The existing nonzero eight-bit LFSR is shared by prompt selection, RANDOM
and CHANCE. Its 255-state cycle visits every byte 1–255 exactly once.
The first consumer lazily reads the MOS five-byte centisecond clock once,
XORs its bytes and forces a nonzero seed. A clock of zero is safe. No game
flag, extra private byte, division table or repeated clock read is needed.

For a percentage draw, reject raw values 201–255 and fold accepted values
101–200 onto 1–100 by subtracting 100. Each returned value has exactly two
preimages per raw cycle. Full-cycle assembled-CPU checks prove balance
without statistical tolerances or flaky random assertions. CHANCE always
consumes a draw, even for operands 0 and 100–255.

Prompt selection retains its existing low-two-bit mapping onto SM2–SM5 when
Flag 42 is zero; an explicit Flag 42 prompt neither draws nor seeds.
Thus prompts can affect subsequent game random draws, and vice versa.
Prompt low-bit selection is not claimed to have the percentage sampler's
exact balance over 255 raw states. Queued clauses do not draw a prompt.

Warm RESTART continues the stream. RAMSAVE/RAMLOAD still snapshot only flags
and object locations, not the private generator, so RAMLOAD cannot rewind it.
Full initialization (fresh CALL, END replay or nonzero EXIT) clears the
private state and the next consumer seeds again. This retains the existing
prompt-generator startup lifetime rather than enlarging RAMSAVE's scope.

## Space and regressions

Both binaries were measured before editing:

| Profile | Before code + tables | After code + tables | Limit |
| --- | ---: | ---: | ---: |
| English | 16,122 | 16,066 | 16,384 |
| Spanish | 16,381 | 16,325 | 16,384 |

To fit without removing any feature, sparse condition classification uses
a compact opcode list in place of repeated comparisons. The unused prototype
dispatch/classification tables were removed; they had no runtime consumers.
Actual handlers, action-status exceptions and unsupported-opcode behaviour
remain intact. There is no workspace growth: English uses 3,559 bytes,
Spanish 3,561 bytes. The 4 KiB growth reserve, 1.5 KiB loader reserve and
2 KiB active-font slot remain unchanged.

The focused tests additionally cover logical-sentence destinations, safe
HERE writes, unchanged flags on CHANCE, constant clocks, no reseeding,
shared prompt draws, explicit prompts, nested processes/DOALL, warm restart,
full restart and RAMLOAD. Run:

```sh
make -C src/master128 profiles
python3 -m unittest tests.test_master128_random -v
```
