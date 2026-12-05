"""Build the reproducible BDG v2 designer and Master hardware-test handoff."""
from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile

from .bdg import CommandStreamBuilder, Entry, Font, build_bundle, validate_bytes
from .bdg_render import render_picture
from .cpc_to_bdg import build_viewer_ddb, convert, read_cpc

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "BBC-DAAD-Vector-Graphics-v2.0"
SOURCE_FILES = {
    "T1": "T1G_1796293897843.BIN",
    "T2": "T2G_1796293897842.BIN",
}


def pixel_diagnostic(font: bytes) -> bytes:
    """Small scene demonstrating placements that v1 could not express."""
    bitmap = bytearray(font)
    bitmap[255 * 8:] = bytes((255, 129, 66, 36, 24, 36, 66, 255))
    stream = CommandStreamBuilder()
    # Four pens coexist within one 8×8 cell; inclusive unaligned rectangles.
    for i, pen in enumerate((1, 2, 3, 0)):
        stream.set_ink(pen).move_abs(3 + i * 2, 250).block_to(4 + i * 2, 245)
    # Unaligned glyphs, including byte and right-screen boundary crossings.
    stream.set_ink(1).set_paper(0)
    for x in (3, 14, 25, 36, 247, 255, 268, 311, 319):
        stream.text(255, x, 230)
    # Every physical column, with no 256→320 coordinate expansion.
    for x in range(320):
        stream.set_ink(x % 3 + 1).plot_abs(x, 210)
    stream.set_ink(2).move_abs(253, 190).block_to(319, 180)
    stream.set_ink(3).move_abs(300, 170).line_rel(-256, -25)
    return build_bundle(
        (Entry(0, 0, stream.finish(), height=15),),
        (Font(0, 8, bytes(bitmap)),), 0,
    )


README = """# BBC DAAD Vector Graphics v2.0

This replaces the previous v1 handoff. Use **spec/DAAD-BBC-Vector-Graphics-v2.0.md**
as the current binary contract. There is no v1 compatibility decoder.
Do not combine these graphics with a v1 interpreter.

## What's changed

- Native 320×256 pixel coordinates; every horizontal pixel is addressable.
- TEXT places an opaque 8×8 glyph at any pixel anchor, not only a text cell.
- BLOCK_TO fills inclusive pixel rectangles without cell or byte rounding.
- Ninth coordinate bits and INVERSE/OVER flags are packed into the opcode.
- MOVE, PLOT, relative MOVE/LINE/FILL and BLOCK_TO use three bytes.
- TEXT and SHADE use four bytes. Ordinary game text remains 8×8/40 columns.
- CPC TEXT and BLOCK import are supported. CPC's already-rounded stored
  rectangles are preserved; the BBC does not add alignment restrictions.

BLOCK_TO takes its first corner from the existing drawing cursor. Its
three-byte length excludes any separate MOVE used to position that cursor.

## Contents

- spec/: complete current binary specification, examples and validation rules.
- tools/: dependency-free Python converter, writer/validator and preview renderer.
- samples/source-cpc/: supplied original T1/T2 graphics, with AMSDOS headers.
- samples/bbc-bdg/: regenerated full filled T1/T2 bundles and PIX diagnostic.
- samples/viewer-ddb/: matching slideshow DDBs.
- samples/previews/: host-generated sample PNGs, not BBC screenshots.
- assets/: the ordinary-text 8×8 font used to reproduce T1/T2 outputs.
- runtime/english/ and runtime/spanish/: freshly built matching DAADRUN files.
- runtime/LOADER.bas: the current matched-name DB/GR loader.
- hardware/: short DFS-name copies T1DB/T1GR, T2DB/T2GR and PIXDB/PIXGR.
- references/: the supplied DAAD Builder format/conversion guides.
- SHA256SUMS.txt: file checksums.

The CPC converter retains separate ordinary-text and original picture fonts.
Multicolour CPC shade glyphs that cannot be represented by a one-bit BDG
pattern are rejected explicitly. CPC palette reduction remains approximate.
T1/T2 contain no TEXT/BLOCK commands; PIX and synthetic CPU tests exercise the
new placements instead. Original CPC handler tests separately verify their
firmware calls and cursor preservation.

## Reproduce the T1/T2 files

Use Python 3.10 or newer from the extracted package root:

```sh
mkdir -p build
python3 -m tools.cpc_to_bdg samples/source-cpc/T1G.GRA build/T1G.BDG \\
  --font assets/DAAD-AD8x8.CHR --font-cell-width 8 --viewer build/T1VIEW.DDB
python3 -m tools.cpc_to_bdg samples/source-cpc/T2G.GRA build/T2G.BDG \\
  --font assets/DAAD-AD8x8.CHR --font-cell-width 8 --viewer build/T2VIEW.DDB
python3 -m tools.bdg validate build/T1G.BDG
python3 -m tools.bdg validate build/T2G.BDG
```

The generated BDGs reproduce the included files byte-for-byte. Add
--outlines-only for a line diagnostic or --compact for lossless subroutine
factoring. Existing outputs require --force to replace them.

## Master 128 testing

Copy one language's DAADRUN, LOADER.bas and the desired hardware/ files to the
BBC disk. Tokenize/load the BASIC loader using your usual transfer method.
Use DFS names without extensions: DAADRUN, LOADER, T1DB, T1GR, T2DB, T2GR,
PIXDB and PIXGR. Ensure the intended DFS directory is selected.

Run CHAIN "LOADER" and select PIX, T1 or T2. A key advances the slideshow;
the final key returns to BASIC. The loader writes usable sideways-RAM banks:
keep the same safe bank-exclusion arrangement as your previous tests.

PIX shows four logical pens in a small shared cell, unaligned pattern glyphs,
glyphs crossing X=255/256 and the right edge, all 320 columns as a coloured
horizontal line, an unaligned rectangle on the right, and a wide-offset line.
Compare it with samples/previews/PIX.png.

Both language builds and native CPU pixel tests have been checked in the
workspace. **The v2 runtime and files still need physical Master confirmation.**
Earlier physical T1/T2 confirmations apply to v1, not automatically to v2.
"""


