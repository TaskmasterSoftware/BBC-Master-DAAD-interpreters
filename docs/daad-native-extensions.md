# BBC V2 native extensions: SFX, EXTERN, GFX and CALL

The English and Spanish interpreters use the **same BBC extension interface**.
These CondActs follow the V2 call/continuation conventions; their executable
code and sound hardware interface are deliberately BBC-specific.

Existing Spectrum machine code, Commodore hardware addresses and SID register
sequences are **not portable BBC extensions**. Sharing the Commodore's 6502
instruction set does not make its operating system or memory map compatible.
Only run trusted code assembled for this BBC interface.

## Original evidence

The 1991 DAAD manual's external-command chapter, the supplied Spanish
Commodore PRG and both supplied Spectrum V2 binaries were checked.
`tests/test_master128_extensions.py` pins their SHA-256 identities and executes
their actual instructions; it does not substitute a model of their handlers.

| Operation | Commodore V2 evidence | Spectrum English/Spanish V2 evidence |
| --- | --- | --- |
| SFX | Handler `&0B9B` calls replaceable vector `&081C`. A is the resolved first value, Y the second. Default vector writes A to SID register `&D400+Y`. | Handler `&62C1` calls vector `&600D`, with A resolved and BC pointing at the second operand. |
| EXTERN | Handler `&0B8D` calls replaceable vector `&0819`, with the same operand convention. | Handler `&62BA` calls vector `&600A`. |
| GFX | Handler `&0FD5` consumes the remaining operand and continues. No graphics effect or external dispatch. | Handler `&65A7` likewise consumes the remaining operand and continues. |
| CALL | Handler `&1014` reads the two address bytes and calls that address. The stream already points at the next byte. | Handlers `&6777` / `&677B` read the two address bytes and call the resulting address, leaving BC on the next byte. |

The Commodore dispatch test also verifies first-operand indirection, inline
data consumption, continuation and the done result. Its startup code copies
the database extension vectors into the live interpreter vectors.

The V2 header words at offsets **34 and 36** install EXTERN and SFX,
respectively. Zero leaves the corresponding default installed. The word at
38 is the separate interrupt hook, **not a GFX vector**. There is no new GFX
header field in this implementation.

The BBC copies its two hook words on a cold load/full EXIT restart.
Ordinary RESTART and END replay keep the installed hooks. Changing the
database header during play does not silently reinstall them.
V1 has no such header fields and uses the defaults.

## SFX: BBC sound and replaceable native hook

`SFX value1 value2` has two one-byte operands. Standard first-operand
indirection applies. If an SFX hook was installed, it replaces the default
completely, even when `value2` is not one of the services below.

Without a hook, the BBC-native convention is:

| Source | Meaning |
| --- | --- |
| `SFX firstFlag 7` | Submit an eight-byte MOS SOUND block beginning at that flag, through OSWORD 7. |
| `SFX firstFlag 8` | Submit a fourteen-byte MOS ENVELOPE definition beginning at that flag, through OSWORD 8. |

This uses the operating system's sound queues and envelopes rather than
writing to the sound chip behind MOS's back. Sound is queued, **not a
synchronous BEEP**; use PAUSE or game logic when a wait is required.

For SOUND, the four little-endian 16-bit words are:

1. Channel, including MOS flush/synchronisation bits.
2. Amplitude or envelope selection (signed where MOS specifies it).
3. BBC pitch.
4. Duration, in MOS 1/20-second units.

For example, this submits a half-second note at pitch 53 on channel 2,
flushing that channel's previous sound, with amplitude -10:

```text
LET 100 18
LET 101 0
LET 102 246
LET 103 255
LET 104 53
LET 105 0
LET 106 10
LET 107 0
SFX 100 7
```

An envelope block contains the fourteen bytes of the BBC ENVELOPE statement,
starting with the envelope number. Define it with service 8, then select
that envelope in a SOUND block's amplitude word.

