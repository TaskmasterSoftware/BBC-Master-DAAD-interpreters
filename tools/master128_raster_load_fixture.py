"""Build and verify a deterministic multi-bank bundle for a real BASIC/MOS load.

The optional jsbeeb driver runs the unmodified production loader (apart from its
documented liveMask configuration). Verification here never calls plan_assets:
expected extents come from the public JSON report, observations from machine RAM.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path
import struct

from tools.daad_v3_raster_convert import DEFAULT_PALETTE, ULA_RGB, build_mode1_pack
from tools.daad_v3_raster_report import make_asset_report
from tools.master128_native_smoke import build_smoke_ddb


ROOT = Path(__file__).resolve().parents[1]
LOADER = ROOT / "src/master128/master128_v3_raster_loader.bas"
FONT = ROOT / "attached_assets/0_AD8x8_1796108909879.CHR"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def disc_image(files: dict[str, bytes]) -> bytes:
    """Make an 80-track single-sided DFS image with ordinary $. files."""
    image = bytearray(800 * 256)
    image[:8] = b"RAMCHECK"
    image[0x105] = len(files) * 8
    image[0x106:0x108] = bytes((3, 32))  # 800 sectors, boot option 0.
    sector = 2
    for index, (name, data) in enumerate(files.items(), 1):
        if not 1 <= len(name) <= 7 or sector + (len(data) + 255) // 256 > 800:
            raise ValueError("invalid DFS fixture file")
        entry = index * 8
        image[entry:entry + 8] = name.ljust(7).encode("ascii") + b"$"
        length = len(data)
        struct.pack_into("<HHH", image, 0x100 + entry, 0, 0, length & 0xFFFF)
        image[0x106 + entry] = ((length >> 16) << 4) | (sector >> 8)
        image[0x107 + entry] = sector & 255
        start = sector * 256
        image[start:start + length] = data
        sector += (length + 255) // 256
    return bytes(image)


def build_fixture(directory: Path, runner: Path, occupied_mask: int = 0) -> dict:
    directory.mkdir(parents=True, exist_ok=True)
    # Padding is deterministic, non-uniform, and deliberately crosses bank 4.
    # The native smoke DDB remains at the start; execution stops at engine entry.
    ddb = build_smoke_ddb()
    ddb += bytes((i * 73 + i // 251) & 255 for i in range(20_000 - len(ddb)))
    # Distinct native screen bytes force a graphics crossing as well.
    state = 1
    pixels = []
    for _ in range(320 * 256):
        state = (1664525 * state + 1013904223) & 0xFFFFFFFF
        pixels.append(ULA_RGB[DEFAULT_PALETTE[state >> 30]])
    graphics, _ = build_mode1_pack(320, 256, tuple(pixels), picture_id=7)
    files = {"CHECKDB": ddb, "CHECKGR": graphics,
             "FONT": FONT.read_bytes(), "DAADRUN": runner.read_bytes()}
    for name, data in files.items():
        (directory / name).write_bytes(data)
    (directory / "bundle.ssd").write_bytes(disc_image(files))
    source = LOADER.read_text()
    source = source.replace("30 liveMask%=0", f"30 liveMask%={occupied_mask}", 1)
    (directory / "LOADER.bas").write_text(source)
    report = make_asset_report(
        directory / "CHECKDB", directory / "CHECKGR",
        ram_mask=15, language_rom=12, occupied_mask=occupied_mask,
    )
    if not report["fits"]:
        raise ValueError("fixture does not fit")
    (directory / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    manifest = {
        "occupied_mask": occupied_mask,
        "files": {name: {"length": len(data), "sha256": sha256(data)}
                  for name, data in files.items()},
        "loader_sha256": sha256(source.encode()),
    }
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def verify_capture(directory: Path, capture: dict) -> dict:
    """Check map records and every bank byte, including unused/excluded space."""
    report = json.loads((directory / "report.json").read_text())
    manifest = json.loads((directory / "manifest.json").read_text())
    for name, metadata in manifest["files"].items():
        data = (directory / name).read_bytes()
        if len(data) != metadata["length"] or sha256(data) != metadata["sha256"]:
            raise ValueError(f"fixture changed: {name}")
    if capture["loader_sha256"] != manifest["loader_sha256"]:
        raise ValueError("capture used a different loader")
    mapping = bytes.fromhex(capture["map_hex"])
    if len(mapping) != 61:
        raise ValueError("incomplete map capture")
    expected_records = []
    expected_banks = {bank: bytearray([0xA5]) * 16384 for bank in range(4, 8)}
    for asset, name, base in (("ddb", "CHECKDB", 0),
                              ("graphics", "CHECKGR", report["ddb_bytes"])):
        payload = (directory / name).read_bytes()
        for extent in report["asset_extents"][asset]:
            offset, length = extent["bank_offset"], extent["length"]
            start = extent["file_offset"]
            if extent["bank_address"] != 0x8000 + offset:
                raise ValueError("report bank address disagrees with offset")
            expected_records.append((base + start, extent["bank"], offset, length))
            expected_banks[extent["bank"]][offset:offset + length] = payload[start:start + length]
    if mapping[0] != len(expected_records):
        raise ValueError("loader extent count differs from report")
    if int.from_bytes(mapping[1:3], "little") != report["ddb_bytes"]:
        raise ValueError("loader DDB size differs from report")
    observed = [struct.unpack_from("<HBHH", mapping, 3 + 7 * i)
                for i in range(mapping[0])]
    if observed != expected_records:
        raise ValueError(f"loader extents differ from report: {observed}")
    if int.from_bytes(mapping[3 + 7 * mapping[0]:5 + 7 * mapping[0]], "little") != report["graphics_bytes"]:
        raise ValueError("loader graphics size differs from report")
    for bank, expected in expected_banks.items():
        actual = base64.b64decode(capture["banks_base64"][str(bank)], validate=True)
        if actual != expected:
            raise ValueError(f"bank {bank} bytes differ from report placement")
    if capture["font_sha256"] != manifest["files"]["FONT"]["sha256"]:
        raise ValueError("FONT was not loaded intact")
    if capture["runner_sha256"] != manifest["files"]["DAADRUN"]["sha256"]:
        raise ValueError("DAADRUN was not loaded intact")
    return {"status": "pass", "extents": [list(record) for record in observed],
            "bytes_compared": 65536, "report": report, "bundle": manifest,
            "emulator": capture["emulator"], "transcript": capture["transcript"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build")
    build.add_argument("directory", type=Path)
    build.add_argument("--runner", type=Path, required=True)
    build.add_argument("--occupied-mask", type=int, default=0)
    verify = sub.add_parser("verify")
    verify.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.command == "build":
        result = build_fixture(args.directory, args.runner, args.occupied_mask)
    else:
        capture = json.loads((args.directory / "capture.json").read_text())
        result = verify_capture(args.directory, capture)
        (args.directory / "verified.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
