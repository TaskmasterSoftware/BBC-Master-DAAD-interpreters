"""B3R1 structural and scanline validation tests."""

from pathlib import Path
import json
import re
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

from tests.test_master128_asset_loader import V3_TEXT_LOADER, assemble_launch
from tests.test_master128_interpreter import run_interpreter
from tests.test_master128_process_loop import entry, process_ddb
from tools.master128_native_smoke import build_smoke_ddb
from tools.daad_v3_raster import RasterPackError, decode_row, validate_bytes
from tools.daad_v3_raster_convert import (
    DEFAULT_PALETTE,
    ULA_RGB,
    RasterConvertError,
    convert_png,
    convert_pngs,
    build_mode1_pictures,
)
from tools.daad_v3_raster_report import make_asset_report, make_report


ROOT = Path(__file__).resolve().parents[1]
RASTER_LOADER = ROOT / "src/master128/master128_v3_raster_loader.bas"
FONT = (ROOT / "attached_assets" / "0_AD8x8_1796108909879.CHR").read_bytes()


def fixture_bytes() -> bytes:
    text = (ROOT / "docs/fixtures/daad-v3-raster-8x2.hex").read_text()
    return bytes.fromhex(" ".join(
        line.split("#", 1)[0] for line in text.splitlines()
    ))


def png_chunk(chunk_type: bytes, payload: bytes) -> bytes:
    body = chunk_type + payload
    return (len(payload).to_bytes(4, "big") + body
            + (zlib.crc32(body) & 0xFFFFFFFF).to_bytes(4, "big"))


def rgb_png(
    width: int,
    height: int,
    pens: list[int],
    palette: tuple[int, ...] = DEFAULT_PALETTE,
) -> bytes:
    colours = [ULA_RGB[colour] for colour in palette]
    rows = []
    for y in range(height):
        row = bytearray()
        for pen in pens[y * width:(y + 1) * width]:
            row.extend(colours[pen])
        rows.append(b"\0" + bytes(row))
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", header)
            + png_chunk(b"IDAT", zlib.compress(b"".join(rows)))
            + png_chunk(b"IEND", b""))


def mode2_pack() -> bytes:
    data = bytearray(52)
    data[:4] = b"B3R1"
    data[4] = 1
    data[6:8] = (1).to_bytes(2, "little")
    data[8:10] = (16).to_bytes(2, "little")
    data[10:12] = len(data).to_bytes(2, "little")
    data[16:18] = bytes((1, 2))
    data[18:20] = (2).to_bytes(2, "little")
    data[20:22] = (1).to_bytes(2, "little")
    data[22:24] = (32).to_bytes(2, "little")
    data[24:26] = (48).to_bytes(2, "little")
    data[26:28] = (4).to_bytes(2, "little")
    data[32:48] = bytes(16)
    data[48:52] = b"\x02\x00\x00\xaa"
    return bytes(data)


def two_picture_pack(shared_palette: bool = False) -> bytes:
    data = bytearray(69)
    data[:4] = b"B3R1"
    data[4] = 1
    data[6:8] = (2).to_bytes(2, "little")
    data[8:10] = (16).to_bytes(2, "little")
    data[10:12] = len(data).to_bytes(2, "little")
    first = bytes((7, 1)) + (8).to_bytes(2, "little") + (2).to_bytes(2, "little")
    first += (48).to_bytes(2, "little") + (52).to_bytes(2, "little")
    first += (9).to_bytes(2, "little") + bytes(4)
    second_palette = 48 if shared_palette else 61
    second = bytes((8, 1)) + (4).to_bytes(2, "little") + (1).to_bytes(2, "little")
    second += second_palette.to_bytes(2, "little") + (65).to_bytes(2, "little")
    second += (4).to_bytes(2, "little") + bytes(4)
    data[16:32] = first
    data[32:48] = second
    data[48:52] = bytes((0, 7, 3, 4))
    data[52:61] = b"\x02\x00\x81\x00\x03\x00\x01\x55\xaa"
    data[61:65] = bytes((0, 7, 3, 4))
    data[65:69] = b"\x02\x00\x00\xaa"
    return bytes(data)


def palette_extent_pack(modes: tuple[int, ...], offsets: tuple[int, ...]) -> bytes:
    """Zero palettes and separate valid rows for focused alias/overlap checks."""
    metadata_end = 16 + 16 * len(modes)
    rows_start = max(
        offset + (4 if mode == 1 else 16)
        for mode, offset in zip(modes, offsets)
    )
    data = bytearray(rows_start + 4 * len(modes))
    data[:4] = b"B3R1"
    data[4] = 1
    struct.pack_into("<HHH", data, 6, len(modes), 16, len(data))
    for index, (mode, offset) in enumerate(zip(modes, offsets)):
        assert offset >= metadata_end
        entry = 16 + 16 * index
        struct.pack_into(
            "<BBHHHHH", data, entry, index, mode,
            4 if mode == 1 else 2, 1, offset, rows_start + 4 * index, 4,
        )
        data[rows_start + 4 * index:rows_start + 4 * index + 4] = b"\x02\0\0\0"
    return bytes(data)


