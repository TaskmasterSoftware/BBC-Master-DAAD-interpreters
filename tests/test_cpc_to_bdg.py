import unittest
from dataclasses import replace
from pathlib import Path

from tools.bdg import _decode_stream, validate_bytes
from tools.bdg_render import render_bytes
from tools.cpc_to_bdg import CpcDatabase, CpcError, build_viewer_ddb, convert, decode_stream, read_cpc


ROOT = Path(__file__).resolve().parents[1]


def simple_source(stream=b"\x46\x20\x48\x40", *subs):
    return CpcDatabase(
        (stream, *subs),
        (bytes((0, 26, 6, 2, 1, 4, 13, 32)),) +
        tuple(bytes((128, 0, 0, 0, 0, 0, 0, 0)) for _ in subs),
        bytes(2048), bytes((0, 26, 2, 6)),
    )


class CpcConversionTests(unittest.TestCase):
    def test_pixel_text_and_firmware_block_convert_without_cell_snapping(self):
        from tools.cpc_source_render import compare_source_to_bdg, render_source_picture
        # BLOCK begins at physical (4,180), crosses an 8×8 boundary, and
        # spans five scanlines. TEXT uses a right-half X extension and glyph 255.
        source = simple_source(bytes.fromhex(
            "06 20 50 0e 01 d8 05 02 b2 2c 61 ff 48 02 00 40"
        ))
        bitmap = bytearray(2048)
        bitmap[255 * 8:] = bytes((255, 129, 66, 36, 24, 36, 66, 255))
        source = replace(source, font=bytes(bitmap),
                         records=(bytes((0, 26, 6, 2, 0, 0, 23, 40)),))
        data = convert(source, bytes(2048))
        commands = _decode_stream(0, validate_bytes(data).entries[0].stream)
        self.assertIn((11, 248), [c.args for c in commands if c.opcode == 7])
        self.assertIn((255, 300, 169), [c.args for c in commands if c.opcode == 10])
        mismatch, _, _ = compare_source_to_bdg(render_source_picture(source, 0), data, 0)
        self.assertEqual(mismatch, 0)
        frame = render_bytes(data, 0)
        self.assertEqual(frame.pixels[3 * 320 + 4], 1)
        self.assertEqual(frame.pixels[8 * 320 + 4], 0)

    def test_text_and_block_restore_cursor_before_relative_line(self):
        source = simple_source(bytes.fromhex(
            "06 20 50 32 07 61 ff 0e 01 d8 05 02 48 02 00 40"
        ))
        source = replace(source, records=(bytes((0, 26, 6, 2, 0, 0, 23, 40)),))
        data = convert(source, bytes(2048))
        from tools.cpc_source_render import compare_source_to_bdg, render_source_picture
        mismatch, _, _ = compare_source_to_bdg(render_source_picture(source, 0), data, 0)
        self.assertEqual(mismatch, 0)

    def test_supplied_original_files_convert_without_dropping_pictures(self):
        for filename, count, size in (
            ("T1G_1796293897843.BIN", 20, 30264),
            ("T2G_1796293897842.BIN", 17, 20093),
        ):
            with self.subTest(filename=filename):
                source = read_cpc((ROOT / "attached_assets" / filename).read_bytes())
                result = convert(source, bytes(2048))
                bundle = validate_bytes(result)
                expected_ids = tuple(i for i, record in enumerate(source.records) if not record[0] & 128)
                self.assertEqual(tuple(e.entry_id for e in bundle.entries), expected_ids)
                self.assertEqual(len(bundle.entries), count)
                self.assertEqual(len(result), size)
                self.assertEqual(bundle.fonts[1].bitmap, source.font)

    def test_declared_source_text_font_width_is_preserved_in_bundle(self):
        source = simple_source()
        for width in (6, 8):
            with self.subTest(width=width):
                bundle = validate_bytes(
                    convert(source, bytes(2048), text_font_width=width)
                )
                self.assertEqual(bundle.fonts[0].cell_width, width)
        with self.assertRaisesRegex(CpcError, "must be 6 or 8"):
            convert(source, bytes(2048), text_font_width=7)

    def test_checks_amsdos_checksum_and_declared_size(self):
        raw = bytearray((ROOT / "attached_assets/T1G_1796293897843.BIN").read_bytes())
        raw[1] ^= 1
        with self.assertRaisesRegex(CpcError, "checksum"):
            read_cpc(raw)
        raw[1] ^= 1
        with self.assertRaisesRegex(CpcError, "length"):
            read_cpc(raw[:-1])

    def test_commands_with_low_bit_set_are_not_compact_fills(self):
        self.assertEqual(
            decode_stream(bytes.fromhex("4d 06 0f 80 11 40")),
            ((0x4D, bytes((6, 15, 128))), (0x11, b"")),
        )
        with self.assertRaisesRegex(CpcError, "truncated"):
            decode_stream(b"\x4d\x06\x0f")
        with self.assertRaisesRegex(CpcError, "follows END"):
            decode_stream(b"\x40\x00")

    def test_extra_paper_command_and_shade_background_are_preserved(self):
        source = simple_source(bytes.fromhex("11 4d 00 00 80 40"))
        entry = validate_bytes(convert(source, bytes(2048))).entries[0]
        commands = _decode_stream(0, entry.stream)
        papers = [c.args[0] for c in commands if c.opcode == 9]
        self.assertEqual(papers, [2, 3, 2])
        self.assertIn((0, 0, 128, 0), [c.args for c in commands if c.opcode == 6])

    def test_call_uses_zero_based_target_and_keeps_picture_ids(self):
        source = simple_source(bytes.fromhex("04 01 40"), bytes.fromhex("46 20 48 40"))
        entry = validate_bytes(convert(source, bytes(2048))).entries[0]
        self.assertEqual(entry.entry_id, 0)
        self.assertIn((32, 144, 0), [c.args for c in _decode_stream(0, entry.stream) if c.opcode == 2])

    def test_rejects_cycles_missing_targets_and_unsupported_operations(self):
        for source, message in (
            (simple_source(bytes.fromhex("04 00 40")), "cycle"),
            (simple_source(bytes.fromhex("04 09 40")), "missing"),
            (simple_source(bytes.fromhex("0e 00 a0 01 01 40")), "BLOCK"),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(CpcError, message):
                convert(source, bytes(2048))

    def test_does_not_silently_reduce_multicolour_shade_patterns(self):
        source = simple_source(bytes.fromhex("0c 00 00 00 40"))
        source = replace(source, font=b"\x80" + bytes(2047))
        with self.assertRaisesRegex(CpcError, "multicolour"):
            convert(source, bytes(2048))

    def test_compact_relative_moves_and_scale_signs(self):
        from tools.cpc_to_bdg import _PictureConverter
        self.assertEqual(_PictureConverter.delta(0x69, b"\x32", 0, 0, True), (-6, 4))
        self.assertEqual(_PictureConverter.delta(0x68, b"\x03\x02", 3, 0), (-3, 1))
        self.assertEqual(_PictureConverter.delta(0x68, b"\x03\x02", 3, 32), (2, 1))

    def test_viewer_has_one_process_and_preserves_requested_picture_numbers(self):
        from tools.daad_ddb import BankedFileReader, parse_ddb_header
        raw = build_viewer_ddb((10, 35), "T1G")
        reader = BankedFileReader.from_bytes(raw)
        header = parse_ddb_header(reader)
        self.assertEqual(header.process_count, 1)
        self.assertIn(bytes((84, 10, 28, 0, 78, 1, 24, 255)), raw)
        self.assertIn(bytes((84, 35, 28, 0, 78, 1, 24, 22, 255)), raw)

    def test_outline_variant_removes_fills_but_keeps_line_endpoints(self):
        source = simple_source(bytes.fromhex("46 20 48 48 0a 00 0a 00 01 40"))
        full = validate_bytes(convert(source, bytes(2048))).entries[0]
        outline = validate_bytes(convert(source, bytes(2048), outlines_only=True)).entries[0]
        full_commands = _decode_stream(0, full.stream)
        outline_commands = _decode_stream(0, outline.stream)
        self.assertTrue(any(c.opcode == 5 for c in full_commands))
        self.assertFalse(any(c.opcode in (5, 6) for c in outline_commands))
        self.assertEqual(
            [c.args for c in full_commands if c.opcode == 4],
            [c.args for c in outline_commands if c.opcode == 4],
        )

    def test_outline_variant_makes_black_contours_visible(self):
        source = simple_source(bytes.fromhex("00 46 20 48 48 0a 00 40"))
        full = validate_bytes(convert(source, bytes(2048))).entries[0]
        outline = validate_bytes(convert(source, bytes(2048), outlines_only=True)).entries[0]
        self.assertEqual(_decode_stream(0, full.stream)[0].args, (0,))
        self.assertEqual(_decode_stream(0, outline.stream)[0].args, (1,))

    def test_fill_seed_keeps_one_pixel_offset_after_coordinate_quantization(self):
        source = simple_source(bytes.fromhex("06 20 20 0a 01 00 48 02 00 40"))
        entry = validate_bytes(convert(source, bytes(2048))).entries[0]
        commands = _decode_stream(0, entry.stream)
        fill_index = next(i for i, command in enumerate(commands) if command.opcode == 5)
        self.assertEqual(commands[fill_index].args[:2], (1, 0))
        self.assertEqual(commands[fill_index + 1].opcode, 4)

    def test_far_fill_seed_restores_cursor_before_following_line(self):
        source = simple_source(bytes.fromhex("06 0a 0a 8a 00 00 48 02 00 40"))
        entry = validate_bytes(convert(source, bytes(2048))).entries[0]
        commands = _decode_stream(0, entry.stream)
        fill_index = next(i for i, command in enumerate(commands) if command.opcode == 5)
        self.assertEqual(commands[fill_index - 1].opcode, 1)
        self.assertEqual(commands[fill_index].args[:2], (0, 0))
        self.assertEqual(commands[fill_index + 1].opcode, 1)
        self.assertEqual(commands[fill_index + 2].opcode, 4)

    def test_source_renderer_compares_cpc_picture_without_using_bdg_geometry(self):
        from tools.cpc_source_render import compare_source_to_bdg, render_source_picture

        source = read_cpc((ROOT / "attached_assets/T2G_1796293897842.BIN").read_bytes())
        text_font = (ROOT / "attached_assets/0_AD8x6_1796108878688.CHR").read_bytes()
        data = convert(source, text_font)
        native = render_source_picture(source, 10)
        mismatch_count, converted, diff_png = compare_source_to_bdg(native, data, 10)

        self.assertEqual((native.width, native.height), (320, 184))
        self.assertEqual(native.palette, converted.palette)
        self.assertGreater(mismatch_count, 0)
        self.assertLess(mismatch_count, 10_000)
        self.assertEqual(diff_png[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(len(native.padded_rgb()), 320 * 256 * 3)


if __name__ == "__main__":
    unittest.main()
