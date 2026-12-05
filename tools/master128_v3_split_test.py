"""Build a standalone BBC Master MODE 2/MODE 1 split-screen diagnostic."""

from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src/master128/master128_v3_split_diag.s"
IMAGE = ROOT / "generated-artifacts/master128_v3_split_diag.bin"
LABELS = ROOT / "generated-artifacts/master128_v3_split_diag.lbl"
DEFAULT_OUTPUT = ROOT / "docs/fixtures/daad-v3-mode2-split-diagnostic.zip"


def package(output: Path = DEFAULT_OUTPUT) -> tuple[Path, int, int]:
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["make", "-C", str(ROOT / "src/master128"), "split-diag"],
        check=True,
    )
    image = IMAGE.read_bytes()
    page_end = (0x0E00 + len(image) + 0xFF) & 0xFF00
    if not 0x0E00 < page_end < 0x8000:
        raise ValueError("diagnostic does not fit below the reserved font area")
    inf = b"$.SPLITDI 00000E00 00000E00\n"
    package_readme = (
        "BBC MASTER MODE 2 / MODE 1 SPLIT DIAGNOSTIC\n\n"
        "Standalone emulator diagnostic; physical testing is unavailable.\n"
        "The interpreter still rejects MODE 2 records.\n"
        "See docs/master128-v3-mode2-split-diagnostic.md in the project for\n"
        "the test checklist and limitations.\n\n"
        "At a clean BASIC prompt, enter:\n"
        "PAGE=&0E00\n"
        "*LOAD SPLITDI 0E00\n"
        f"PAGE=&{page_end:04X}\n"
        "CALL &0E00\n\n"
        "Save any BASIC program first. The diagnostic uses shadow MODE 129,\n"
        "claims memory from &0E00, and temporarily uses System VIA T1.\n"
        "It returns automatically after about five seconds; no key is needed.\n"
        "The timer is 7872 VIA ticks, tested in BeebEm, not on hardware.\n"
        "The final two picture scanlines are a black switching separator.\n"
    ).encode("ascii")
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        archive.writestr("SPLITDI", image)
        archive.writestr("SPLITDI.inf", inf)
        archive.writestr("README.txt", package_readme)
    return output, len(image), page_end


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    output, size, page_end = package(args.output)
    print(f"Wrote {output} ({size}-byte program; use PAGE=&{page_end:04X}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
