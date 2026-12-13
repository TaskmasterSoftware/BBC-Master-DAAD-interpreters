"""Build a blank DFS disk template for the BBC B+ 128 DAAD loader."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.build_master128_base_disks import build_ssd

OUTPUT = ROOT / "generated-artifacts" / "bplus128-base-disk"
BOOT_FILE = b'*BASIC\rPAGE=&3000\rMODE 7:CLS\rCHAIN "LOADER"\r'


def build_template(output_dir: Path = OUTPUT) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "node",
            str(ROOT / "tools" / "tokenize_bplus128_loader.mjs"),
            str(output_dir),
        ],
        cwd=ROOT,
        check=True,
    )
    loader = (output_dir / "LOADER").read_bytes()
    image = build_ssd("B+ 128 DAAD", [("!BOOT", BOOT_FILE), ("LOADER", loader)])
    target = output_dir / "BBC-Bplus-128-DAAD.ssd"
    target.write_bytes(image)
    (output_dir / "README.txt").write_text(
        """BBC B+ 128 DAAD BASE DISK

This is an 80-track, single-sided DFS image with the EXEC boot option. Hold
SHIFT and press BREAK to start the BASIC II loader. It supports V2+, V3 text,
and V3 raster packages. Copy the matching DAADRUN, DAADLOW, DAADENT, and game
assets into the root directory before starting.

The loader reserves one available sideways RAM bank for the 16K interpreter.
The other free banks hold DDB, BDG, raster, and message assets (up to 48 KiB
when all four SWR slots are free). It reads/writes those banks through the
normal ROMSEL window and verifies each write. The loader uses MODE 7 and
PAGE=&3000 so its BASIC program stays clear of runtime memory. The 2048-byte V3 font occupies
&2400-&2BFF; runtime support is loaded to &2100 and entry stubs to &0E00.
MODE 1 screen RAM remains at &3000-&7FFF.

V3 raster pictures in MODE 1 are supported. The B+ loader/runtime reports and
rejects MODE 2 split pictures because this machine does not provide the
Master's User VIA raster timer path. Asset formats are unchanged.

DFS names are limited to seven characters: DAADRUN, DAADLOW, DAADENT, FONT,
and the game's <stem>DB, <stem>GR, <stem>XM, or <stem>FN files. The runtime
binary and two support images must come from the same B+ profile build.
""",
        encoding="ascii",
    )
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    args = parser.parse_args()
    target = build_template(args.output_dir)
    print(f"Wrote {target} ({target.stat().st_size} bytes)")
    print(f"Read {args.output_dir / 'README.txt'} for loader and asset notes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