class B3R1Tests(unittest.TestCase):
    def test_converter_shares_exact_palettes_not_pixels_or_colour_sets(self) -> None:
        other_palette = (0, 3, 7, 4)  # Same colours, different logical mapping.
        pictures = (
            (9, 8, 2, (ULA_RGB[0],) * 16, DEFAULT_PALETTE),
            (2, 4, 1, (ULA_RGB[7],) * 4, DEFAULT_PALETTE),
            (4, 8, 1, (ULA_RGB[0], ULA_RGB[3]) * 4, other_palette),
            (7, 4, 1, (ULA_RGB[7],) * 4, DEFAULT_PALETTE),
        )
        packed, screen = build_mode1_pictures(pictures)
        decoded = validate_bytes(packed)
        offsets = [struct.unpack_from("<H", packed, 22 + 16 * i)[0] for i in range(4)]
        self.assertEqual(offsets[0], offsets[2])
        self.assertEqual(offsets[0], offsets[3])
        self.assertNotEqual(offsets[0], offsets[1])
        row_offsets = [
            struct.unpack_from("<H", packed, 24 + 16 * i)[0] for i in range(4)
        ]
        self.assertEqual(len(set(row_offsets)), 4)
        self.assertEqual([p.palette for p in decoded.pictures], [
            bytes(DEFAULT_PALETTE), bytes(other_palette),
            bytes(DEFAULT_PALETTE), bytes(DEFAULT_PALETTE),
        ])
        self.assertEqual([p.rows for p in decoded.pictures], [
            (b"\x0f",), (b"\x05\x05",), (b"\x0f",), (bytes(2), bytes(2)),
        ])
        self.assertEqual(screen, b"\x0f\x05\x05\x0f" + bytes(4))
        separate_size = 16 + 16 * len(pictures)
        for picture in pictures:
            single, _ = build_mode1_pictures((picture,))
            separate_size += len(single) - 32
        self.assertEqual(separate_size - len(packed), 8)

    def test_python_and_runtime_accept_exact_same_mode_palette_aliases(self) -> None:
        converted, _ = build_mode1_pictures((
            (7, 8, 2, (ULA_RGB[0],) * 16),
            (8, 4, 1, (ULA_RGB[7],) * 4),
        ))
        packs = (
            converted,
            two_picture_pack(shared_palette=True),
            palette_extent_pack((1, 1, 1), (64, 64, 64)),
            palette_extent_pack((2, 2), (48, 48)),
            palette_extent_pack((1, 2, 1), (64, 68, 64)),
        )
        for packed in packs:
            self.assertGreaterEqual(len(validate_bytes(packed).pictures), 2)
            for profile in ("english", "spanish"):
                with self.subTest(pack=packed, profile=profile):
                    output, *_ = run_interpreter(
                        build_smoke_ddb(), graphics=packed, keys=b"GO\r\x1b",
                        language_profile=profile, v3_raster=True,
                        native_memory={0x7800: FONT},
                    )
                    self.assertIn(b"> GO", output)
                    self.assertNotIn(b"BAD DDB DATA", output)

    def test_python_and_runtime_reject_all_non_palette_alias_overlaps(self) -> None:
        cases = {
            "partial palette": palette_extent_pack((1, 1), (48, 49)),
            "cross mode same start": palette_extent_pack((1, 2), (48, 48)),
            "cross mode contained": palette_extent_pack((2, 1), (48, 52)),
        }
        base = palette_extent_pack((1, 1), (48, 52))
        for name, field, value in (
            ("palette inside own rows", 22, 56),
            ("palette inside earlier rows", 38, 56),
            ("palette inside later rows", 22, 60),
            ("identical rows", 40, 56),
        ):
            mutated = bytearray(base)
            struct.pack_into("<H", mutated, field, value)
            cases[name] = bytes(mutated)
        # These streams each decode correctly but their four-byte extents overlap.
        partial_rows = bytearray(base)
        partial_rows[56:63] = b"\x02\0\0\x02\0\0\0"
        partial_rows[40:42] = (59).to_bytes(2, "little")
        cases["partial rows"] = bytes(partial_rows)
        for name, packed in cases.items():
            with self.subTest(name=name):
                with self.assertRaisesRegex(RasterPackError, "overlap"):
                    validate_bytes(packed)
                output, *_ = run_interpreter(
                    build_smoke_ddb(), graphics=packed, keys=b"",
                    language_profile="english", v3_raster=True,
                    native_memory={0x7800: FONT},
                )
                self.assertIn(b"BAD DDB DATA", output)

    def test_converter_matches_the_documented_8x2_fixture(self) -> None:
        pens = [0] * 8 + [0, 3, 0, 3, 3, 0, 3, 0]
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "fixture.png"
            source.write_bytes(rgb_png(8, 2, pens))
            packed, report = convert_png(source, picture_id=7)
            self.assertEqual(packed, fixture_bytes())
            self.assertEqual(report.source_bytes, source.stat().st_size)
            self.assertEqual(report.packed_bytes, 45)
            self.assertEqual(report.uncompressed_screen_size, 4)

    def test_converter_cli_reports_and_writes_valid_b3r1(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.png"
            output = Path(directory) / "picture.GR"
            source.write_bytes(rgb_png(8, 2, [0] * 16))
            completed = subprocess.run(
                [sys.executable, "-m", "tools.daad_v3_raster_convert",
                 str(source), str(output), "--picture-id", "9"],
                cwd=ROOT, capture_output=True, text=True, check=True,
            )
            report = json.loads(completed.stdout)
            parsed = validate_bytes(output.read_bytes())
            self.assertEqual(parsed.picture(9).rows, (bytes(2), bytes(2)))
            self.assertEqual(report["source_bytes"], source.stat().st_size)
            self.assertEqual(report["uncompressed_screen_size"], 4)
            self.assertEqual(report["packed_bytes"], output.stat().st_size)

    def test_converter_combines_pngs_in_sorted_id_order(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source_a = Path(directory) / "a.png"
            source_b = Path(directory) / "b.png"
            output = Path(directory) / "combined.GR"
            source_a.write_bytes(rgb_png(8, 2, [0] * 16))
            second_palette = (0, 2, 5, 7)
            source_b.write_bytes(rgb_png(
                8, 2, [0, 3] * 4 + [3, 0] * 4, second_palette,
            ))
            completed = subprocess.run(
                [
                    sys.executable, "-m", "tools.daad_v3_raster_convert",
                    str(output), "--picture", f"9={source_a}",
                    "--picture", f"2={source_b}", "--picture-palette",
                    "2=0,2,5,7",
                ],
                cwd=ROOT, capture_output=True, text=True, check=True,
            )
            report = json.loads(completed.stdout)
            parsed = validate_bytes(output.read_bytes())
            self.assertEqual(
                [picture.picture_id for picture in parsed.pictures], [2, 9],
            )
            self.assertEqual(parsed.picture(2).rows, (b"\x55\x55", b"\xaa\xaa"))
            self.assertEqual(parsed.picture(9).rows, (bytes(2), bytes(2)))
            self.assertEqual(parsed.picture(2).palette, bytes(second_palette))
            self.assertEqual(parsed.picture(9).palette, bytes(DEFAULT_PALETTE))
            self.assertEqual(
                report["source_bytes"],
                source_a.stat().st_size + source_b.stat().st_size,
            )
            self.assertEqual(report["uncompressed_screen_size"], 8)
            self.assertEqual(report["packed_bytes"], output.stat().st_size)

    def test_converter_rejects_duplicate_ids_and_combined_extent_overflow(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.png"
            source.write_bytes(rgb_png(8, 1, [0] * 8))
            with self.assertRaisesRegex(RasterConvertError, "duplicate picture ID"):
                convert_pngs(((4, source), (4, source)))

        colours = [ULA_RGB[colour] for colour in DEFAULT_PALETTE]
        large_pictures = []
        for picture in range(4):
            pixels = tuple(
                colours[(x * 13 + y * 7 + (x * y) % 11 + picture) % 4]
                for y in range(256)
                for x in range(320)
            )
            large_pictures.append((picture, 320, 256, pixels))
        with self.assertRaisesRegex(RasterConvertError, "combined.*65535"):
            build_mode1_pictures(large_pictures)

    def test_size_report_validates_repetitive_and_detailed_scenes(self) -> None:
        report = make_report()
        self.assertEqual([entry["scene"] for entry in report], [
            "Repetitive landscape", "Detailed stone interior",
        ])
        for entry in report:
            with self.subTest(scene=entry["scene"]):
                self.assertGreater(entry["source_bytes"], 0)
                self.assertEqual(entry["uncompressed_screen_size"], 20_480)
                self.assertGreater(entry["packed_bytes"], 32)
                self.assertLess(entry["packed_bytes"], entry["uncompressed_screen_size"])
                self.assertEqual(entry["palette_usage"]["references"], 1)
                self.assertEqual(entry["palette_usage"]["distinct_blocks"], 1)
                self.assertEqual(entry["palette_usage"]["stored_bytes"], 4)
                self.assertEqual(entry["palette_usage"]["saved_bytes"], 0)
        self.assertLess(report[0]["packed_bytes"], report[1]["packed_bytes"])

    def test_asset_report_counts_stored_palette_blocks_by_mode(self) -> None:
        converted, _ = build_mode1_pictures((
            (1, 4, 1, (ULA_RGB[0],) * 4),
            (2, 4, 1, (ULA_RGB[7],) * 4),
            (3, 4, 1, (ULA_RGB[0],) * 4, (0, 3, 7, 4)),
        ))
        empty = bytearray(fixture_bytes()[:16])
        struct.pack_into("<H", empty, 6, 0)
        struct.pack_into("<H", empty, 10, 16)
        # Each expected tuple is references, blocks, unshared, stored, saved.
        zero = (0, 0, 0, 0, 0)
        cases = (
            ("empty", bytes(empty), zero, zero),
            ("shared MODE 1", palette_extent_pack((1, 1, 1), (64, 64, 64)),
             (3, 1, 12, 4, 8), zero),
            ("equal but separate MODE 1", two_picture_pack(),
             (2, 2, 8, 8, 0), zero),
            ("shared with unused trailing palette", two_picture_pack(True),
             (2, 1, 8, 4, 4), zero),
            ("converted shared and distinct mappings", converted,
             (3, 2, 12, 8, 4), zero),
            ("shared MODE 2", palette_extent_pack((2, 2), (48, 48)),
             zero, (2, 1, 32, 16, 16)),
            ("equal but separate MODE 2", palette_extent_pack((2, 2), (48, 64)),
             zero, (2, 2, 32, 32, 0)),
            ("mixed modes with equal palette prefixes",
             palette_extent_pack((1, 2), (48, 52)),
             (1, 1, 4, 4, 0), (1, 1, 16, 16, 0)),
            ("mixed shared and distinct blocks",
             palette_extent_pack((1, 2, 1, 2, 1), (96, 104, 96, 104, 100)),
             (3, 2, 12, 8, 4), (2, 1, 32, 16, 16)),
        )
        keys = (
            "references", "distinct_blocks", "bytes_without_sharing",
            "stored_bytes", "saved_bytes",
        )
        with tempfile.TemporaryDirectory() as directory:
            graphics = Path(directory) / "game.GR"
            for name, packed, mode1, mode2 in cases:
                with self.subTest(pack=name):
                    graphics.write_bytes(packed)
                    report = make_asset_report(10, graphics, ram_mask=0x01)
                    totals = tuple(a + b for a, b in zip(mode1, mode2))
                    self.assertEqual(report["palette_usage"], {
                        **dict(zip(keys, totals)),
                        "by_mode": {
                            "1": dict(zip(keys, mode1)),
                            "2": dict(zip(keys, mode2)),
                        },
                    })
                    self.assertEqual(report["graphics_bytes"], len(packed))
                    self.assertEqual(report["combined_bytes"], 10 + len(packed))
                    self.assertEqual(report["spare_bytes"], 16_384 - 10 - len(packed))
                    self.assertEqual(report["bank_spare_bytes"], report["spare_bytes"])
                    self.assertTrue(report["fits"])
                    self.assertEqual(graphics.read_bytes(), packed)

    def test_shared_palette_savings_are_not_subtracted_again_for_asset_fit(self) -> None:
        packed = palette_extent_pack((1, 2, 1, 2), (80, 84, 80, 84))
        with tempfile.TemporaryDirectory() as directory:
            graphics = Path(directory) / "game.GR"
            graphics.write_bytes(packed)
            for excess in (0, 1):
                with self.subTest(excess=excess):
                    report = make_asset_report(
                        16_384 - len(packed) + excess, graphics, ram_mask=0x01,
                    )
                    self.assertEqual(report["palette_usage"]["saved_bytes"], 20)
                    self.assertEqual(report["combined_bytes"], 16_384 + excess)
                    self.assertEqual(report["spare_bytes"], 0)
                    self.assertEqual(report["excess_bytes"], excess)
                    self.assertEqual(report["fits"], excess == 0)
                    self.assertEqual("asset_extents" in report, excess == 0)
                    if excess == 0:
                        self.assertEqual(report["bank_spare_bytes"], 0)
                        self.assertEqual(report["free_ranges"], [])

    def test_combined_asset_report_exactly_fits_usable_bank_capacity(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            ddb = Path(directory) / "game.DDB"
            graphics = Path(directory) / "game.GR"
            graphics.write_bytes(fixture_bytes())
            ddb.write_bytes(bytes(16_384 - graphics.stat().st_size))

            report = make_asset_report(
                ddb, graphics, ram_mask=0x0F, occupied_mask=0x0E,
            )

        self.assertEqual(report["banks"], [4])
        self.assertEqual(report["combined_bytes"], 16_384)
        self.assertEqual(report["capacity_bytes"], 16_384)
        self.assertEqual(report["spare_bytes"], 0)
        self.assertEqual(report["bank_spare_bytes"], 0)
        self.assertEqual(report["free_ranges"], [])
        self.assertEqual(report["excess_bytes"], 0)
        self.assertTrue(report["fits"])
        self.assertEqual(report["asset_extents"], {
            "ddb": [{
                "file_offset": 0,
                "bank": 4,
                "bank_offset": 0,
                "bank_address": 0x8000,
                "length": 16_384 - 45,
            }],
            "graphics": [{
                "file_offset": 0,
                "bank": 4,
                "bank_offset": 16_384 - 45,
                "bank_address": 0x8000 + 16_384 - 45,
                "length": 45,
            }],
        })

    def test_asset_report_shows_split_allocation_across_banks(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            graphics = Path(directory) / "game.GR"
            graphics.write_bytes(fixture_bytes())
            report = make_asset_report(
                20_000, graphics, ram_mask=0x03,
            )

        self.assertTrue(report["fits"])
        self.assertEqual(report["asset_extents"], {
            "ddb": [
                {
                    "file_offset": 0,
                    "bank": 4,
                    "bank_offset": 0,
                    "bank_address": 0x8000,
                    "length": 16_384,
                },
                {
                    "file_offset": 16_384,
                    "bank": 5,
                    "bank_offset": 0,
                    "bank_address": 0x8000,
                    "length": 3_616,
                },
            ],
            "graphics": [{
                "file_offset": 0,
                "bank": 5,
                "bank_offset": 3_616,
                "bank_address": 0x8000 + 3_616,
                "length": 45,
            }],
        })

    def test_combined_asset_report_rejects_bank_and_map_over_capacity(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            graphics = Path(directory) / "game.GR"
            graphics.write_bytes(fixture_bytes())

            bank_overflow = make_asset_report(
                16_384 - graphics.stat().st_size + 1,
                graphics,
                ram_mask=0x01,
            )
            map_overflow = make_asset_report(
                65_535 - graphics.stat().st_size + 1,
                graphics,
                ram_mask=0x0F,
            )

        self.assertFalse(bank_overflow["fits"])
        self.assertEqual(bank_overflow["capacity_bytes"], 16_384)
        self.assertEqual(bank_overflow["spare_bytes"], 0)
        self.assertEqual(bank_overflow["excess_bytes"], 1)
        self.assertNotIn("asset_extents", bank_overflow)
        self.assertNotIn("free_ranges", bank_overflow)
        self.assertNotIn("bank_spare_bytes", bank_overflow)
        self.assertFalse(map_overflow["fits"])
        self.assertEqual(map_overflow["bank_capacity_bytes"], 65_536)
        self.assertEqual(map_overflow["capacity_bytes"], 65_535)
        self.assertEqual(map_overflow["excess_bytes"], 1)
        self.assertNotIn("asset_extents", map_overflow)
        self.assertNotIn("free_ranges", map_overflow)
        self.assertNotIn("bank_spare_bytes", map_overflow)

    def test_asset_report_free_ranges_match_physical_spare_capacity(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            graphics = Path(directory) / "game.GR"
            graphics.write_bytes(fixture_bytes())
            for mask, ddb_size, expected in (
                (0x01, 10, [(4, 55, 16_384 - 55)]),
                (0x03, 20_000, [(5, 3_661, 16_384 - 3_616 - 45)]),
                (0x0D, 10, [
                    (4, 55, 16_384 - 55),
                    (6, 0, 16_384),
                    (7, 0, 16_384),
                ]),
                (0x0F, 0, [
                    (4, 45, 16_384 - 45), (5, 0, 16_384),
                    (6, 0, 16_384), (7, 0, 16_384),
                ]),
                (0x0F, 65_535 - 45, [(7, 16_383, 1)]),
            ):
                with self.subTest(mask=mask, ddb_size=ddb_size):
                    report = make_asset_report(ddb_size, graphics, ram_mask=mask)
                    self.assertTrue(report["fits"])
                    self.assertEqual(report["free_ranges"], [
                        {
                            "bank": bank,
                            "bank_offset": offset,
                            "bank_address": 0x8000 + offset,
                            "length": length,
                        }
                        for bank, offset, length in expected
                    ])
                    free_bytes = sum(gap["length"] for gap in report["free_ranges"])
                    self.assertEqual(free_bytes, report["bank_spare_bytes"])
                    self.assertEqual(
                        free_bytes, report["bank_capacity_bytes"] - report["combined_bytes"],
                    )
                    self.assertEqual(
                        free_bytes - report["spare_bytes"],
                        report["bank_capacity_bytes"] - report["capacity_bytes"],
                    )
                    for gap in report["free_ranges"]:
                        for extents in report["asset_extents"].values():
                            for extent in extents:
                                if gap["bank"] == extent["bank"]:
                                    self.assertTrue(
                                        gap["bank_offset"] + gap["length"] <= extent["bank_offset"]
                                        or extent["bank_offset"] + extent["length"] <= gap["bank_offset"]
                                    )

    def test_asset_report_cli_accepts_ddb_size_and_bank_masks(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            graphics = Path(directory) / "game.GR"
            graphics.write_bytes(fixture_bytes())
            completed = subprocess.run(
                [
                    sys.executable, "-m", "tools.daad_v3_raster_report",
                    "10", str(graphics), "--ram-mask", "0x0f",
                    "--pseudo-data-mask", "0x02", "--language-rom", "6",
                    "--occupied-mask", "0x01",
                ],
                cwd=ROOT, capture_output=True, text=True, check=True,
            )

        report = json.loads(completed.stdout)
        self.assertEqual(report["ddb_bytes"], 10)
        self.assertEqual(report["graphics_bytes"], 45)
        self.assertEqual(report["palette_usage"], {
            "references": 1,
            "distinct_blocks": 1,
            "bytes_without_sharing": 4,
            "stored_bytes": 4,
            "saved_bytes": 0,
            "by_mode": {
                "1": {
                    "references": 1, "distinct_blocks": 1,
                    "bytes_without_sharing": 4, "stored_bytes": 4, "saved_bytes": 0,
                },
                "2": {
                    "references": 0, "distinct_blocks": 0,
                    "bytes_without_sharing": 0, "stored_bytes": 0, "saved_bytes": 0,
                },
            },
        })
        self.assertEqual(report["combined_bytes"], 55)
        self.assertEqual(report["banks"], [7])
        self.assertTrue(report["fits"])
        self.assertEqual(report["bank_spare_bytes"], 16_384 - 55)
        self.assertEqual(report["free_ranges"], [{
            "bank": 7,
            "bank_offset": 55,
            "bank_address": 0x8037,
            "length": 16_384 - 55,
        }])
        self.assertEqual(report["asset_extents"], {
            "ddb": [{
                "file_offset": 0,
                "bank": 7,
                "bank_offset": 0,
                "bank_address": 0x8000,
                "length": 10,
            }],
            "graphics": [{
                "file_offset": 0,
                "bank": 7,
                "bank_offset": 10,
                "bank_address": 0x800A,
                "length": 45,
            }],
        })

    def test_asset_report_rejects_invalid_b3r1_pack(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            graphics = Path(directory) / "invalid.GR"
            graphics.write_bytes(b"not a B3R1 pack")
            with self.assertRaisesRegex(ValueError, "B3R1"):
                make_asset_report(1, graphics, ram_mask=0x0F)

    def test_converter_rejects_unaligned_dimensions_and_bad_png_crc(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "bad.png"
            source.write_bytes(rgb_png(6, 1, [0] * 6))
            with self.assertRaisesRegex(RasterConvertError, "align"):
                convert_png(source)
            broken = bytearray(rgb_png(8, 1, [0] * 8))
            broken[-5] ^= 0x01
            source.write_bytes(broken)
            with self.assertRaisesRegex(RasterConvertError, "checksum"):
                convert_png(source)

    def test_documented_fixture_decodes_both_token_forms(self) -> None:
        pack = validate_bytes(fixture_bytes())
        self.assertEqual(pack.file_size, 45)
        picture = pack.picture(7)
        self.assertIsNotNone(picture)
        assert picture is not None
        self.assertEqual((picture.mode, picture.width, picture.height), (1, 8, 2))
        self.assertEqual(picture.palette, bytes((0, 7, 3, 4)))
        self.assertEqual(picture.rows, (b"\0\0", b"\x55\xaa"))

    def test_valid_empty_pack_and_mode_two_format_records(self) -> None:
        empty = bytearray(16)
        empty[:4] = b"B3R1"
        empty[4] = 1
        empty[8:10] = (16).to_bytes(2, "little")
        empty[10:12] = (16).to_bytes(2, "little")
        self.assertEqual(validate_bytes(empty).pictures, ())

        mode2 = bytearray(16 + 16 + 16 + 4)
        mode2[:4] = b"B3R1"
        mode2[4] = 1
        mode2[6:8] = (1).to_bytes(2, "little")
        mode2[8:10] = (16).to_bytes(2, "little")
        mode2[10:12] = len(mode2).to_bytes(2, "little")
        mode2[16:18] = bytes((1, 2))
        mode2[18:20] = (2).to_bytes(2, "little")
        mode2[20:22] = (1).to_bytes(2, "little")
        mode2[22:24] = (32).to_bytes(2, "little")
        mode2[24:26] = (48).to_bytes(2, "little")
        mode2[26:28] = (4).to_bytes(2, "little")
        mode2[32:48] = bytes(16)
        mode2[48:52] = b"\x02\x00\x00\xaa"
        picture = validate_bytes(mode2).picture(1)
        self.assertIsNotNone(picture)
        assert picture is not None
        self.assertEqual(picture.rows, (b"\xaa",))

    def test_rejects_header_directory_palette_and_extent_errors(self) -> None:
        original = fixture_bytes()
        cases = {
            "magic": (0, b"NOPE"),
            "version": (4, b"\x02"),
            "flags": (5, b"\x01"),
            "directory": (8, b"\x11\x00"),
            "length": (10, b"\x2c\x00"),
            "reserved": (12, b"\x01"),
            "id": (16, b"\xff"),
            "mode": (17, b"\x03"),
            "width": (18, b"\x06\x00"),
            "directory reserved": (28, b"\x01"),
            "palette value": (34, b"\x08"),
            "palette overlap": (22, b"\x10\x00"),
            "row offset": (24, b"\xff\xff"),
            "row length": (26, b"\xff\xff"),
        }
        for name, (offset, replacement) in cases.items():
            with self.subTest(name=name):
                mutated = bytearray(original)
                mutated[offset:offset + len(replacement)] = replacement
                with self.assertRaises(RasterPackError):
                    validate_bytes(mutated)

    def test_rejects_nonascending_ids_and_overlapping_payload_ranges(self) -> None:
        pack = bytearray(16 + 32 + 8 + 4 + 4)
        pack[:4] = b"B3R1"
        pack[4] = 1
        pack[6:8] = (2).to_bytes(2, "little")
        pack[8:10] = (16).to_bytes(2, "little")
        pack[10:12] = len(pack).to_bytes(2, "little")
        for index, pid in enumerate((3, 2)):
            entry = 16 + index * 16
            pack[entry:entry + 2] = bytes((pid, 1))
            pack[entry + 2:entry + 4] = (4).to_bytes(2, "little")
            pack[entry + 4:entry + 6] = (1).to_bytes(2, "little")
            pack[entry + 6:entry + 8] = (48 + index * 4).to_bytes(2, "little")
            pack[entry + 8:entry + 10] = (56 + index * 4).to_bytes(2, "little")
            pack[entry + 10:entry + 12] = (4).to_bytes(2, "little")
        pack[48:56] = bytes((0, 7, 3, 4, 0, 7, 3, 4))
        pack[56:64] = bytes((2, 0, 0, 0, 2, 0, 0, 0))
        with self.assertRaisesRegex(RasterPackError, "ascending"):
            validate_bytes(pack)

        mutated = bytearray(fixture_bytes())
        mutated[24:26] = (22).to_bytes(2, "little")
        with self.assertRaisesRegex(RasterPackError, "overlap"):
            validate_bytes(mutated)

    def test_rejects_truncated_expanded_and_trailing_row_streams(self) -> None:
        for encoded, message in (
            (b"\x00", "truncated literal"),
            (b"\x02\x11\x22\x33", "past"),
            (b"\x80", "truncated repeated"),
            (b"\x00\x11", "fewer"),
        ):
            with self.subTest(encoded=encoded):
                with self.assertRaisesRegex(RasterPackError, message):
                    decode_row(encoded, 2)
        mutated = bytearray(fixture_bytes())
        mutated.extend(b"\0")
        mutated[10:12] = len(mutated).to_bytes(2, "little")
        mutated[26:28] = (10).to_bytes(2, "little")
        with self.assertRaisesRegex(RasterPackError, "unused"):
            validate_bytes(mutated)

    def test_separate_raster_loader_carries_optional_graphics_size(self) -> None:
        source = RASTER_LOADER.read_text()
        for expected in (
            'graphics$=game$+"GR"',
            "graphicsChan%=OPENIN(graphics$)",
            "PROCloadfile(graphicsChan%,ddbSize%,graphicsSize%)",
            "PROCword(&7303+7*mapCount%,graphicsSize%)",
            "?&7342=1",
            "FONT must be exactly 2048 bytes",
            "Combined assets exceed 65535 bytes",
        ):
            self.assertIn(expected, source)
        self.assertNotIn("graphics$", V3_TEXT_LOADER.read_text())
        self.assertEqual(
            [int(line.split()[0]) for line in source.splitlines() if line.strip()],
            sorted({int(line.split()[0]) for line in source.splitlines() if line.strip()}),
        )
        self.assertLessEqual(len(assemble_launch(RASTER_LOADER)), 0xF0)

    def test_raster_profile_renders_rows_from_a_banked_b3r1_pack(self) -> None:
        ddb = bytearray(build_smoke_ddb())
        ddb[154:159] = bytes((84, 7, 28, 0, 22))
        output, banks, _, _, screen = run_interpreter(
            bytes(ddb), graphics=fixture_bytes(), keys=b"GO\r\x1b",
            language_profile="english", v3_raster=True,
            native_memory={0x7800: FONT}, capture_graphics=True,
        )
        self.assertIn(b"> GO", output)
        self.assertEqual(screen[255 * 320:255 * 320 + 8], bytes(8))
        self.assertEqual(screen[254 * 320:254 * 320 + 8], bytes((0, 3, 0, 3, 3, 0, 3, 0)))
        self.assertEqual(banks, {5, 7})

    def test_raster_rows_read_across_asset_extent_and_bank_boundary(self) -> None:
        ddb = bytearray(build_smoke_ddb())
        ddb[154:159] = bytes((84, 7, 28, 0, 22))
        output, banks, _, reads, screen = run_interpreter(
            bytes(ddb), graphics=fixture_bytes(), keys=b"GO\r\x1b",
            graphics_split_at=39, language_profile="english", v3_raster=True,
            native_memory={0x7800: FONT}, capture_graphics=True,
        )
        self.assertIn(b"> GO", output)
        self.assertEqual(screen[254 * 320:254 * 320 + 8], bytes((0, 3, 0, 3, 3, 0, 3, 0)))
        self.assertTrue(any(bank == 4 for bank, _, _ in reads))
        self.assertEqual(banks, {4, 5, 7})

    def test_shared_mode1_palette_crosses_asset_extent_and_bank_boundary(self) -> None:
        packed = bytearray(two_picture_pack(shared_palette=True))
        # Avoid the startup palette: a missed installation must not pass.
        palette = bytes((6, 1, 5, 2))
        packed[48:52] = palette
        pictures = validate_bytes(packed).pictures
        self.assertEqual([struct.unpack_from("<H", packed, offset)[0]
                          for offset in (22, 38)], [48, 48])
        self.assertEqual([picture.palette for picture in pictures], [palette] * 2)
        self.assertEqual([picture.rows for picture in pictures],
                         [(b"\0\0", b"\x55\xaa"), (b"\xaa",)])
        # Display both aliases, then revisit the first to catch stale row state.
        ddb = process_ddb([[entry(84, 7, 28, 0, 84, 8, 28, 0,
                                  84, 7, 28, 0, 77, 0, 22)]])
        first_rows = (
            bytes(8),
            bytes((0, 3, 0, 3, 3, 0, 3, 0)),
        )
        for split in (49, 50, 51):
            for profile in ("english", "spanish"):
                with self.subTest(split=split, profile=profile):
                    output, banks, _, reads, pixels, video = run_interpreter(
                        ddb, graphics=bytes(packed), graphics_split_at=split,
                        language_profile=profile, v3_raster=True,
                        native_memory={0x7800: FONT},
                        capture_graphics=True, capture_video=True,
                    )
                    self.assertIn(b"MARK.", output)
                    self.assertNotIn(b"BAD DDB DATA", output)
                    self.assertEqual(banks, {4, 5, 7})
                    self.assertTrue(any(bank == 4 for bank, _, _ in reads))
                    self.assertEqual(
                        [frame[0] for frame in video.palette_frames],
                        [DEFAULT_PALETTE] + [tuple(palette)] * 3,
                    )
                    # Palette snapshots precede drawing: the next installation
                    # captures the pixels left by the preceding picture.
                    first = video.palette_frames[2][1]
                    second = video.palette_frames[3][1]
                    for image in (first, pixels):
                        self.assertEqual(image[255 * 320:255 * 320 + 8],
                                         first_rows[0])
                        self.assertEqual(image[254 * 320:254 * 320 + 8],
                                         first_rows[1])
                    self.assertEqual(second[255 * 320:255 * 320 + 8],
                                     bytes((3, 0, 3, 0, 0, 0, 0, 0)))
                    self.assertEqual(second[254 * 320:254 * 320 + 8],
                                     first_rows[1])
                    self.assertEqual(video.palette, tuple(palette))

    def test_shared_mode2_palette_validates_across_bank_boundary(self) -> None:
        packed = bytearray(palette_extent_pack((2, 2), (48, 48)))
        palette = bytes((7, 6, 5, 4, 3, 2, 1, 0) * 2)
        packed[48:64] = palette
        packed[67] = 0x55
        packed[71] = 0xAA
        pictures = validate_bytes(packed).pictures
        self.assertEqual([struct.unpack_from("<H", packed, offset)[0]
                          for offset in (22, 38)], [48, 48])
        self.assertEqual([picture.palette for picture in pictures], [palette] * 2)
        self.assertEqual([picture.rows for picture in pictures],
                         [(b"\x55",), (b"\xaa",)])
        # MODE 2 can be validated but is deliberately unavailable to DISPLAY.
        # Exercise both aliases at the first, middle and last palette splits.
        ddb = process_ddb([[
            entry(84, 0, 28, 0, 51, 180, 1, 22),
            entry(84, 1, 28, 0, 51, 180, 2, 22),
            entry(77, 0, 22),
        ]])
        for split in (49, 56, 63):
            for profile in ("english", "spanish"):
                with self.subTest(split=split, profile=profile):
                    output, banks, _, reads, flags, pixels, video = run_interpreter(
                        ddb, graphics=bytes(packed), graphics_split_at=split,
                        language_profile=profile, v3_raster=True,
                        native_memory={0x7800: FONT}, capture_flags=True,
                        capture_graphics=True, capture_video=True,
                    )
                    self.assertIn(b"MARK.", output)
                    self.assertNotIn(b"BAD DDB DATA", output)
                    self.assertEqual(flags[180], 0)
                    self.assertEqual(banks, {4, 5, 7})
                    self.assertTrue(any(bank == 4 for bank, _, _ in reads))
                    self.assertEqual(pixels, bytes(len(pixels)))
                    self.assertEqual([frame[0] for frame in video.palette_frames],
                                     [DEFAULT_PALETTE])
                    self.assertNotIn(bytes((25, 69)), output)

    def test_display_nonzero_clears_window_without_decoding_picture(self) -> None:
        ddb = bytearray(build_smoke_ddb())
        ddb[154:159] = bytes((84, 7, 28, 1, 22))
        output, *_rest, pixels = run_interpreter(
            bytes(ddb), graphics=fixture_bytes(), keys=b"GO\r\x1b",
            language_profile="english", v3_raster=True,
            native_memory={0x7800: FONT}, capture_graphics=True,
            graphics_seed=bytes((3,)) * (320 * 256),
        )
        self.assertIn(b"> GO", output)
        self.assertEqual(pixels, bytes(len(pixels)))

    def test_malformed_header_stops_before_process_zero(self) -> None:
        malformed = bytearray(fixture_bytes())
        malformed[0] = ord("X")
        output, *_ = run_interpreter(
            build_smoke_ddb(), graphics=bytes(malformed), keys=b"",
            language_profile="english", v3_raster=True,
            native_memory={0x7800: FONT},
        )
        self.assertIn(b"BAD DDB DATA", output)
        self.assertNotIn(b"NATIVE PATH OK.", output)

    def test_malformed_row_stream_stops_before_process_zero(self) -> None:
        malformed = bytearray(fixture_bytes())
        malformed[38] = 0xFF
        output, *_ = run_interpreter(
            build_smoke_ddb(), graphics=bytes(malformed), keys=b"",
            language_profile="english", v3_raster=True,
            native_memory={0x7800: FONT},
        )
        self.assertIn(b"BAD DDB DATA", output)
        self.assertNotIn(b"NATIVE PATH OK.", output)

    def test_mode_two_records_validate_but_picture_is_unavailable(self) -> None:
        ddb = bytearray(build_smoke_ddb())
        ddb[154:159] = bytes((84, 1, 28, 0, 22))
        output, *_ = run_interpreter(
            bytes(ddb), graphics=mode2_pack(), keys=b"GO\r\x1b",
            language_profile="english", v3_raster=True,
            native_memory={0x7800: FONT},
        )
        self.assertIn(b"> GO", output)
        self.assertNotIn(bytes((25, 69)), output)

    def test_missing_optional_pack_makes_picture_condition_false(self) -> None:
        ddb = bytearray(build_smoke_ddb())
        ddb[154:159] = bytes((84, 1, 28, 0, 22))
        output, *_ = run_interpreter(
            bytes(ddb), graphics=None, keys=b"GO\r\x1b",
            language_profile="english", v3_raster=True,
            native_memory={0x7800: FONT},
        )
        self.assertIn(b"> GO", output)
        self.assertNotIn(b"BAD DDB DATA", output)
        self.assertNotIn(b"NATIVE PATH OK.", output)
        self.assertNotIn(bytes((25, 69)), output)

    def test_runtime_rejects_payload_overlap_between_pictures(self) -> None:
        valid = validate_bytes(two_picture_pack())
        self.assertEqual(len(valid.pictures), 2)
        ddb = bytearray(build_smoke_ddb())
        ddb[154:159] = bytes((84, 7, 28, 0, 22))
        valid_output, *_, shadow = run_interpreter(
            bytes(ddb), graphics=two_picture_pack(), keys=b"GO\r\x1b",
            language_profile="english", v3_raster=True,
            native_memory={0x7800: FONT}, capture_shadow=True,
        )
        self.assertNotIn(b"BAD DDB DATA", valid_output)
        self.assertTrue(any(shadow))
        overlapping = bytearray(two_picture_pack())
        overlapping[38:40] = (49).to_bytes(2, "little")
        with self.assertRaisesRegex(RasterPackError, "overlap"):
            validate_bytes(overlapping)
        output, *_ = run_interpreter(
            build_smoke_ddb(), graphics=overlapping, keys=b"",
            language_profile="english", v3_raster=True,
            native_memory={0x7800: FONT},
        )
        self.assertIn(b"BAD DDB DATA", output)
        self.assertNotIn(b"NATIVE PATH OK.", output)


if __name__ == "__main__":
    unittest.main()
