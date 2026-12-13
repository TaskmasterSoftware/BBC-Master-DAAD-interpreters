"""Build blank 80-track BBC Master V2+ and V3 bootable DFS disk templates."""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "generated-artifacts" / "master128-base-disks"
SECTORS = 800
SECTOR_SIZE = 256
BOOT_OPTION_EXEC = 3
BOOT_FILE = b'*BASIC\rPAGE=&0E00\rMODE 132:CLS\rCHAIN "LOADER"\r'
PROFILES = {
    "V2PLUS": (
        "DAAD V2PLUS",
        ROOT / "src/master128/master128_asset_loader.bas",
    ),
    "V3": (
        "DAAD V3",
        ROOT / "src/master128/master128_v3_raster_loader.bas",
    ),
}
LOADER_PROFILES = {
    "v2plus": PROFILES["V2PLUS"][1],
    "v3text": PROFILES["V3"][1],
    "v3raster": ROOT / "src/master128/master128_v3_raster_loader.bas",
}


def _tokenized_loaders(output_dir: Path) -> None:
    subprocess.run(
        [
            "node",
            str(ROOT / "tools" / "tokenize_master128_loaders.mjs"),
            str(output_dir),
        ],
        cwd=ROOT,
        check=True,
    )


def build_ssd(title: str, files: list[tuple[str, bytes]], *, boot_option: int = BOOT_OPTION_EXEC) -> bytes:
    """Write ordinary Acorn DFS catalogue and file sectors for a single-sided 80-track SSD."""
    if not 0 <= boot_option <= 3:
        raise ValueError("DFS boot option must be 0 through 3")
    if len(files) > 31:
        raise ValueError("DFS supports at most 31 files in its root catalogue")

    image = bytearray(SECTORS * SECTOR_SIZE)
    disk_title = title[:12].ljust(12).encode("ascii")
    image[:8] = disk_title[:8]
    image[SECTOR_SIZE:SECTOR_SIZE + 4] = disk_title[8:]
    image[0x104] = 0
    image[0x105] = len(files) * 8
    image[0x106] = ((SECTORS >> 8) & 3) | (boot_option << 4)
    image[0x107] = SECTORS & 0xFF

    next_sector = 2
    for index, (name, data) in enumerate(files):
        if not 1 <= len(name) <= 7:
            raise ValueError(f"DFS filename must be 1-7 characters: {name!r}")
        if any(char in name for char in ' .:"#*'):
            raise ValueError(f"invalid character in DFS filename: {name!r}")
        required_sectors = (len(data) + SECTOR_SIZE - 1) // SECTOR_SIZE
        if next_sector + required_sectors > SECTORS:
            raise ValueError(f"not enough room for DFS file {name}")

        entry = 8 + index * 8
        image[entry:entry + 7] = name.encode("ascii").ljust(7, b" ")
        image[entry + 7] = ord("$")
        info = SECTOR_SIZE + entry
        length = len(data)
        image[info + 4:info + 6] = (length & 0xFFFF).to_bytes(2, "little")
        image[info + 6] = (((length >> 16) & 3) << 4) | ((next_sector >> 8) & 3)
        image[info + 7] = next_sector & 0xFF
        start = next_sector * SECTOR_SIZE
        image[start:start + length] = data
        next_sector += required_sectors

    return bytes(image)


def build_templates(output_dir: Path = OUTPUT) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    _tokenized_loaders(output_dir)
    outputs = []
    for profile, (title, _) in PROFILES.items():
        loader_profile = "v2plus" if profile == "V2PLUS" else "v3raster"
        loader_data = (output_dir / "loaders" / loader_profile / "LOADER").read_bytes()
        image = build_ssd(title, [
            ("!BOOT", BOOT_FILE),
            ("LOADER", loader_data),
        ])
        target = output_dir / f"BBC-Master-{profile}.ssd"
        target.write_bytes(image)
        outputs.append(target)

    readme = """BBC MASTER 128 BASE DISKS

Both images are 80-track, single-sided DFS disks with the EXEC boot option.
Hold SHIFT and press BREAK to start the game loader. !BOOT selects BASIC,
sets PAGE=&0E00, clears the screen, and CHAINs the tokenized LOADER program.
This avoids displaying the BASIC source listing while preserving the loader's
game menu and error messages.

The V2PLUS image contains the V2+ loader. Add the selected runtime as DAADRUN
and a game part as matching <stem>DB and <stem>GR files in the DFS root.
V2+ requires a non-empty GR file because the BDG package carries the font.

The V3 image contains the V3 raster loader. Add the raster DAADRUN, <stem>DB,
and the required 2048-byte FONT. Optional per-game <stem>GR, <stem>FN, and
<stem>XM files are recognized. For a text-only runtime, replace the root
LOADER file with loaders/v3text/LOADER. The loaders/v2plus/LOADER and
loaders/v3raster/LOADER sidecars match the base images.

One valid game starts automatically. If the disk contains multiple game
databases, the loader presents an alphabetized numbered menu. Game files must
be in the root directory on drive 0. The templates intentionally contain no
interpreter binary, database, graphics package, message file, or font.

Each loaders/*/LOADER sidecar is a tokenized BASIC program suitable for
CHAIN "LOADER". The corresponding numbered BASIC sources remain in
src/master128/.
The DAAD Ready packaging step must copy the correct LOADER for the selected
runtime profile as well as the runtime and game assets.
"""
    (output_dir / "README.txt").write_text(readme, encoding="ascii")
    return outputs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    args = parser.parse_args()
    for path in build_templates(args.output_dir):
        print(f"Wrote {path} ({path.stat().st_size} bytes)")
    print(f"Read {args.output_dir / 'README.txt'} for boot and packaging notes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
