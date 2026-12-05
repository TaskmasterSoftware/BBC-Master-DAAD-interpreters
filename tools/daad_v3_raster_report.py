"""Print reproducible B3R1 sizes for simple and detailed MODE 1 sample scenes."""

from __future__ import annotations

import argparse
import json
import struct
import zlib
from pathlib import Path

from tools.daad_v3_raster import ENTRY_SIZE, HEADER_SIZE, RasterPack, validate_bytes
from tools.daad_v3_raster_convert import (
    DEFAULT_PALETTE,
    ULA_RGB,
    build_mode1_pack,
)
from tools.master128_memory import (
    BANK_SIZE,
    MAX_RESOURCE_SIZE,
    plan_assets,
    usable_banks,
)


WIDTH = 320
HEIGHT = 256


def _palette_usage(raw: bytes, pack: RasterPack) -> dict[str, object]:
    """Count actual stored blocks, not merely equal palette contents."""
    by_mode = {}
    for mode in (1, 2):
        offsets = []
        for index, picture in enumerate(pack.pictures):
            if picture.mode == mode:
                offsets.append(struct.unpack_from(
                    "<H", raw, HEADER_SIZE + index * ENTRY_SIZE + 6,
                )[0])
        block_bytes = 4 if mode == 1 else 16
        references = len(offsets)
        distinct_blocks = len(set(offsets))
        by_mode[str(mode)] = {
            "references": references,
            "distinct_blocks": distinct_blocks,
            "bytes_without_sharing": references * block_bytes,
            "stored_bytes": distinct_blocks * block_bytes,
            "saved_bytes": (references - distinct_blocks) * block_bytes,
        }
    totals = {
        key: sum(counts[key] for counts in by_mode.values())
        for key in by_mode["1"]
    }
    return {**totals, "by_mode": by_mode}


def _ddb_size(value: int | str | Path) -> int:
    """Accept a DDB byte count or read its size from a file."""
    if isinstance(value, bool):
        raise ValueError("DDB size must be a non-negative integer or a file path")
    if isinstance(value, int):
        size = value
    elif isinstance(value, Path) or Path(value).is_file():
        size = Path(value).stat().st_size
    else:
        text = str(value)
        try:
            size = int(text, 0)
        except ValueError:
            try:
                size = int(text, 10)
            except ValueError:
                size = Path(value).stat().st_size
    if size < 0:
        raise ValueError("DDB size must not be negative")
    return size


def make_asset_report(
    ddb: int | str | Path,
    graphics_path: str | Path,
    *,
    ram_mask: int,
    pseudo_data_mask: int = 0,
    language_rom: int | None = None,
    occupied_mask: int = 0,
) -> dict[str, object]:
    """Report whether a DDB and validated B3R1 pack fit the Master RAM map."""
    ddb_bytes = _ddb_size(ddb)
    graphics_bytes = Path(graphics_path).read_bytes()
    pack = validate_bytes(graphics_bytes)
    graphics_size = pack.file_size
    banks = usable_banks(
        ram_mask=ram_mask,
        pseudo_data_mask=pseudo_data_mask,
        language_rom=language_rom,
        occupied_mask=occupied_mask,
    )
    combined_bytes = ddb_bytes + graphics_size
    bank_capacity = len(banks) * BANK_SIZE
    capacity = min(MAX_RESOURCE_SIZE, bank_capacity)
    fits = combined_bytes <= capacity

    # Use the same allocator as the loader's memory-layout checks for fitting
    # bundles, rather than inferring fit from the byte total alone.
    report: dict[str, object] = {
        "ddb_bytes": ddb_bytes,
        "graphics_bytes": graphics_size,
        "palette_usage": _palette_usage(graphics_bytes, pack),
        "combined_bytes": combined_bytes,
        "map_capacity_bytes": MAX_RESOURCE_SIZE,
        "bank_capacity_bytes": bank_capacity,
        "capacity_bytes": capacity,
        "spare_bytes": max(0, capacity - combined_bytes),
        "excess_bytes": max(0, combined_bytes - capacity),
        "banks": list(banks),
        "fits": fits,
    }
    if fits:
        asset_map = plan_assets(
            ddb_bytes, graphics_size, banks, graphics_after_ddb=True,
        )
        # Physical bank space differs from the 16-bit map budget by one byte
        # when all four banks are available. Keep spare_bytes map-limited.
        report["bank_spare_bytes"] = asset_map.free_bytes
        report["free_ranges"] = [
            {
                "bank": gap.bank,
                "bank_offset": gap.bank_offset,
                "bank_address": gap.bank_address,
                "length": gap.length,
            }
            for gap in asset_map.free_ranges
        ]
        report["asset_extents"] = {
            asset: [
                {
                    "file_offset": extent.file_offset,
                    "bank": extent.bank,
                    "bank_offset": extent.bank_offset,
                    "bank_address": extent.bank_address,
                    "length": extent.length,
                }
                for extent in extents
            ]
            for asset, extents in (
                ("ddb", asset_map.ddb),
                ("graphics", asset_map.graphics),
            )
        }

    return report


def _parse_mask(value: str) -> int:
    try:
        return int(value, 0)
    except ValueError as error:
        raise argparse.ArgumentTypeError(
            "mask must be an integer such as 15 or 0x0f"
        ) from error


