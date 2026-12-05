"""V2 packed-coordinate decoding and pixel placement on both 6502 builds."""
import unittest

from tests.test_master128_interpreter import run_interpreter
from tools.bdg import CommandStreamBuilder as Stream, Entry, Font, build_bundle, validate_bytes
from tools.bdg_render import render_picture
from tools.cpc_to_bdg import build_viewer_ddb


def fixture(stream, **window):
    bitmap = bytearray(2048)
    bitmap[255 * 8:] = bytes((255, 129, 66, 36, 24, 36, 66, 255))
    return build_bundle((Entry(0, 0, stream, **window),), (Font(0, 8, bytes(bitmap)),), 0)


class PixelGraphicsTests(unittest.TestCase):
    def assert_native(self, graphics, profiles=("english", "spanish")):
        expected = render_picture(validate_bytes(graphics), 0).pixels
        for profile in profiles:
            with self.subTest(profile=profile):
                output, _, _, _, pixels = run_interpreter(
                    build_viewer_ddb((0,), "Pixel graphics"), graphics=graphics,
                    keys=b" ", capture_graphics=True, language_profile=profile,
                )
                self.assertNotIn(b"BAD DDB", output)
                actual = b"".join(pixels[y * 320:(y + 1) * 320] for y in range(255, -1, -1))
                self.assertEqual(actual, expected)
        return expected

    def test_unaligned_glyphs_cross_byte_cell_and_screen_edges_without_cursor_changes(self):
        graphics = fixture(
            Stream().move_abs(270, 200)
            .text(255, 3, 246).text(255, 255, 240)
            .text(255, 319, 3).text(255, 315, 255)
            .set_ink(3).line_rel(6, -2).finish()
        )
        pixels = self.assert_native(graphics)
        self.assertEqual(pixels[9 * 320 + 3:9 * 320 + 11], bytes((1,)) * 8)
        self.assertEqual(pixels[(255 - 3) * 320 + 319], 1)
        self.assertEqual(pixels[255 * 320 + 319], 0)  # glyph row 3 starts with zero
        self.assertEqual(pixels[(255 - 198) * 320 + 276], 3)
        self.assertEqual(pixels[(255 - 247) * 320 + 319], 0)  # no bottom-to-top wrap

    def test_rectangles_are_inclusive_unaligned_and_allow_four_colours_per_cell(self):
        graphics = fixture(
            Stream().set_ink(1).move_abs(3, 3).block_to(5, 5)
            .set_ink(2).move_abs(4, 4).block_to(4, 4)
            .set_ink(3).plot_abs(5, 4)
            .move_abs(319, 11).block_to(253, 9).line_rel(-4, 0).finish()
        )
        pixels = self.assert_native(graphics)
        row = (255 - 4) * 320
        self.assertEqual(pixels[row + 2:row + 7], bytes((0, 1, 2, 3, 0)))
        self.assertEqual(pixels[(255 - 9) * 320 + 252], 0)
        self.assertEqual(pixels[(255 - 9) * 320 + 253], 3)
        self.assertEqual(pixels[(255 - 11) * 320 + 319], 3)

    def test_large_signed_deltas_and_scaled_mirrored_calls(self):
        picture = Entry(0, 0, Stream().move_abs(300, 250).line_rel(-256, -250)
                        .call_subroutine(1, 4, 1).line_rel(100, 0).finish())
        sub = Entry(1, 1, Stream().line_rel(-256, 200).finish(), palette=(0, 0, 0, 0),
                    initial_ink=0, initial_paper=0, height=0, width=0)
        graphics = build_bundle((picture, sub), (Font(0, 8, bytes(2048)),), 0)
        pixels = self.assert_native(graphics)
        self.assertEqual(pixels[(255 - 100) * 320 + 272], 1)

    def test_packed_flags_remain_independent_of_high_coordinate_bits(self):
        stream = Stream()
        for flags in range(4):
            y = 240 - flags * 30
            stream.set_ink(1).set_paper(3)
            stream.plot_abs(300, y, flags).move_abs(300, y - 2)
            stream.line_rel(-256, 0, flags)
            # A bounded, nonzero-colour island, with a +242 fill seed and
            # a negative shade seed; both share the packed flags nibble.
            stream.set_ink(1).move_abs(269, y - 6).block_to(278, y - 15)
            stream.set_ink(2).move_abs(270, y - 7).block_to(277, y - 14)
            stream.set_ink(2).set_paper(2).move_abs(30, y - 10)
            stream.fill_rel(242, 0, flags)
            stream.move_abs(300, y - 10).shade_rel(-28, 0, 255, flags)
        self.assert_native(fixture(stream.finish()))

    def test_cpc_text_block_import_displays_in_both_language_builds(self):
        from dataclasses import replace
        from tests.test_cpc_to_bdg import simple_source
        from tools.cpc_to_bdg import convert
        source = simple_source(bytes.fromhex(
            "06 20 50 0e 01 d8 05 02 b2 2c 61 ff 48 02 00 40"
        ))
        bitmap = bytearray(2048)
        bitmap[255 * 8:] = bytes((255, 129, 66, 36, 24, 36, 66, 255))
        graphics = convert(replace(source, font=bytes(bitmap),
                                   records=(bytes((0, 26, 6, 2, 0, 0, 23, 40)),)), bytes(2048))
        self.assert_native(graphics)

    def test_pixel_clipping_and_offscreen_wide_fill_seeds(self):
        graphics = fixture(
            Stream().move_abs(256, 8).fill_rel(-256, -256)
            .text(255, 253, 12).block_to(319, 9).finish(),
            line=30, column=32, height=1, width=1,
        )
        pixels = self.assert_native(graphics)
        self.assertEqual(pixels[(255 - 9) * 320 + 255], 0)
        self.assertEqual(pixels[(255 - 9) * 320 + 256], 1)
        self.assertEqual(pixels[(255 - 9) * 320 + 264], 0)

    def test_bad_packed_opcodes_and_old_version_fail_explicitly(self):
        original = fixture(Stream().move_abs(0, 0).finish())
        offset = int.from_bytes(original[38:40], "little")
        for bad_opcode in (0x80, 0x11, 0x42, 0x8B, 0x0C):
            corrupted = bytearray(original)
            corrupted[offset] = bad_opcode
            output, _, _, _ = run_interpreter(
                build_viewer_ddb((0,), "Invalid graphics"), graphics=bytes(corrupted), keys=b" ",
            )
            self.assertIn(b"BAD DDB DATA", output)
        old = bytearray(original)
        old[4] = 1
        output, _, _, _ = run_interpreter(build_viewer_ddb((0,), "Old graphics"), graphics=bytes(old), keys=b" ")
        self.assertIn(b"BAD DDB DATA", output)


if __name__ == "__main__":
    unittest.main()
