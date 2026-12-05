#!/usr/bin/env python3
"""Assemble a BBC V3 text-only test ZIP for both runtime language profiles."""

from __future__ import annotations

import argparse
from pathlib import Path
import zipfile

from master128_native_smoke import build_smoke_ddb


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "generated-artifacts"
FONT_PATH = ROOT / "attached_assets" / "0_AD8x8_1796108909879.CHR"
LOADER_PATH = ROOT / "src" / "master128" / "master128_v3_text_loader.bas"
PROFILES = {
    "English": BUILD / "master128_interpreter_v3text_english.bin",
    "Spanish": BUILD / "master128_interpreter_v3text_spanish.bin",
}
TEST_MESSAGE = b"V3 TEXT OK: A\x0eA\x0fA"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=BUILD / "master128-v3-text-only-test.zip",
    )
    args = parser.parse_args()

    if not FONT_PATH.is_file() or FONT_PATH.stat().st_size != 2048:
        raise SystemExit("the supplied FONT source must be exactly 2048 bytes")
    missing = [str(path) for path in PROFILES.values() if not path.is_file()]
    if missing:
        raise SystemExit(
            "build both V3 text-only profiles first:\n" + "\n".join(missing)
        )

    font = FONT_PATH.read_bytes()
    ddb = build_smoke_ddb(TEST_MESSAGE)
    loader = LOADER_PATH.read_text(encoding="ascii")
    loader = loader.replace("\r\n", "\n").replace("\n", "\r\n").encode("ascii")
    readme = (
        "BBC MASTER 128 - V3 TEXT-ONLY TEST\n"
        "\n"
        "This folder contains one language profile. Copy all four files in the\n"
        "profile folder into the current disk directory on a BBC Master 128 or\n"
        "emulator. At the BASIC prompt, enter *EXEC LOADER, then RUN. When asked\n"
        "for the game name, enter V3TST. The loader opens V3TSTDB, FONT and\n"
        "DAADRUN. Enter GO in the game to see its response.\n"
        "\n"
        "The game response prints A in the lower charset, switches to the upper\n"
        "charset for the next A, then switches back for the final A. The typed\n"
        "GO echo and game response both use the supplied raw FONT file.\n"
        "\n"
        "FONT is 2048 raw bytes: 256 glyphs, 8 rows each, in character-code\n"
        "order. It has no header or load address. This baseline has no graphics\n"
        "file. PICTURE has no image to select; DISPLAY performs no drawing.\n"
        "\n"
        "LOADER is numbered BBC BASIC source text. *EXEC enters it into BASIC;\n"
        "it is not a tokenized BASIC program. The V2+ loader and interpreter\n"
        "are not included or changed by this package.\n"
    ).encode("ascii")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("README.txt", readme)
        for profile, image_path in PROFILES.items():
            folder = profile + "/"
            archive.writestr(folder + "README.txt", readme)
            archive.write(image_path, folder + "DAADRUN")
            archive.writestr(folder + "V3TSTDB", ddb)
            archive.writestr(folder + "FONT", font)
            archive.writestr(folder + "LOADER", loader)

    print(f"Wrote {args.output} ({args.output.stat().st_size} bytes).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
