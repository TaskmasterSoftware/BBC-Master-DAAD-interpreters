"""Build emulator-only B+ 128 smoke disks for V2+, V3 text, and V3 raster."""

from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.build_bplus128_base_disk import BOOT_FILE
from tools.build_master128_base_disks import build_ssd
from tools.build_master128_xmes_package import build_demo
from tools.daad_v3_raster_convert import build_mode1_pack
from tools.master128_graphics_time_test import build_database, build_graphics

OUTPUT = ROOT / "generated-artifacts" / "bplus128-smoke"
LOADER = ROOT / "generated-artifacts" / "bplus128-base-disk" / "LOADER"
FONT = ROOT / "attached_assets" / "0_AD8x8_1796108909879.CHR"


def bplus_ddb(payload: bytes) -> bytes:
    data = bytearray(payload)
    if len(data) < 3 or data[0] not in (1, 2, 3):
        raise ValueError("smoke DDB has an invalid header")
    data[1] = (9 << 4) | (data[1] & 0x0F)
    data[2] = 2
    return bytes(data)


def prepend_raster_picture_action(payload: bytes) -> bytes:
    data = bytearray(payload)
    pointer_table = int.from_bytes(data[10:12], "little") - 0x8400
    if not 0 <= pointer_table < len(data) - 1:
        raise ValueError("smoke DDB has an invalid process table")
    process_entry = int.from_bytes(data[pointer_table:pointer_table + 2], "little") - 0x8400
    action_script = int.from_bytes(data[process_entry + 2:process_entry + 4], "little") - 0x8400
    if not 0 <= action_script < len(data):
        raise ValueError("smoke DDB has an invalid Process-0 action script")
    data[action_script:action_script] = bytes((84, 0, 28, 0))
    data[10:12] = (0x8400 + pointer_table + 4).to_bytes(2, "little")
    data[pointer_table + 4:pointer_table + 6] = (0x8400 + process_entry + 4).to_bytes(2, "little")
    data[32:34] = (int.from_bytes(data[32:34], "little") + 4).to_bytes(2, "little")
    return bytes(data)


def build_smoke_disks(output_dir: Path = OUTPUT) -> tuple[Path, ...]:
    if not LOADER.is_file():
        raise FileNotFoundError("build the B+ base disk first to tokenize its loader")
    loader = LOADER.read_bytes()
    output_dir.mkdir(parents=True, exist_ok=True)

    v2_db = bplus_ddb(build_database("english"))
    v2_graphics = build_graphics()
    v2_disk = output_dir / "Bplus-V2plus-smoke.ssd"
    v2_disk.write_bytes(build_ssd("B+ V2 SMOKE", [
        ("!BOOT", BOOT_FILE), ("LOADER", loader), ("DAADRUN", (
            ROOT / "generated-artifacts/bplus128_interpreter_english.bin"
        ).read_bytes()), ("DAADLOW", (
            ROOT / "generated-artifacts/bplus128_interpreter_english_lowram.bin"
        ).read_bytes()), ("DAADENT", (
            ROOT / "generated-artifacts/bplus128_interpreter_english_entry.bin"
        ).read_bytes()), ("GTIMEDB", v2_db), ("GTIMEGR", v2_graphics),
    ]))

    v3_db, xmessages, _ = build_demo()
    v3_db = bplus_ddb(v3_db)
    v3_raster_db = prepend_raster_picture_action(v3_db)
    pixels = tuple(
        (255, 255, 0) if ((x // 8 + y // 8) & 1) else (0, 0, 255)
        for y in range(32) for x in range(64)
    )
    raster, _ = build_mode1_pack(64, 32, pixels, picture_id=0)
    font = FONT.read_bytes()
    if len(font) != 2048:
        raise ValueError("smoke font must be exactly 2,048 bytes")

    v3text_files = [
        ("!BOOT", BOOT_FILE), ("LOADER", loader),
        ("DAADRUN", (ROOT / "generated-artifacts/bplus128_interpreter_v3text_english.bin").read_bytes()),
        ("DAADLOW", (ROOT / "generated-artifacts/bplus128_interpreter_v3text_english_lowram.bin").read_bytes()),
        ("DAADENT", (ROOT / "generated-artifacts/bplus128_interpreter_v3text_english_entry.bin").read_bytes()),
        ("CHECKDB", v3_db), ("CHECKXM", xmessages), ("FONT", font),
    ]
    v3text_disk = output_dir / "Bplus-V3text-smoke.ssd"
    v3text_disk.write_bytes(build_ssd("B+ V3 TEXT", v3text_files))

    v3raster_files = [
        ("!BOOT", BOOT_FILE), ("LOADER", loader),
        ("DAADRUN", (ROOT / "generated-artifacts/bplus128_interpreter_v3raster_english.bin").read_bytes()),
        ("DAADLOW", (ROOT / "generated-artifacts/bplus128_interpreter_v3raster_english_lowram.bin").read_bytes()),
        ("DAADENT", (ROOT / "generated-artifacts/bplus128_interpreter_v3raster_english_entry.bin").read_bytes()),
        ("CHECKDB", v3_raster_db), ("CHECKGR", raster), ("CHECKXM", xmessages), ("FONT", font),
    ]
    v3raster_disk = output_dir / "Bplus-V3raster-smoke.ssd"
    v3raster_disk.write_bytes(build_ssd("B+ V3 RASTER", v3raster_files))

    (output_dir / "README.txt").write_text(
        """BBC B+ 128 EMULATOR SMOKE DISKS

These generated disks exercise the source B+ BASIC loader and language
interpreters in BeebEm's BBC B+ model with sideways RAM enabled in slots 4-7.
They are emulator fixtures, not product data or physical-machine evidence.

Boot each image with SHIFT+BREAK. Select profile 1 for V2+ and 3 for both V3
disks. The V2+ disk runs a short window/text/BDG picture sequence. The V3
disks load an external font and XMessages; the raster disk also renders one
small MODE 1 picture. Enter GO when prompted and check for XMES TEST PASSED.
""",
        encoding="ascii",
    )
    return v2_disk, v3text_disk, v3raster_disk


if __name__ == "__main__":
    for disk in build_smoke_disks():
        print(f"Wrote {disk} ({disk.stat().st_size} bytes)")
