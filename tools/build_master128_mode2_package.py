"""Build the paired English/Spanish MODE 2, FONT, XMES and mode-switch test."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import subprocess
import zipfile
import zlib

from tools.build_master128_xmes_package import FONT
from tools.daad_xmes import build_xmessages, tokens_from_ddb
from tools.daad_v3_raster_convert import ULA_RGB, DEFAULT_PALETTE, build_raster_pictures
from tools.master128_memory import plan_assets
from tools.master128_native_smoke import build_smoke_ddb
from tools.master128_raster_load_fixture import disc_image

ROOT = Path(__file__).resolve().parents[1]
UPPER_PALETTE = (0, 7, 0, 0, 0, 0, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7)


def png(width, height, colours):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(
            ">I", zlib.crc32(kind + data))
    pixels = bytes(channel for colour in colours for channel in ULA_RGB[colour])
    rows = b"".join(b"\0" + pixels[y * width * 3:(y + 1) * width * 3] for y in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def assets():
    # High logical pens are deliberate: red..cyan use slots 9..14, not 1..6.
    bars = (7, 1, 2, 3, 4, 5, 6, 0)
    upper = tuple(7 if y == 0 else 3 if y >= 94 else bars[x // 20]
                  for y in range(96) for x in range(160))
    lower = tuple(4 if y // 16 % 2 == 0 else 7 for y in range(256) for _ in range(320))
    graphics, _ = build_raster_pictures([
        (0, 320, 256, tuple(ULA_RGB[c] for c in lower), DEFAULT_PALETTE, 1),
        (1, 160, 96, tuple(ULA_RGB[c] for c in upper), UPPER_PALETTE, 2),
    ])
    data = bytearray(build_smoke_ddb())
    data[0] = 3
    first, records = build_xmessages({"heading": "BBC V3 MODE 2: EIGHT COLOURS\n"},
                                     tokens_from_ddb(bytes(data)))
    text, more = build_xmessages({
        f"scroll{i}": (f"XMES RAM BANK: SCROLLING GROUP {i}\n" * 10)
        for i in range(4)
    } | {"passed": "MODE 1 RESTORED. MODE 2 TEST PASSED.\n"}, tokens_from_ddb(bytes(data)))
    messages = first + b"\xf5" * (0x4100 - len(first)) + text
    for record in more:
        record["offset"] += 0x4100
        record["low"], record["high"] = record["offset"] & 255, record["offset"] >> 8
    records += more
    script = bytearray((
        78, 0, 82, 0, 0, 107, 12, 40, 87, 2, 15, 84, 1, 28, 0,
        78, 1, 82, 13, 0, 107, 19, 40, 81, 2, 66, 3, 65, 0,
    ))
    for record in records[:-1]:
        script.extend((120, record["low"], record["high"]))
    script.extend((35, 255, 35, 255, 87, 0, 15,
                   78, 0, 82, 0, 0, 107, 32, 40, 84, 0, 28, 0, 78, 1))
    record = records[-1]
    script.extend((120, record["low"], record["high"], 51, 90, 1, 22, 255))
    script_start = len(data)
    data.extend(script)
    entry_start = len(data)
    data.extend(b"\xff\xff" + (0x8400 + script_start).to_bytes(2, "little") + b"\0")
    data[7] = 1
    data[10:12] = (0x8400 + len(data)).to_bytes(2, "little")
    data.extend((0x8400 + entry_start).to_bytes(2, "little"))
    data.extend(b"\xff" * (30000 - len(data)))
    data[32:34] = (0x8400 + len(data)).to_bytes(2, "little")
    return {
        "M2DB": bytes(data), "M2GR": graphics, "M2XM": messages, "FONT": FONT.read_bytes(),
        "expected-upper.bin": bytes(upper),
        "mode2.png": png(160, 96, upper), "mode1.png": png(320, 256, lower),
    }


README = """BBC MASTER V3 MODE 2 TEST

ACCEPTED WITH A KNOWN SPLIT-BOUNDARY LIMITATION.
Repeated emulator frame checks still detect palette bleed into scrolling text
near the split. This is documented and accepted, not a verified clean boundary.
The on-screen PASSED message verifies game flow, not split-screen cleanliness.

Choose the English or Spanish folder and mount test.ssd in a Master emulator.
Type *EXEC LOADER, then RUN. At the game-name prompt enter M2.

The test runs automatically:
- Eight-colour MODE 2 bars occupy all 96 picture rows. The first row is white;
  both bottom rows (94 and 95) are yellow and must remain visible.