def package(output: Path) -> dict[str, int]:
    subprocess.run(["make", "-C", str(ROOT / "src/master128"), "profiles"],
                   check=True, capture_output=True)
    font = (ROOT / "attached_assets/0_AD8x8_1796108909879.CHR").read_bytes()
    files = {
        "README.md": README.encode(),
        "spec/DAAD-BBC-Vector-Graphics-v2.0.md":
            (ROOT / "docs/daad-bbc-vector-format-v2.0.md").read_bytes(),
        "assets/DAAD-AD8x8.CHR": font,
        "tools/__init__.py": b"",
        "runtime/LOADER.bas": (ROOT / "src/master128/master128_asset_loader.bas").read_bytes(),
    }
    for name in ("bdg.py", "bdg_render.py", "cpc_to_bdg.py"):
        files[f"tools/{name}"] = (ROOT / "tools" / name).read_bytes()
    for profile in ("english", "spanish"):
        files[f"runtime/{profile}/DAADRUN"] = (
            ROOT / f"generated-artifacts/master128_interpreter_{profile}.bin"
        ).read_bytes()
    for filename, destination in (
        ("daad-drawstring-vector-file-formats_1796075277813.txt", "DAAD-Builder-formats.txt"),
        ("Pasted-DAAD-BUILDER-DRAWSTRING-CONVERSION-GUIDE-ZX-Spectru-179_1796294375060.txt",
         "DAAD-Builder-conversions.txt"),
    ):
        files[f"references/{destination}"] = (ROOT / "attached_assets" / filename).read_bytes()
    sizes = {}
    for stem, source_file in SOURCE_FILES.items():
        original = (ROOT / "attached_assets" / source_file).read_bytes()
        graphics = convert(read_cpc(original), font)
        bundle = validate_bytes(graphics)
        viewer = build_viewer_ddb(tuple(e.entry_id for e in bundle.entries), stem)
        files[f"samples/source-cpc/{stem}G.GRA"] = original
        files[f"samples/bbc-bdg/{stem}G.BDG"] = graphics
        files[f"samples/viewer-ddb/{stem}VIEW.DDB"] = viewer
        files[f"hardware/{stem}GR"] = graphics
        files[f"hardware/{stem}DB"] = viewer
        picture = 21 if stem == "T1" else 35
        files[f"samples/previews/{stem}G-picture-{picture}.png"] = render_picture(bundle, picture).to_png()
        sizes[stem] = len(graphics)
    diagnostic = pixel_diagnostic(font)
    viewer = build_viewer_ddb((0,), "PIX")
    files["samples/bbc-bdg/PIX.BDG"] = files["hardware/PIXGR"] = diagnostic
    files["samples/viewer-ddb/PIXVIEW.DDB"] = files["hardware/PIXDB"] = viewer
    files["samples/previews/PIX.png"] = render_picture(validate_bytes(diagnostic), 0).to_png()
    files["SHA256SUMS.txt"] = "".join(
        f"{sha256(data).hexdigest()}  {name}\n" for name, data in sorted(files.items())
    ).encode()
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            archive.writestr(f"{PREFIX}/{name}", data)
    with ZipFile(output) as archive:
        if archive.testzip() is not None:
            raise ValueError("handoff ZIP failed its integrity check")
    return sizes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "generated-artifacts" / f"{PREFIX}.zip")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if args.output.exists() and not args.force:
        parser.error("output already exists; pass --force to replace it")
    print(f"Wrote {args.output}: {package(args.output)}")


if __name__ == "__main__":
    main()
