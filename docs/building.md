# Building from source

Run the commands in this guide from the repository root unless stated otherwise.

## Requirements

- **cc65 toolchain**, with `ca65` and `ld65` on PATH.
- **GNU Make**.
- **Python 3.13+** as `python3` on PATH.

For example, systems with a packaged cc65 toolchain can install that package
using their normal package manager. On Windows, use an environment providing
GNU Make and these command-line tools, such as WSL.

The assembly build uses only the Python standard library. It does not read
anything from `attached_assets/`, download a ROM or require a game font.

## Build targets

```sh
# Frozen V2+, both languages:
make -C src/master128 profiles

# Separate V3 text-only builds:
make -C src/master128 v3text-profiles

# Separate V3 raster builds:
make -C src/master128 v3raster-profiles

# All six:
make -C src/master128 profiles v3text-profiles v3raster-profiles
```

Individual targets are `english`, `spanish`, `v3text-english`,
`v3text-spanish`, `v3raster-english` and `v3raster-spanish`.
Use an explicit profile target: plain `make -C src/master128` retains the
historical bootstrap default, not the normal language builds.

Tools can be overridden, for example:

```sh
make -C src/master128 CA65=/path/to/ca65 LD65=/path/to/ld65 profiles
```

### Output files

All files go into `generated-artifacts/`, created automatically on first build.

| Family | English binary | Spanish binary |
| --- | --- | --- |
| V2+ | `master128_interpreter_english.bin` | `master128_interpreter_spanish.bin` |
| V3 text | `master128_interpreter_v3text_english.bin` | `master128_interpreter_v3text_spanish.bin` |
| V3 raster | `master128_interpreter_v3raster_english.bin` | `master128_interpreter_v3raster_spanish.bin` |

Each interpreter also has `.map` and `.lbl` output; `.o` files are intermediate
objects. Copy the selected `.bin` onto the game disk under the DFS name
**`DAADRUN`**, without the `.bin` extension. Match it to the correct loader:
see [using an interpreter](using.md).

The machine-code entry/load address is `&0E00`. The production loader explicitly
loads there; do not enter a host `.bin` file as a BASIC program.

## Memory checks

Every interpreter link invokes `check_master128_budget.py`. A failed budget
check is a build failure, not a warning to ignore. It protects code/table
encoding constraints, resident memory, the growth/loader reservations and
the active font area.

To inspect a map again:

```sh
python3 src/master128/check_master128_budget.py \
  generated-artifacts/master128_interpreter_v3raster_spanish.map
```

The [memory budget](master128-interpreter-memory-budget.md) records measured
sizes. V2+ is frozen; do not reclaim its space by removing supported features
or changing its runtime when working on the separate V3 family.

## Tests without external assets

These small checks use Python's standard library and synthetic data:

```sh
python3 -m unittest \
  tests.test_export_github_source \
  tests.test_master128_budget \
  tests.test_source_only_raster -v
```

The tests and checks should be run from the repository root so `tools` and
`tests` are importable. The Git-ignore-specific test explicitly skips when
testing an unpacked source archive without a Git checkout.

### Optional emulator/reference dependencies

For native CPU and original-Z80 comparison suites, install the optional test
dependencies using a supported Python package manager. With uv:

```sh
uv sync --extra test
uv run --extra test python -m unittest tests.test_master128_mode2 -v
```

The full test collection is **not** a clean-clone smoke-test command. Many
reference, font, game and full-machine tests expect separately supplied files
under `attached_assets/`, or generated fixtures under `docs/fixtures/`.
Those inputs are intentionally not redistributed here. Read each suite's
fixtures and relevant evidence document before running it. Do not replace
pinned originals with unrelated upstream binaries simply to make a test run.

Optional JavaScript/full-machine probes also need their separately configured
emulator, ROMs and generated resources. The Node manifests are helper-tool
dependencies, not part of the assembly build.

## Other targets and cleanup

`bootstrap`, `skeleton`/`interpreter`/`mode129`, and `split-diag` are historical
or diagnostic entry points, not additional supported game-interpreter families.
Use the named language/profile targets for normal builds.

```sh
make -C src/master128 clean
```

This removes the Makefile's named build products, not your game assets or all
other generated test output.
