"""Small CPU checks for the intentionally fill-free CPC test assets."""

import unittest

from tests.test_master128_interpreter import ROOT, run_interpreter
from tools.bdg import CommandStreamBuilder, Entry, Font, build_bundle, validate_bytes
from tools.bdg_render import render_picture
from tools.cpc_to_bdg import build_viewer_ddb, convert, read_cpc


class CpcOutlineNativeTests(unittest.TestCase):
    def test_points_and_blocks_reach_the_right_screen_edge(self):
        stream = (
            CommandStreamBuilder().set_ink(2)
            .plot_abs(255, 255).plot_abs(256, 255).plot_abs(319, 255)
            .move_abs(200, 200).block_to(319, 210).finish()
        )
        graphics = build_bundle((Entry(0, 0, stream),), (Font(0, 6, bytes(2048)),), 0)
        expected = render_picture(validate_bytes(graphics), 0).pixels
        for profile in ("english", "spanish"):
            with self.subTest(profile=profile):
                output, _, _, _, pixels = run_interpreter(
                    build_viewer_ddb((0,), "Screen edges"), graphics=graphics,
                    keys=b" ", capture_graphics=True, language_profile=profile,
                )
                actual = b"".join(pixels[y * 320:(y + 1) * 320] for y in range(255, -1, -1))
                self.assertNotIn(b"BAD DDB", output)
                self.assertEqual(actual, expected)
                self.assertEqual(actual[319], 2)

    def test_all_outline_pictures_match_host_pixels_in_both_languages(self):
        font = (ROOT / "attached_assets/0_AD8x6_1796108878688.CHR").read_bytes()
        for filename in (
            "T1G_1796293897843.BIN",
            "T2G_1796293897842.BIN",
        ):
            source = read_cpc((ROOT / "attached_assets" / filename).read_bytes())
            bundle = validate_bytes(convert(source, font, outlines_only=True))
            for picture in bundle.entries:
                expected = render_picture(bundle, picture.entry_id).pixels
                graphics = build_bundle((picture,), bundle.fonts, 0)
                for profile in ("english", "spanish"):
                    with self.subTest(filename=filename, picture=picture.entry_id, profile=profile):
                        output, _, _, _, pixels = run_interpreter(
                            build_viewer_ddb((picture.entry_id,), "CPC outlines"),
                            graphics=graphics, keys=b" ", capture_graphics=True,
                            language_profile=profile,
                        )
                        self.assertNotIn(b"BAD DDB", output)
                        self.assertIn(b"Press a key for next", output)
                        actual = b"".join(
                            pixels[y * 320:(y + 1) * 320] for y in range(255, -1, -1)
                        )
                        self.assertGreater(sum(bool(p) for p in actual), 500)
                        self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
