"""Verify the combined hardware package preserves the game and T1 artwork."""

import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from tools.bdg import build_bundle, validate_bytes
from tools.bdg_render import render_picture
from tools.cpc_to_bdg import convert, read_cpc
from tools.package_maroland_font_check import (
    ROOT, build_scroll_ddb, game_graphics, package,
)


class MarolandFontPackageTests(unittest.TestCase):
    def test_all_pictures_and_their_font_are_preserved_within_loader_limit(self):
        source = read_cpc(
            (ROOT / "attached_assets/T1G_1796293897843.BIN").read_bytes()
        )
        original = validate_bytes(convert(
            source, (ROOT / "attached_assets/0_AD8x8_1796108909879.CHR").read_bytes()
        ))
        graphics = game_graphics()
        combined = validate_bytes(graphics)
        self.assertEqual(combined.entries, original.entries)
        self.assertEqual(len(combined.entries), 20)
        self.assertEqual(combined.fonts, (original.fonts[1],))
        self.assertEqual(combined.default_text_font_id, 1)
        size = len(graphics) + len(
            (ROOT / "attached_assets/maroland1_1796229359877").read_bytes()
        )
        self.assertEqual(size, 56692)
        self.assertLessEqual(size, 65535)
        self.assertGreater(size, 3 * 16384)

    def test_rejects_an_unconfirmed_runtime(self):
        with tempfile.TemporaryDirectory() as temp:
            archive = Path(temp) / "runtime.zip"
            # Never package a v1 or unrelated runtime with v2 graphics.
            with ZipFile(archive, "w") as zip_file:
                zip_file.writestr("spanish/DAADRUN", b"not the confirmed runtime")
            with self.assertRaisesRegex(ValueError, "v2-capable Spanish"):
                package(archive, Path(temp) / "bad.zip")

    def test_scroll_probe_preserves_picture_pixels_and_uses_game_font(self):
        from tests.test_master128_interpreter import run_interpreter
        full = validate_bytes(game_graphics())
        # The CPU harness has small fixed extents; retain the complete selected
        # picture unchanged, rather than weakening the native graphics check.
        entry = next(entry for entry in full.entries if entry.entry_id == 21)
        graphics = build_bundle((entry,), full.fonts, full.default_text_font_id)
        output, *_, screen, pixels, font = run_interpreter(
            build_scroll_ddb((21,)), graphics=graphics, keys=b" " * 12,
            language_profile="spanish", capture_graphics=True,
            capture_screen=True, capture_font=True,
            max_instructions=200_000_000,
        )
        self.assertNotIn(b"BAD DDB", output)
        self.assertNotIn(b"UNSUPPORTED", output)
        self.assertIn(b"Scroll line 24", output)
        self.assertIn(b"SCROLL DONE", output)
        self.assertIn("SCROLL DONE", "\n".join(screen.rows))
        self.assertEqual(screen.bounds, (0, 15, 39, 31))
        # MOS coordinates are bottom-up, reference pixels are top-down.
        actual = b"".join(
            pixels[y * 320:(y + 1) * 320] for y in range(255, 143, -1)
        )
        self.assertEqual(
            actual, render_picture(validate_bytes(graphics), 21).pixels[:112 * 320]
        )
        self.assertEqual(font.active_bitmap, full.fonts[0].bitmap)
        self.assertTrue(font.restored)


if __name__ == "__main__":
    unittest.main()
