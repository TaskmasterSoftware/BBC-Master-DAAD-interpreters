# BBC Master DAAD interpreters

Native 6502 DAAD interpreters for the **BBC Master 128**, with English and
Spanish builds, developer-defined 8×8 fonts and 40-column text.

Repository: https://github.com/TaskmasterSoftware/BBC-Master-DAAD-interpreters

## Start here

- [Build the interpreters](docs/building.md): requirements, commands, output files
  and tests that work without proprietary reference assets.
- [Use an interpreter](docs/using.md): loaders, DFS filenames, fonts, graphics,
  XMessages and preparing a disk image.
- [Compare versions and supported features](docs/versions.md): frozen V2+,
  separate V3 text/raster builds, compatibility scope and known limitations.
- [Source-only export and repository updates](docs/source-publication.md).

## Build quickly

Install **cc65** (providing `ca65` and `ld65`), **GNU Make** and
**Python 3.13 or newer**, then run from the repository root:

```sh
make -C src/master128 profiles v3text-profiles v3raster-profiles
```

All six binaries and their maps/labels are written to `generated-artifacts/`.
The build creates that directory and checks the interpreter memory limits.
Assembly does not require game databases, fonts, original interpreters, Node.js,
uv or a running Replit environment.

## Versions

| Build family | Main purpose | Graphics | External messages |
| --- | --- | --- | --- |
| V2+ | Closed V1/V2-targeted interpreter line, including SETAT | BBC BDG version 2 vectors, with embedded game font | No XMES support |
| V3 text | V3 gameplay without a graphics engine | None; separate required `FONT` | RAM-resident XMES |
| V3 raster | V3 gameplay and BBC raster pictures | B3R1 MODE 1 / split MODE 2 | RAM-resident XMES |

Both languages implement the same supported CondAct set; their parser and
character handling differ. The family/version of an interpreter is distinct
from the version byte in a DAAD database or graphics file.

## Source layout

```text
src/master128/   Assembly, include files, linker configuration and BASIC loaders
tools/          Python conversion, inspection, packaging and verification tools
tests/          Test source; some suites require separately supplied reference data
docs/           Build/use/support guides, format specifications and evidence notes
```

This is a **source-only repository**, not a game distribution. It does not
contain generated interpreter binaries, SSD/DSK images, ZIP packages, game
databases, fonts, ROMs, uploaded original interpreters, screenshots, Replit
configuration, agent records or workspace checkpoint history. Supply assets
that you are entitled to use; third-party material retains its own licensing.

The repository's existing [MIT license](LICENSE) is preserved. Third-party
emulators, dependencies and ROMs retain their upstream obligations; the optional
BeebEmu diagnostic patch is used with the upstream emulator, not as a replacement
license for it.

## Current limits

V2+ feature development is closed. V3 comparison evidence is substantial but
is not a claim of exhaustive compatibility or complete-game certification.
RESET retains a documented BBC policy. The split MODE 2 display has an
**accepted boundary-palette limitation**, particularly during scrolling;
an on-screen test's PASSED message does not prove a clean raster boundary.

See the [version guide](docs/versions.md) for the exact scope and the
[CondAct checklist](docs/daad-condact-status.md) for per-operation notes.