The entire block must fit within Flags 0–255: the highest starting flags are
248 for SOUND and 242 for ENVELOPE. Unknown service numbers and overrunning
blocks report `BAD DDB DATA`; they are not silently interpreted as SID or AY
register writes. MOS remains responsible for interpreting the sound/envelope
fields. BEEP retains its existing, separate duration/pitch contract.

## EXTERN

The V2 encoding has two operand bytes, despite the short `EXTERN value`
heading in parts of the manual. The first is resolved through normal
indirection; both are supplied to the BBC routine.

An installed hook is a nonzero logical database address from header word 34.
It must refer to a byte inside the loaded DDB. Missing or invalid data uses
the normal data-error exit. With no hook, EXTERN does nothing and continues.

On entry, the inline cursor points **at the second operand**. A routine can
consume following inline data, leaving the cursor on the **last consumed
byte**. On return the interpreter advances once, as original V2 does.

## CALL

CALL has a little-endian two-byte address. High-bit first-operand
indirection resolves **only its low address byte**, as in V2.

* An address inside the logical DDB range, `&8400` through the byte before
  its declared end, selects that byte's mapped sideways-RAM bank and
  translates the address to the CPU's `&8000–&BFFF` window.
* An address outside that logical range is called directly in the current
  BBC address space. It is not offset, relocated or validated as executable.

CALL's inline cursor already points **at the next CondAct or first inline
data byte**. On return it must point at the next CondAct; there is no
additional implicit increment. CALL does not promise meaningful operand
registers, so put application parameters in flags or inline data.

As with original CALL, an invalid native address or an unbalanced/non-returning
routine can crash the machine. This is an assembly-language facility, not
sandboxed code execution. In particular, do not assume the logical DDB
address is also the CPU execution address.

## Shared BBC calling convention

| Register / zero page | Meaning |
| --- | --- |
| A | Resolved first operand for SFX/EXTERN. |
| X | Zero on entry. |
| Y | Second operand for SFX/EXTERN. |
| `&70/&71` | Little-endian resident address of Flag 0. |
| `&72/&73` | Little-endian resident address of Object 0's mutable position. |
| `&74/&75` | Little-endian **file offset** of the inline cursor, not an absolute CPU pointer and not an `&8400`-based address. |

The six zero-page bytes belong to this interface only while the routine is
running. The interpreter saves and restores their previous contents. Routines
must preserve the flag/object pointers and may update the inline cursor.
They must balance the stack, return with RTS and preserve the interrupt-enable
state. A/X/Y and arithmetic condition flags need not be preserved; the
interpreter clears decimal mode after return.

Native writes through the flags/objects pointers change the live game state.
Changes to Flags 33/34 also update subsequent entry matching. A routine moving
objects directly is responsible for maintaining the game's carried count and
other intended bookkeeping; it is not implicitly performing GET or DROP.

Two fixed entry points work in either language build:

| Address | Service |
| --- | --- |
| `&0E03` | Read the byte at the current inline cursor without advancing. A is the result; carry clear means success, carry set means out of range. |
| `&0E06` | Increment the inline cursor, including its high byte on wrap, then perform the same bounded read. |

These services may clobber X/Y and reader scratch. Check carry on failure;
they deliberately return rather than unwinding a live banked call.
They read through the extent map, so **inline data may cross extent/bank
boundaries**.

For example, a position-independent SFX/EXTERN callback can record its first
value in Flag 200 and one inline byte in Flag 201:

```asm
    ldy #200
    sta ($70),y
    jsr $0E06           ; Skip from second operand to first inline byte.
    bcs finished
    ldy #201
    sta ($70),y
finished:
    rts
```

The runtime restores both MOS's ROM-selection shadow `&F4` and the hardware
bank register `&FE30` after the routine. Bank changes update both with
interrupts temporarily masked. Normal MOS calls may be used from banked
code. Database-read caches are invalidated after return, so a routine's
database edits are visible to later CondActs.

### Code placement constraints