- A blank eight-pixel separator follows. Blue MODE 1 text begins at row 13.
- Forty XMES lines scroll below the picture, including another RAM bank.
- After about five seconds idle, GFX returns to full MODE 1 and draws blue/white
  horizontal bands. MODE 2 TEST PASSED is printed before returning to BASIC.

This uses the unmodified production loader and interpreter. The 30,000-byte
DDB is deliberately padded to represent a typical game part. The graphics
cross a sideways-RAM boundary; XMES uses padding to exercise later RAM.
Do not confuse this test padding with the size of normal pictures/messages.

GFX 2 15 selects MODE 2 pictures; GFX 0 15 selects MODE 1. Window 0 is never
automatically moved/resized. In the split use Window 0 at row 0, column 0,
height 12, width 40; use a separate text window starting at row 13.
The split reserves User VIA Timer 1, not the MOS System VIA clock.
MODE 2 palettes have 16 logical entries selected from eight solid colours;
the four MODE 1 text colours are independent.

The sources folder includes PNGs, the converter and the B3R1 format guide.
The mode2 PNG is 160x96. One command to reproduce the mixed pack is:
python -m tools.daad_v3_raster_convert M2GR --picture 0=mode1.png \\
  --picture 1=mode2.png --picture-mode 1=2 \\
  --picture-palette 1=0,7,0,0,0,0,0,0,0,1,2,3,4,5,6,7
Run from a folder containing the included tools package.
"""


def build(directory: Path):
    subprocess.run(["make", "-C", str(ROOT / "src/master128"), "v3raster-profiles"],
                   check=True, stdout=subprocess.DEVNULL)
    contents = assets()
    for language in ("english", "spanish"):
        target = directory / language
        target.mkdir(parents=True, exist_ok=True)
        loader = (ROOT / "src/master128/master128_v3_raster_loader.bas").read_text()
        files = {name: contents[name] for name in ("M2DB", "M2GR", "M2XM", "FONT")}
        files["LOADER"] = ("\r".join(line.lstrip() for line in loader.splitlines()) + "\r").encode()
        runtime = ROOT / f"generated-artifacts/master128_interpreter_v3raster_{language}.bin"
        files["DAADRUN"] = runtime.read_bytes()
        for name, content in files.items():
            (target / name).write_bytes(content)
        (target / "LOADER.bas").write_text(loader)
        (target / "runner.lbl").write_bytes(runtime.with_suffix(".lbl").read_bytes())
        (target / "bundle.ssd").write_bytes(disc_image(files))
        (target / "expected-upper.bin").write_bytes(contents["expected-upper.bin"])
    layout = plan_assets(len(contents["M2DB"]), len(contents["M2GR"]), (4, 5, 6, 7),
                         graphics_after_ddb=True, xmessages_size=len(contents["M2XM"]))
    (directory / "ram.json").write_text(json.dumps({
        "ddb": len(contents["M2DB"]), "graphics": len(contents["M2GR"]),
        "xmessages": len(contents["M2XM"]), "free_bytes": layout.free_bytes,
    }, indent=2) + "\n")
    (directory / "README.txt").write_text(README)


def package(directory: Path, output: Path):
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in ("README.txt", "ram.json"):
            archive.write(directory / name, name)
        for language in ("english", "spanish"):
            for name in ("LOADER", "DAADRUN", "M2DB", "M2GR", "M2XM", "FONT", "LOADER.bas"):
                archive.write(directory / language / name, f"{language}/{name}")
            archive.write(directory / language / "bundle.ssd", f"{language}/test.ssd")
        for name, value in assets().items():
            if name.endswith(".png"):
                archive.writestr("sources/" + name, value)
        archive.writestr("sources/tools/__init__.py", "")
        for name in ("daad_v3_raster_convert.py", "daad_v3_raster.py"):
            archive.write(ROOT / "tools" / name, "sources/tools/" + name)
        archive.write(ROOT / "docs/daad-v3-bbc-raster-format-v1.md", "sources/B3R1-format.md")
        for name in ("daad-v3-bbc-raster-format-v1.md", "master128-v3-mode2.md",
                     "master128-v3-split-emulator-check.md"):
            archive.write(ROOT / "docs" / name, "sources/" + name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "generated-artifacts/mode2-test")
    parser.add_argument("--output", type=Path, default=ROOT / "generated-artifacts/master128-v3-mode2-test.zip")
    args = parser.parse_args()
    build(args.directory)
    package(args.directory, args.output)
    print(args.output)
