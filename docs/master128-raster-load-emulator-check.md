# Raster report versus a Master loader run

## Result and limits

On 2026-12-05, two fresh jsbeeb Master boots loaded the deterministic CHECK
bundle through the production raster BASIC loader, BASIC IV, MOS 3.20 and
Acorn 1770 DFS. Both the DDB and graphics crossed bank boundaries.
The loader's map at `&7300` matched the corrected JSON report. All 65,536
bytes in banks 4–7 matched the predicted payload and untouched-space bytes.
FONT at `&7800` and DAADRUN at `&0E00` also matched their source hashes.

**This is emulator evidence, not a physical Master result.** Physical
hardware is unavailable under the project's emulator-only testing scope.
jsbeeb's headless TestMachine retains the real CPU, BASIC, MOS, DFS and disc
controller paths, but uses fake video/audio. No MOS calls, file reads,
OSWORD transfers, or BASIC procedures are stubbed by this check.
Execution stops immediately before DAADRUN's first instruction: this checks
loading, not game play or graphics rendering. CHECKDB has a smoke DDB prefix
and deterministic padding, rather than being a commercial game bundle.

The initial run exposed a real discrepancy: the report used the generic
planner's top-down graphics policy, whereas this BASIC loader appends
graphics to DDB. The report now explicitly selects sequential placement.
The generic planner's default is unchanged for other users.

## Setup and recorded observations

- Emulator: jsbeeb, model `Master` (BBC Master 128, DFS).
- Revision: `320a60b43a9fcc733a0a24ad537f53fc2119547b`.
- Host: Node `v22.23.5`, headless Linux.
- MOS ROM SHA-256:
  `1e9670195c766f720fd6c96b0524ae91d71807f11506f41076960733bc036ea8`.
- RAM mask `&0F`, pseudo-data mask 0, language ROM 12.
- Bundle: CHECKDB 20,000 bytes; CHECKGR 21,284 bytes, B3R1 MODE 1
  320×256, picture 7; FONT 2,048 bytes; English V3 raster DAADRUN 15,418
  bytes. Deterministic generation and full source hashes are retained in
  [the evidence record](fixtures/master128-raster-load-emulator.json).

Both fresh runs printed:

```text
CHECK
Loading and verifying...
Starting DAADRUN...
```

Observed extent records below use **combined logical offsets**; the JSON
report uses per-file offsets, so subtract 20,000 for graphics records.
Bank addresses are `&8000 + bank offset`.

| Asset | Combined offset | Default bank | Skip-bank-5 bank | Bank offset | Length |
|---|---:|---:|---:|---:|---:|
| DDB | 0 | 4 | 4 | 0 | 16,384 |
| DDB | 16,384 | 5 | 6 | 0 | 3,616 |
| Graphics | 20,000 | 5 | 6 | 3,616 | 12,768 |
| Graphics | 32,768 | 6 | 7 | 0 | 8,516 |

The default run reached the handoff at cycle 483,149,112. The second run
set the loader's documented `liveMask%` to 2, skipped bank 5 entirely, and
reached handoff at cycle 483,149,144. Bank 5 remained entirely `&A5` in
that run. Before either load, unused RAM banks were filled with `&A5`;
all free tails and excluded banks were checked for unexpected writes.

## Reproduce

The Python tests do not require Node or jsbeeb. The optional full-ROM run
requires Node 22 or newer, the root package-lock dependency (`pako`), Python
with this project's test dependencies, and cc65. Install the root Node
dependencies from the lockfile using your normal package setup.
Third-party source, ROMs, executable output, and raw captures stay in ignored
`generated-artifacts/`; do not redistribute ROMs in a project package.

```sh
git clone https://github.com/mattgodbolt/jsbeeb.git generated-artifacts/jsbeeb
git -C generated-artifacts/jsbeeb checkout 320a60b43a9fcc733a0a24ad537f53fc2119547b
make -C src/master128 v3raster-english

python3 -m tools.master128_raster_load_fixture build \
  generated-artifacts/raster-load \
  --runner generated-artifacts/master128_interpreter_v3raster_english.bin
node tools/check_master128_raster_load.mjs
python3 -m tools.master128_raster_load_fixture verify \
  generated-artifacts/raster-load

python3 -m tools.master128_raster_load_fixture build \
  generated-artifacts/raster-load-skip5 --occupied-mask 2 \
  --runner generated-artifacts/master128_interpreter_v3raster_english.bin
node tools/check_master128_raster_load.mjs \
  generated-artifacts/jsbeeb generated-artifacts/raster-load-skip5
python3 -m tools.master128_raster_load_fixture verify \
  generated-artifacts/raster-load-skip5

python3 -m unittest tests.test_master128_memory \
  tests.test_daad_v3_bbc_raster tests.test_master128_raster_load_fixture
```

Each build produces a DFS SSD image, its source files, loader listing,
manifest, and expected `report.json`. The driver loads that disc, tokenises
the production listing using the BASIC ROM, supplies the game name through
the emulated keyboard, and saves `capture.json`. Only listing indentation
is removed before tokenising; the second run changes only the configurable
live-bank mask. `verify` compares raw map records, complete bank contents,
FONT and DAADRUN, failing on any difference and writing `verified.json`.
The 1,800-second emulated timeout allows the byte-at-a-time BASIC read and
read-back loops to finish; it is not a host-time wait or a speed benchmark.