def _png_chunk(chunk_type: bytes, payload: bytes) -> bytes:
    body = chunk_type + payload
    return (len(payload).to_bytes(4, "big") + body
            + (zlib.crc32(body) & 0xFFFFFFFF).to_bytes(4, "big"))


def _png_source_bytes(pixels: tuple[tuple[int, int, int], ...]) -> int:
    scanlines = bytearray()
    for y in range(HEIGHT):
        scanlines.append(0)
        for red, green, blue in pixels[y * WIDTH:(y + 1) * WIDTH]:
            scanlines.extend((red, green, blue))
    header = struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 2, 0, 0, 0)
    return len(
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", zlib.compress(scanlines))
        + _png_chunk(b"IEND", b"")
    )


def repetitive_scene() -> tuple[tuple[int, int, int], ...]:
    """A large-area landscape with a sun, ridge, and striped water."""
    image = [1] * (WIDTH * HEIGHT)
    for y in range(145, HEIGHT):
        for x in range(WIDTH):
            image[y * WIDTH + x] = 2 if ((x // 32) % 2 == 0) else 0
    for y in range(108, 160):
        for x in range(WIDTH):
            ridge = 133 + (x // 32 % 4) * 6 + (x % 32) // 8
            if y >= ridge:
                image[y * WIDTH + x] = 0
    for y in range(32, 76):
        for x in range(32, WIDTH - 32):
            if (x - 252) ** 2 + (y - 53) ** 2 <= 22 ** 2:
                image[y * WIDTH + x] = 3
    return tuple(ULA_RGB[DEFAULT_PALETTE[pen]] for pen in image)


def detailed_scene() -> tuple[tuple[int, int, int], ...]:
    """A four-colour stone interior with tiled floor and high-frequency detail."""
    image = [0] * (WIDTH * HEIGHT)
    for y in range(HEIGHT):
        for x in range(WIDTH):
            if y < 176:
                # Brick courses with alternating block lengths and dark mortar.
                row = y // 16
                offset = (row % 2) * 13
                seam = ((x + offset) % 34 == 0) or y % 16 == 0
                pen = 0 if seam else (1 + ((x // 17 + row) % 3))
                # Fine stone flecks make most rows resistant to run compression.
                if not seam and ((x * 17 + y * 29 + x * y) % 41 == 0):
                    pen = (pen + 1) % 4
            else:
                tile_x = (x + (y // 8 % 2) * 10) % 20
                tile_y = y % 8
                seam = tile_x < 2 or tile_y < 2
                pen = 0 if seam else (1 + ((x // 20 + y // 8) % 3))
                if not seam and ((x * 11 + y * 7) % 19 == 0):
                    pen = 3
            image[y * WIDTH + x] = pen
    return tuple(ULA_RGB[DEFAULT_PALETTE[pen]] for pen in image)


def make_report() -> list[dict[str, object]]:
    rows = []
    for name, pixels in (
        ("Repetitive landscape", repetitive_scene()),
        ("Detailed stone interior", detailed_scene()),
    ):
        packed, screen = build_mode1_pack(WIDTH, HEIGHT, pixels, picture_id=7)
        pack = validate_bytes(packed)
        decoded = pack.picture(7)
        assert decoded is not None
        assert b"".join(decoded.rows) == screen
        rows.append({
            "scene": name,
            "source_bytes": _png_source_bytes(pixels),
            "packed_bytes": len(packed),
            "uncompressed_screen_size": len(screen),
            "saved_bytes": len(screen) - len(packed),
            "palette_usage": _palette_usage(packed, pack),
        })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Report B3R1 picture sizes or check combined Master RAM fit."
    )
    parser.add_argument(
        "ddb",
        nargs="?",
        help="DDB byte size or path to the DDB file",
    )
    parser.add_argument(
        "graphics",
        nargs="?",
        help="path to a B3R1 graphics pack",
    )
    parser.add_argument(
        "--ram-mask",
        type=_parse_mask,
        help="OSBYTE &44 RAM mask (integer or 0x-prefixed)",
    )
    parser.add_argument(
        "--pseudo-data-mask",
        type=_parse_mask,
        default=0,
        help="OSBYTE &45 pseudo-data mask (default: 0)",
    )
    parser.add_argument(
        "--language-rom",
        type=_parse_mask,
        help="current language ROM number, if known",
    )
    parser.add_argument(
        "--occupied-mask",
        type=_parse_mask,
        default=0,
        help="operator mask for banks occupied by live software (default: 0)",
    )
    args = parser.parse_args()

    if args.ddb is None and args.graphics is None and args.ram_mask is None:
        print(json.dumps(make_report(), indent=2))
        return
    if args.ddb is None or args.graphics is None or args.ram_mask is None:
        parser.error(
            "asset checks require a DDB size or path, a B3R1 pack, and --ram-mask"
        )
    print(json.dumps(make_asset_report(
        args.ddb,
        args.graphics,
        ram_mask=args.ram_mask,
        pseudo_data_mask=args.pseudo_data_mask,
        language_rom=args.language_rom,
        occupied_mask=args.occupied_mask,
    ), indent=2))


if __name__ == "__main__":
    main()
