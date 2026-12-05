# Standard Spectrum V2 EXIT

The BBC implementation follows the original Spectrum V2 EXIT contract.
PCW-only multipart AUTOLOAD is outside scope, as requested. A nonzero operand
never selects or loads a different database on this target.

| Operand | Result |
| --- | --- |
| 0 | Leave the game and return to BBC BASIC. |
| Any nonzero byte | Restart the current game through cold initialization. |

The operand supports ordinary first-parameter indirection. Neither path
executes later CondActs, caller continuations or pending DOALL iterations.
Restoring the native entry stack before restarting prevents repeated EXIT
calls from consuming the 6502 stack.

## Cold restart versus END and RESTART

EXIT's nonzero form reuses normal game initialization. It resets live flags,
object positions and carried count, private parser/process state, all eight
window records, colours and the startup MODE 129 display. It rebuilds the
asset map from retained loader arguments and reloads the game's font.
The RAMSAVE snapshot remains available within the current native CALL.

This is deliberately different from V2 END replay, which retains game state,
and from RESTART, which restarts processing without initializing windows and
game state. On eventual return, the existing font cleanup restores the
caller's font, whether departure was direct or followed a cold restart.

## Original-binary evidence

`tests/spectrum_original.py` pins both original V2 images by SHA-256.
EXIT reaches the shared return epilogue at `$6299` in both images. Seeing
that address alone is **not** evidence that nonzero EXIT returns to the O/S:
the startup caller immediately tests its return value.

With `capture_cold_restart=True`, the test resumes the original caller's
`JP NZ` at `$6129`, retaining the real A register and condition flags. It
observes the nonzero branch at `$606F` or the zero `RST 0` at `$612C`.
No replacement EXIT handler or invented restart decision is supplied.
Both language binaries take the nonzero path for 1, 2, 127 and 255, including
indirected operands from a nested process. Full Spectrum ROM startup is not
emulated; native cold-reset effects are checked separately on the 6502.

## Native checks

`tests/test_master128_exit.py` covers both languages, with:

- Zero EXIT from nested processes inside DOALL, with no continuation.
- Direct and indirect nonzero operands, including 2 and 255, with V1–V3 DDBs.
- Restored initial objects, carry limits, window geometry/colours and palette.
- Repeated nested restarts without stack growth.
- RAMSAVE surviving a cold EXIT restart.
- Game-font installation and caller-font restoration on both paths.

Existing V2 termination and process-loop regressions also cover the distinction
from END replay. These are CPU tests with MOS services, not physical Master
or full original V1/V3 equivalence.

```sh
python -m unittest tests.test_master128_exit \
  tests.test_master128_v2_termination tests.test_master128_process_loop -v
```
