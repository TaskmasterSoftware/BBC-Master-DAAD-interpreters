"""Native fill pixels, cursor preservation and explicit workspace exhaustion."""
import os
import unittest

from tests.test_master128_interpreter import ROOT, run_interpreter
from tools.bdg import CommandStreamBuilder, Entry, Font, build_bundle, validate_bytes
from tools.bdg_render import render_picture
from tools.cpc_to_bdg import build_viewer_ddb, convert, read_cpc


class NativeFilledGraphicsTests(unittest.TestCase):
    # Keep ordinary regression runs fast: these two hand-picked scenes stress
    # the larger fill traversal in both independent CPC graphics databases.
    QUICK_REAL_PICTURES = (
        ("T1G_1796293897843.BIN", 21, "english"),
        ("T2G_1796293897842.BIN", 35, "spanish"),
    )

    def assert_pixels(self, graphics, picture_id=0, profile="english"):
        output, _, _, _, pixels = run_interpreter(
            build_viewer_ddb((picture_id,), "Filled graphics"), graphics=graphics,
            keys=b" ", capture_graphics=True, language_profile=profile,
            max_instructions=200_000_000,
        )
        self.assertNotIn(b"BAD DDB", output)
        actual = b"".join(pixels[y * 320:(y + 1) * 320] for y in range(255, -1, -1))
        expected = render_picture(validate_bytes(graphics), picture_id).pixels
        self.assertEqual(actual, expected)

    def test_clipped_shade_glyph_255_flags_and_following_line(self):
        bitmap = bytearray(2048)
        bitmap[255 * 8:] = bytes((0xAA, 0x55)) * 4
        for profile in ("english", "spanish"):
            for flags in range(4):
                with self.subTest(profile=profile, flags=flags):
                    stream = (
                        CommandStreamBuilder().set_ink(2).move_abs(20, 20)
                        .shade_rel(1, 1, 255, flags)
                        .set_ink(3).line_rel(10, 0).finish()
                    )
                    picture = Entry(0, 0, stream, line=27, column=2, height=4, width=5)
                    self.assert_pixels(build_bundle((picture,), (Font(0, 6, bytes(bitmap)),), 0), profile=profile)

    def test_solid_flags_and_following_line(self):
        for flags in range(4):
            with self.subTest(flags=flags):
                stream = (
                    CommandStreamBuilder().set_ink(2).set_paper(3).move_abs(20, 20)
                    .fill_rel(1, 1, flags).set_ink(1).line_rel(10, 0).finish()
                )
                picture = Entry(0, 0, stream, line=27, column=2, height=4, width=5)
                self.assert_pixels(build_bundle((picture,), (Font(0, 6, bytes(2048)),), 0))

    def test_pixel_coordinates_address_every_native_column(self):
        builder = CommandStreamBuilder()
        for x in range(320):
            builder.set_ink(x % 3 + 1).plot_abs(x, 250)
        graphics = build_bundle((Entry(0, 0, builder.finish()),), (Font(0, 6, bytes(2048)),), 0)
        self.assert_pixels(graphics)

    def test_complex_shade_exhaustion_reports_an_error(self):
        builder = CommandStreamBuilder().set_ink(1)
        for x in range(10, 250, 10):
            builder.move_abs(x, 2).line_rel(0, 80)
        stream = builder.set_ink(2).move_abs(0, 0).shade_rel(0, 0, 65).finish()
        bitmap = bytearray(2048)
        bitmap[65 * 8:66 * 8] = bytes((0xAA, 0x55)) * 4
        graphics = build_bundle((Entry(0, 0, stream),), (Font(0, 6, bytes(bitmap)),), 0)
        output, _, _, _ = run_interpreter(
            build_viewer_ddb((0,), "Complex shade"), graphics=graphics, keys=b" ",
            max_instructions=200_000_000,
        )
        self.assertIn(b"BAD DDB DATA", output)

    def test_representative_real_filled_pictures(self):
        font = (ROOT / "attached_assets/0_AD8x6_1796108878688.CHR").read_bytes()
        bundles = {}
        for filename, picture_id, profile in self.QUICK_REAL_PICTURES:
            bundle = bundles.get(filename)
            if bundle is None:
                source = read_cpc((ROOT / "attached_assets" / filename).read_bytes())
                bundle = validate_bytes(convert(source, font))
                bundles[filename] = bundle
            picture = next(entry for entry in bundle.entries if entry.entry_id == picture_id)
            graphics = build_bundle((picture,), bundle.fonts, 0)
            with self.subTest(file=filename, picture=picture_id, profile=profile):
                self.assert_pixels(graphics, picture_id, profile)

    @unittest.skipUnless(
        os.environ.get("DAAD_FULL_FILLED_GRAPHICS_TESTS") == "1",
        "set DAAD_FULL_FILLED_GRAPHICS_TESTS=1 for exhaustive CPC artwork checks",
    )
    def test_all_real_filled_pictures_in_both_languages(self):
        font = (ROOT / "attached_assets/0_AD8x6_1796108878688.CHR").read_bytes()
        for filename in ("T1G_1796293897843.BIN", "T2G_1796293897842.BIN"):
            source = read_cpc((ROOT / "attached_assets" / filename).read_bytes())
            bundle = validate_bytes(convert(source, font))
            for picture in bundle.entries:
                graphics = build_bundle((picture,), bundle.fonts, 0)
                for profile in ("english", "spanish"):
                    with self.subTest(file=filename, picture=picture.entry_id, profile=profile):
                        self.assert_pixels(graphics, picture.entry_id, profile)


if __name__ == "__main__":
    unittest.main()