No arbitrary Z80/Commodore binary translation, code copying or native-code
relocation is performed. A DDB routine must fit in **one physical mapped
extent/bank**. The normal asset loader does not realign individual routines.
Keep routines position-independent (relative branches and stable BBC/MOS
entry points), or link internal absolute references for the actual physical
placement shown by the loader's map. Inline data accessed through the two
services above need not be in that same bank.

Do not recursively enter the interpreter, change its extent map, corrupt
its saved stack, or overwrite its private workspace. Native code is trusted,
just as in the originals. The protected growth/loader/font reservations are
not new extension storage.

## GFX

For the V2 behaviour of the supplied originals, GFX consumes its two operands,
applies ordinary first-operand indirection, sets the done result and continues
without a graphics operation. This is a verified platform-specific no-op,
not an unimplemented screen command.

The BBC still uses PICTURE/DISPLAY and the BDG vector command set for normal
graphics. DOS/16-bit screen switching, modern DAAD Ready multimedia extensions
and C64/CPC split-screen extensions are not added by this no-op.

## Scope and verification

Automated tests execute the real assembled BBC code in both language profiles,
including resident and banked calls, all three hook/call paths, direct and
indirect operands, cursor continuation, cross-extent inline reads, code that
changes flags/objects/database data, cold-installed vectors, zero-page/bank/
stack restoration and bad return-cursor recovery. Default SOUND/ENVELOPE
blocks and their exact flag-range boundaries are covered.

These use CPU execution with MOS stubs: they are **not** physical Master
confirmation of banked MOS calls, interrupts or audible SFX/envelopes.
The user's earlier BEEP hardware confirmation does not verify this new SFX
interface.

## Physical Master test package

`docs/downloads/master128-native-extensions-test.zip` contains current English
and Spanish DAADRUN builds, paired EXTDB/EXTGR and HOOKDB/HOOKGR diagnostics,
DFS `.inf` sidecars, the actual 8×8 font, the current loader listing and a
numbered hardware checklist. EXT exercises default SOUND and ENVELOPE, EXTERN,
banked CALL, a direct resident MOS CALL and inline-data reads. HOOK proves that
an installed SFX hook replaces the default service handling.

The package CPU checks reuse the machine-code fixtures in
`tests/test_master128_extensions.py`, and execute both packaged databases
through the current English and Spanish interpreters. CPU checks alone do not
establish physical results; see the hardware report below for confirmed
observations and remaining gaps.
Rebuild the ZIP with `python3 -m tools.master128_extensions_test`.

### Physical Master results

The user reports that the EXT diagnostic played its note and that all PASS
messages appeared. This confirms the displayed EXTERN and banked CALL checks
passed in that run. The user also reports that HOOK worked; no sound is
expected there because its SFX hook replaces the default MOS sound services.
The specific language folder used was not recorded.

The user's HOOK screenshot also shows `Keyboard/clock OK after SFX hook.`,
three identical PASS messages, the final diagnostic message and a return to
the BASIC prompt, with no displayed failure. Three PASS lines are expected:
the diagnostic separately checks the last first operand (100), last service
operand (7) and hook call count (2), using the same success text for each.
This confirms continuation past the post-callback ANYKEY in the pictured
run, but a still image cannot distinguish keypress from timeout completion.
The final `Hardware checks remain outstanding` text is a fixed reminder in
the diagnostic, not a detected failure or an assessment of the user's run.

The report does not establish whether the separate keypress and idle-timeout
checks were both run after callbacks. It also does not independently verify
interrupt-enable preservation or calls to MOS from banked callback code. The
package's direct `OSNEWL` call is resident, while its banked CALL test reads
inline data and returns; those should not be described as a banked MOS call.
Keep these behaviors listed as unconfirmed until they are specifically tested.

The optional `#INT`/50-Hz callback, Maluva/DAAD Ready protocols and V3's changed
EXTERN convention remain separate work. V3 currently retains this native V2-style
dispatch; it is not claimed as original V3 EXTERN compatibility.
